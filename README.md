# Gouly Lights

A local Home Assistant integration for **Gouly GLMD901-1** pixel controllers, the ones sold as
**X-Lights** permanent soffit lights. It talks to the controller directly over your network
(Tuya local protocol 3.5), with no cloud.

It exists because the GLMD901-1 speaks a different command set from the Gouly Pro controllers
that [mikemaat/ha-gouly](https://github.com/mikemaat/ha-gouly) supports. The connection and
discovery code comes from ha-gouly (MIT); the command set here was decoded from the Gouly app's
Wi-Fi traffic.

> Only one local connection per controller works at a time. Remove a controller from ha-gouly
> (or LocalTuya) before adding it here.

## What works

- On/off and brightness
- Patterns, shown as the light's **effects**:
  - Warm standard (1 bright, 3 dim)
  - Warm white, all
  - Warm 2 on 2 off
  - Warm 1 on 1 off
  - Pac-Man green
  - Christmas vintage, Red/green/white fade, Star white, Star red/green/white, Pixel chase green/red
- A **Pattern** dropdown and a **Speed** slider (1-10) per controller
- A colour picker on the light (one colour on every pixel, including the warm white channel), and
  exact colours in the pattern maker by hex (`#RRGGBB`, or `#RRGGBBWW` with white) or by number
- A **pattern maker card** for dashboards, with a live preview: `type: custom:gouly-pattern-card`, `entity: light.your_lights`
  (or `entities:` for several). Build the slots, pick an effect and speed, try it on the lights, and save it by name.
- Your own patterns, with the `gouly_lights.set_pattern` action, saved by name so they show up as effects
- State (on/off, brightness) read back from the controller, also when changed from the app

## Install

1. In HACS, open the menu, choose **Custom repositories**, add this repo's URL as an **Integration**, then download **Gouly Lights**.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Gouly Lights**, and enter the
   controller's device ID and local key (from `gouly-keys` / the Gouly app). Add the IP address
   too if you know it.

## Getting the device ID and local key

The controller only talks to Home Assistant with its Tuya **device ID** and **local key**. Neither
is shown in the Gouly or X Lights app, so you have to dig them out once. Some routes:

- **Smart Life + the Tuya IoT Platform.** Pair the controller with the Smart Life app instead
  of Gouly, link that account to a free project on iot.tuya.com, and read the IDs and keys there
  (or with `python -m tinytuya wizard`). The easiest route if you're happy to use Smart Life.
- **gouly-keys** (from [mikemaat/ha-gouly](https://github.com/mikemaat/ha-gouly)). Reads them
  from the Gouly app itself by running it in an Android emulator. On a PC this takes some setup:
  an x86_64 Android Studio emulator with Google APIs (Android 11 worked), Frida, and ha-gouly's
  hook script, attached after you log in to the Gouly app. See that project for the steps.
- A rooted spare Android phone with the Gouly app and Frida works the same way.

Good to know:

- The key changes every time the controller is re-paired or its Wi-Fi is reset (a firmware
  update can do that), so you'll need to fetch it again then.
- Only one local connection per controller is allowed. Remove the controller from any other
  integration (ha-gouly, LocalTuya, Tuya local) before adding it here.
- Give the controller a fixed IP address on your router so Home Assistant always finds it.

## The Gouly app's pattern library

**Off by default.** Turn it on in the integration's **Configure** options; the patterns then show
up under a **Pattern folder** dropdown, in the app's own folders (Christmas, Halloween, NHL, ...).

The library comes from the Gouly Lighting app, so you supply it yourself; it's Gouly's content
and isn't part of this repository:

1. Get the app's APK (or the XAPK from an APK mirror, which contains the APK). Both are zip files.
2. Inside the APK, find `assets/GOULY-DB_06.db`.
3. Copy it into your Home Assistant config folder (next to `configuration.yaml`) and restart.

These patterns play the way the app sends them: same effect, colours, speed, direction and
background (checked against the app's own sends of its demo folder).

Without that file, `gouly_presets.json` (the Gouly **Pro** library, from ha-gouly's
`gouly-keys presets`) and ha-gouly's `gouly_custom_presets.json` are translated instead. That
is only an approximation: Pro presets are zone-based scenes, so each one uses its biggest zone,
Pro effects 141-162 map one to one onto this controller's effects, and the WLED-style Pro effects
are matched by name to the closest of the 24.

## Patterns

A pattern is a list of `[red, green, blue, white]` values from 0 to 255, repeated along the
whole string. Warm white is the white channel only; the app's cool white is `[255, 255, 255, 0]` and
pure white `[255, 255, 255, 255]`.

```yaml
action: gouly_lights.set_pattern
data:
  entity_id: light.backyard_lights
  colours:
    - [0, 0, 0, 255]   # one at 100%
    - [0, 0, 0, 26]    # three at 10%
    - [0, 0, 0, 26]
    - [0, 0, 0, 26]
  save_as: Warm standard
```

Patterns take up to 16 colours, an `effect` (any of the app's 24, by name: `static`, `breathing`,
`gradual`, `follow`, `scroll`, `stream`, `encircle`, `star`, `layer`, `phantom`, `pixel chase`,
`undulation`, `multi pulse`, `expanse`, `spectrum`, `spotlight`, `flicker`, `glitch`, `burst`,
`drift`, `sync fade`, `roll`, `extend`, `flame`), a `speed` (1-10), and the editor's other
settings: `direction` (`right`, `left`, `mid to side`, `side to mid`, `out in`), `background`
(the BG colour, as `#rrggbb` or `[r, g, b, w]`) and, for Sync Fade, `on_off` (`"2-1"` is 2 on,
1 off; 1-3 on and 1-5 off):

```yaml
action: gouly_lights.set_pattern
data:
  entity_id: light.backyard_lights
  effect: pixel chase
  speed: 8
  direction: out in
  background: "#000800"
  colours: [[0, 255, 0, 0], [71, 168, 131, 0], [0, 201, 46, 0]]
```

The **Gouly pattern maker** card (`custom:gouly-pattern-card`, served by the integration) does
the same with a colour picker and a preview.

## Protocol notes

Commands go to Tuya DP 101 as base64. Every frame is `AA <cmd> ... <crc>`, where crc is
CRC-8/MAXIM over all bytes before it. The controller answers with `BB` frames.

| Frame | Meaning |
|---|---|
| `AA FC 00×8 crc` | State query. Reply `BB FC <on> <brightness> ...` |
| `AA F1 01 00×7 crc` | Sent before a pattern |
| `AA F6 <effect> <speed> <mode> <direction> <brightness> <N> <BG RGBW> <N × RGBW> crc` | Pattern (below) |
| `AA E5 00×8 crc` | Sent after a pattern |

The pattern frame, all checked against the app:

- **Effect**: 1 Static, 2 Breathing, 3 Gradual, 4 Follow, 5 Scroll, 6 Stream, 7 Encircle, 8 Star,
  9 Layer, 10 Phantom, 11 Pixel Chase, 12 Undulation, 13 Multi Pulse, 14 Expanse, 15 Spectrum,
  16 Spotlight, 17 Flicker, 18 Glitch, 19 Burst, 20 Drift, 21 Sync Fade, 25 Roll, 26 Extend,
  27 Flame (22-24 are unused).
- **Speed**: 1-10 (the app's 10%-100%).
- **Direction**: 0 Right, 1 Left, 2 Mid to side, 3 Side to mid, 4 Out in.
- **Mode**: 0, or 1 for Sync Fade's "N on M off" option, which then puts `(on << 4) | off` in the
  direction byte (2 on 1 off = `21`).
- **BG RGBW**: the editor's background colour.
- **Colours**: up to 16, each R G B W.

Still unknown: the rest of the `BB FC` report (byte 4 echoes the speed) and the `AA EE` /
`AA EF` time frames. The light's `last_report` and `last_frame`
attributes and the `gouly_lights.send_frame` action are there to help decode them. Turn on debug
logging for `custom_components.gouly_lights` to see every frame sent and received.
