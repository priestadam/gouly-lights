"""A persistent local connection to one GLMD901-1 controller.

Adapted from mikemaat/ha-gouly's connection.py (MIT). Runs tinytuya in a worker thread,
keeps the session open, sends commands and passes every reply to listeners.
This module does not import Home Assistant.
"""

from __future__ import annotations

import logging
import queue
import select
import socket
import threading
import time
from collections.abc import Callable

import tinytuya

from . import protocol

_LOGGER = logging.getLogger(__name__)

HEARTBEAT_INTERVAL = 10.0
POLL_INTERVAL = 60.0
RECONNECT_DELAYS = (2, 5, 10, 30, 60)
REDISCOVER_AFTER_FAILURES = 3
# Gap between frames of a multi-frame command; the app leaves ~150-250 ms.
FRAME_GAP = 0.2

UpdateListener = Callable[[protocol.StateUpdate | None], None]
Rediscover = Callable[[], str | None]
# One queued command: a list of (dp, value) writes, sent in order with FRAME_GAP between.
Command = list[tuple[int, object]]


class GoulyLightsConnection:
    """Keeps a connection open, sends commands and reports state changes."""

    def __init__(
        self,
        host: str,
        device_id: str,
        local_key: str,
        version: float = 3.5,
        rediscover: Rediscover | None = None,
    ) -> None:
        self.host = host
        self.device_id = device_id
        self._local_key = local_key
        self.version = version
        self._rediscover = rediscover
        self._listeners: list[UpdateListener] = []
        self._outbox: queue.Queue[Command] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._wake_recv, self._wake_send = socket.socketpair()
        self._wake_recv.setblocking(False)
        self.available = False
        # The last report from the controller, kept as hex for diagnostics/decoding.
        self.last_report: str | None = None
        self.last_frame: str | None = None
        # Latest known state, so entities added after the first report still see it.
        self.is_on: bool | None = None
        self.brightness: int | None = None
        # The light entity, once added, so other entities can reach its current pattern.
        self.light: object | None = None
        # Called (in the event loop) when the light sends a new pattern.
        self.pattern_listeners: list[Callable[[], None]] = []
        # The folder the Pattern dropdown shows, and who to tell when it changes.
        self.folder = "Gouly Lights"
        self.folder_listeners: list[Callable[[], None]] = []

    # Public API (thread safe) --------------------------------------------------------

    def add_listener(self, listener: UpdateListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._run, name=f"gouly-lights-{self.device_id[-6:]}", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake()
        if self._thread is not None:
            self._thread.join(timeout=10)
            self._thread = None
        self._wake_recv.close()
        self._wake_send.close()

    def send_frames(self, frames: list[bytes], query_after: bool = True) -> None:
        """Queue DP 101 frames, in order; optionally ask for state afterwards."""
        command: Command = [
            (int(protocol.DP_TRANSPARENT), protocol.encode_dp(frame)) for frame in frames
        ]
        if query_after:
            command.append((int(protocol.DP_TRANSPARENT), protocol.encode_dp(protocol.query())))
        self._queue(command)

    def set_power(self, on: bool) -> None:
        self._queue(
            [
                (int(protocol.DP_SWITCH), on),
                (int(protocol.DP_TRANSPARENT), protocol.encode_dp(protocol.query())),
            ]
        )

    def request_state(self) -> None:
        self.send_frames([], query_after=True)

    # Worker thread -------------------------------------------------------------------

    def _queue(self, command: Command) -> None:
        self._outbox.put(command)
        self._wake()

    def _wake(self) -> None:
        try:
            self._wake_send.send(b"\x00")
        except OSError:
            pass

    def _notify(self, update: protocol.StateUpdate | None) -> None:
        for listener in list(self._listeners):
            try:
                listener(update)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Error in X-Lights state listener")

    def _set_available(self, available: bool) -> None:
        if available != self.available:
            self.available = available
            self._notify(None)

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            device = tinytuya.Device(
                self.device_id,
                self.host,
                self._local_key,
                version=self.version,
                persist=True,
                connection_timeout=5,
                connection_retry_limit=1,
            )
            try:
                status = device.status()
                if not isinstance(status, dict) or "dps" not in status:
                    raise ConnectionError(f"status failed: {status}")
                failures = 0
                _LOGGER.debug("Connected to X-Lights controller %s at %s", self.device_id, self.host)
                self._set_available(True)
                self._handle_payload(status)
                self.request_state()
                self._serve(device)
            except Exception as err:  # noqa: BLE001
                if self._stop.is_set():
                    break
                failures += 1
                _LOGGER.debug("X-Lights controller %s at %s: %s", self.device_id, self.host, err)
                self._set_available(False)
                if failures >= REDISCOVER_AFTER_FAILURES and self._rediscover is not None:
                    new_host = self._rediscover()
                    if new_host and new_host != self.host:
                        _LOGGER.info("X-Lights controller %s moved to %s", self.device_id, new_host)
                        self.host = new_host
                        continue
                delay = RECONNECT_DELAYS[min(failures, len(RECONNECT_DELAYS)) - 1]
                self._stop.wait(delay)
            finally:
                device.close()
        self._set_available(False)

    def _serve(self, device: tinytuya.Device) -> None:
        last_heartbeat = time.monotonic()
        last_poll = time.monotonic()
        self._flush_outbox(device)
        while not self._stop.is_set():
            sock = device.socket
            if sock is None:
                raise ConnectionError("socket closed")
            wait = max(0.0, HEARTBEAT_INTERVAL - (time.monotonic() - last_heartbeat))
            readable, _, _ = select.select([sock, self._wake_recv], [], [], wait)

            if self._wake_recv in readable:
                try:
                    while self._wake_recv.recv(1024):
                        pass
                except (BlockingIOError, OSError):
                    pass
                self._flush_outbox(device)

            if sock in readable:
                payload = device.receive()
                if payload is None and device.socket is None:
                    raise ConnectionError("connection closed by controller")
                self._handle_payload(payload)

            now = time.monotonic()
            if now - last_heartbeat >= HEARTBEAT_INTERVAL:
                device.heartbeat(nowait=True)
                last_heartbeat = now
            if now - last_poll >= POLL_INTERVAL:
                # Catch changes made from the app, which the controller may not push.
                self.request_state()
                last_poll = now

    def _flush_outbox(self, device: tinytuya.Device) -> None:
        while True:
            try:
                command = self._outbox.get_nowait()
            except queue.Empty:
                return
            for index, (dp, value) in enumerate(command):
                if index:
                    time.sleep(FRAME_GAP)
                if isinstance(value, str):
                    _LOGGER.debug("%s -> dp%s %s", self.device_id[-6:], dp, _hex(value))
                result = device.set_value(dp, value, nowait=True)
                if isinstance(result, dict) and result.get("Err"):
                    raise ConnectionError(f"send failed: {result}")

    def _handle_payload(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        if payload.get("Err"):
            if payload.get("Err") in ("901", "905", "914"):
                raise ConnectionError(f"controller error: {payload}")
            _LOGGER.debug("Ignoring error payload %s", payload)
            return
        dps = payload.get("dps")
        if not isinstance(dps, dict):
            return
        raw = dps.get(protocol.DP_TRANSPARENT)
        if isinstance(raw, str):
            self.last_frame = _hex(raw)
            _LOGGER.debug("%s <- dp101 %s", self.device_id[-6:], self.last_frame)
        update = protocol.parse_dps(dps)
        if update.report is not None:
            self.last_report = update.report.hex(" ")
        if update.is_on is not None:
            self.is_on = update.is_on
        if update.brightness is not None:
            self.brightness = update.brightness
        if update:
            self._notify(update)


def _hex(value: str) -> str:
    try:
        return protocol.decode_dp(value).hex(" ")
    except ValueError:
        return value
