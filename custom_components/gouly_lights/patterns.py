"""Built-in and saved patterns, shown as the lights' effects."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from . import library_import, protocol
from .const import DOMAIN

OWN_FOLDER = "Gouly Lights"
SEPARATOR = " / "

STORAGE_KEY = f"{DOMAIN}.patterns"
STORAGE_VERSION = 1


class PatternLibrary:
    """Built-in patterns plus the ones saved with gouly_lights.set_pattern (save_as)."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._saved: dict[str, protocol.Pattern] = {}
        self._listeners: list[Callable[[], None]] = []
        self._hass = hass
        # Folders translated from the Gouly app's preset library, if it's installed.
        self.library: dict[str, dict[str, protocol.Pattern]] = {}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        for name, item in data.get("patterns", {}).items():
            try:
                self._saved[name] = _from_dict(item)
            except (KeyError, TypeError, ValueError):
                continue
        self.library = await self._hass.async_add_executor_job(
            library_import.load, self._hass.config.config_dir
        )

    @property
    def names(self) -> list[str]:
        return list(protocol.PATTERNS) + sorted(n for n in self._saved if n not in protocol.PATTERNS)

    @property
    def folder_names(self) -> list[str]:
        return [OWN_FOLDER, *self.library]

    def names_in(self, folder: str) -> list[str]:
        if folder == OWN_FOLDER:
            return self.names
        return list(self.library.get(folder, {}))

    @staticmethod
    def full_name(folder: str, name: str) -> str:
        """How a pattern is named as the light's effect."""
        return name if folder == OWN_FOLDER else f"{folder}{SEPARATOR}{name}"

    @staticmethod
    def split(full_name: str) -> tuple[str, str]:
        folder, sep, name = full_name.partition(SEPARATOR)
        return (folder, name) if sep else (OWN_FOLDER, full_name)

    def get(self, name: str) -> protocol.Pattern | None:
        own = self._saved.get(name) or protocol.PATTERNS.get(name)
        if own is not None:
            return own
        folder, short = self.split(name)
        return self.library.get(folder, {}).get(short)

    async def async_save(self, name: str, pattern: protocol.Pattern) -> None:
        self._saved[name] = pattern
        await self._write()

    async def async_delete(self, name: str) -> bool:
        if self._saved.pop(name, None) is None:
            return False
        await self._write()
        return True

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def _write(self) -> None:
        await self._store.async_save(
            {"patterns": {name: _to_dict(p) for name, p in self._saved.items()}}
        )
        for listener in list(self._listeners):
            listener()


def _to_dict(pattern: protocol.Pattern) -> dict:
    return {
        "colours": [list(c) for c in pattern.colours],
        "effect": pattern.effect,
        "speed": pattern.speed,
        "direction": pattern.direction,
        "background": list(pattern.background),
        "mode": pattern.mode,
    }


def _from_dict(item: dict) -> protocol.Pattern:
    return protocol.Pattern(
        colours=tuple(tuple(int(v) for v in c) for c in item["colours"]),  # type: ignore[misc]
        effect=int(item.get("effect", protocol.EFFECT_STATIC)),
        speed=int(item.get("speed", 4)),
        # Saved before 0.7 as "flags" and "params" (hex).
        direction=int(item.get("direction", item.get("flags", 0))),
        background=_background(item),
        mode=int(item.get("mode", 0)) if "direction" in item else 0,
    )


def _background(item: dict) -> protocol.RGBW:
    if "background" in item:
        return tuple(int(v) for v in item["background"])  # type: ignore[return-value]
    return tuple(bytes.fromhex(item.get("params", "00000000")))  # type: ignore[return-value]


async def async_get_library(hass: HomeAssistant) -> PatternLibrary:
    library: PatternLibrary | None = hass.data.get(DOMAIN)
    if library is None:
        library = PatternLibrary(hass)
        await library.async_load()
        hass.data[DOMAIN] = library
    return library
