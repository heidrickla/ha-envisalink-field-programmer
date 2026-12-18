# Envisalink Field Programmer

Arm, disarm and watch a Honeywell/Ademco VISTA alarm panel over a local EyezOn Envisalink with no cloud, and change its zone types, delays and function keys from Home Assistant with guided installer field programming.

![Envisalink Field Programmer overview showing device info, the partition control and zone sensors](docs/images/device.png)

The Home Assistant device page with a simulated panel. See the [programming form](docs/field-programming.md#the-device-page) for guided writes.

[![CI](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml) [![Tests](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml) [![HACS](https://img.shields.io/badge/HACS-custom-orange.svg)](https://hacs.xyz) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Install

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=heidrickla&repository=ha-envisalink-field-programmer&category=integration)

Press the button, download Envisalink Field Programmer, and restart Home Assistant.

Manual install: copy `custom_components/envisalink_field_programmer/` into your Home Assistant `config/custom_components/` directory and restart.

Disable any other integration connected to this Envisalink first, such as `envisalink_new` or the built-in Envisalink integration: the module admits one TPI client at a time. Then add the integration:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=envisalink_field_programmer)

A module found on the network is also offered under Settings, Devices & services.

## Requirements

| Need | Detail |
|---|---|
| Module | EyezOn Envisalink EVL-3 or EVL-4 on the local network, TPI port 4025 reachable from Home Assistant |
| Panel | Honeywell/Ademco VISTA-21iP, 20P, 15P or 10P for full field programming; VISTA-128BP/250BP for arm, disarm and bypass only; see [Panel model support](docs/reference.md#panel-model-support) |
| Credentials | The Envisalink's web password; a panel user code and the installer code are optional |
| Home Assistant | 2026.3 or newer |

## Setup

| Field | What to enter |
|---|---|
| Host | The Envisalink's IP address or hostname. Not asked when discovery found it |
| Envisalink password | The password for the Envisalink's local web page, not a panel code |
| Port (Address and port) | 4025 unless you changed it on the Envisalink |
| Alarm panel model | The panel behind the Envisalink, default VISTA-21iP |
| Number of partitions | 1 to 8 within the model's limit, default 1 |
| Number of zones | 1 to 250 within the model's limit, default 8 |
| Default user code | Optional. The code typed to arm and disarm when a call gives none |
| Installer code | Optional. Turns on field programming; blank leaves it off |

Options (Configure):

- Default user code and Installer code replace the stored codes; a Remove box clears each.
- Keepalive interval, 10 to 300 seconds, default 30.
- Zone doubling, VISTA-21iP and 20P only: Not stated, Off or On.

Reconfigure changes the address, password, panel model and the zone and partition counts without losing the entry.

## What you get

| Kind | Name | What it shows or does |
|---|---|---|
| Alarm control panel | Partition (one per partition) | Arm away, home and night, disarm |
| Binary sensor | Zone N, one per zone | Open or closed, refreshed every 30 seconds |
| Switch | Zone N Bypass, one per zone | Bypasses the zone; disabled by default |
| Binary sensor (diagnostic) | System trouble | AC power, low battery, general trouble, installer mode |
| Sensors (diagnostic) | Last User, Last Event | Who last armed or disarmed each partition; the last raw panel event, disabled by default |
| Numbers, selects, switches (configuration) | Programming form | The fields for a zone, a timing value or a function key. Admin only |
| Buttons (configuration) | Program zone, Set system timing, Program function key | Run one guided write with Confirm programming on. Admin only |
| Sensor (diagnostic) | Last programming result | Accepted, Refused before sending or Failed while sending |
| Action | `program_zone`, `set_system_timing`, `program_function_key` | The guided writes, for automations. Admin only |
| Action | `send_keystrokes` | A raw keystroke string, guarded against opening Program Mode. Admin only |
| Action | `toggle_zone_bypass` | Bypass or un-bypass one zone; open to every user |
| Repairs | Envisalink is not answering; Program Mode may still be open | Name the usual cause, or settle a Program Mode left in doubt |

Administrators and automations can run guided writes. Read [Safety](docs/field-programming.md#safety-read-this) before opening installer Program Mode.

## Example

Bypass the garage zone overnight with its switch (enable the switch in the entity registry first):

```yaml
automation:
  - alias: Bypass the garage door overnight
    triggers:
      - trigger: time
        at: "22:00:00"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.envisalink_field_programmer_203_0_113_50_zone_5_bypass
```

At 22:00 the panel bypasses zone 5 and Zone 5 Bypass reads on. Entity ids follow your Envisalink's address; this one assumes an entry titled "Envisalink Field Programmer (203.0.113.50)".

## How it is checked

- 625 automated tests run against a simulated Envisalink that answers each key with the keypad displays captured from a real panel.
- On 2026-12-17 `program_zone` and `set_system_timing` ran on an EVL-4 and a VISTA-21iP, writing the values the panel already held. Zone 2 (entry/exit 1, partition 1, report code 10, zone doubled, response time 1) finished in 16 seconds and `*35` (entry delay 1, 60 seconds) in 8, each ending disarmed and ready. A `*58` and `#35` review at the keypad afterwards showed zone 1, zone 2 and both partitions' entry delays unchanged.
- On 2026-12-17 `*84` (auto-stay arm) was written as 0, the value it held, first key by key over the TPI and then by `set_system_timing` in 10 seconds. The panel moves on to `*85` by itself after the digit, and a `#84` review afterwards read 0.
- The build before typed the `*56` keys in one go. On that panel `Set to Confirm?` moves on at `0`, so its next `*` took zone 01 and every later key answered the prompt before it. That is why each answer now waits for its prompt.
- On 2026-12-13 `program_function_key` ran on the same panel: key A, partition 1, Default emergency (the value the key already held). The panel sent no Contact ID 627 or 628 over the TPI; Program Mode showed only on the keypad display, as `Installer Code 20` on entry and the disarmed display after `*99`. The operation finished in 10 seconds and left the panel disarmed and ready.
- Guided operations on the VISTA-20P, 15P and 10P use prompt lists from their installation guides and have not run on those panels.

## Documentation

| Page | Covers |
|---|---|
| [Configuration](docs/configuration.md) | Install detail, setup screens, options, discovery, reconfiguring, the one-client limit, removal |
| [Field programming](docs/field-programming.md) | Guided operations, keystroke sources, safety, backups, the device page form |
| [Reference](docs/reference.md) | Features, every action and its fields, examples, panel model support |
| [How it works](docs/how-it-works.md) | Push updates, polling, reconnects, protocol behaviour |
| [PROGRAMMING.md](PROGRAMMING.md) | Field programming step by step, for a first-time installer |
| [PROGRAM_MODE_STATE.md](PROGRAM_MODE_STATE.md) | The Program Mode state transition table |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Setup errors, refusals, repairs, debug logging |
| [Development](docs/development.md) | Test environment, gates and contributing |
| [SECURITY.md](SECURITY.md) | Reporting a security issue |
| [CHANGELOG.md](CHANGELOG.md) | Changes by version |
| [Issues](https://github.com/heidrickla/ha-envisalink-field-programmer/issues) | Bug reports and requests |
| [LICENSE](LICENSE) | MIT |
