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

## The Gouly app's preset library

**Experimental, off by default.** Turn it on in the integration's **Configure** options. If
`gouly_presets.json` (from `gouly-keys presets`, or installed by ha-gouly) and/or ha-gouly's
`gouly_custom_presets.json` are in your config folder, their presets are translated at startup
and show up under a **Pattern folder** dropdown. They're an approximation: these presets were
made for Gouly Pro controllers, so each one uses its biggest zone, and its effect is matched to
the nearest of static, fade, star or chase. The files are Gouly's content and aren't part of
this repository.

## Patterns

A pattern is a list of `[red, green, blue, white]` values from 0 to 255, repeated along the
whole string. Warm white is the white channel only.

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
`gradual`, `scroll`, `stream`, `encircle`, `star`, `layer`, `phantom`, `pixel chase`, `undulation`,
`multi pulse`, `expanse`, `spectrum`, `spotlight`, `flicker`, `glitch`, `burst`, `drift`,
`sync fade`, `roll`, `extend`, `flame`) and a `speed` (1-10). Only static, gradual, star and pixel
chase have been checked against the app so far:

```yaml
action: gouly_lights.set_pattern
data:
  entity_id: light.backyard_lights
  effect: pixel chase
  speed: 6
  colours: [[255, 0, 0, 0], [0, 255, 0, 0]]
```

## Protocol notes

Commands go to Tuya DP 101 as base64. Every frame is `AA <cmd> ... <crc>`, where crc is
CRC-8/MAXIM over all bytes before it. The controller answers with `BB` frames.

| Frame | Meaning |
|---|---|
| `AA FC 00×8 crc` | State query. Reply `BB FC <on> <brightness> ...` |
| `AA F1 01 00×7 crc` | Sent before a pattern |
| `AA F6 <effect> <speed> 00 <flags> <brightness> <N> <4 params> <N × RGBW> crc` | Pattern. Effect = position in the app's 24-effect list (`01` Static, `03` Gradual, `08` Star, `0B` Pixel Chase; Pac-Man is Pixel Chase with params `00 08 00 00`). Up to 16 colours. Speed 1-10. Flags `04` for chase |
| `AA E5 00×8 crc` | Sent after a pattern |

Still unknown: the effect params, the rest of the `BB FC` report (byte 4 echoes the speed), the `AA EE` /
`AA EF` time frames, and other effect numbers. The light's `last_report` and `last_frame`
attributes and the `gouly_lights.send_frame` action are there to help decode them. Turn on debug
logging for `custom_components.gouly_lights` to see every frame sent and received.
