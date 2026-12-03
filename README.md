# Envisalink Field Programmer

[![CI](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml) [![Tests](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml) [![HACS](https://img.shields.io/badge/HACS-custom-orange.svg)](https://hacs.xyz) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Arm, disarm and watch a Honeywell/Ademco VISTA alarm panel over a local EyezOn Envisalink with no cloud, and change its zone types, delays and function keys from Home Assistant with guided installer field programming.

![The device page's Configuration and Diagnostic sections: the programming form, its three buttons and the result sensor](docs/images/programming.png)

Field programming on the panel's device page: the form, the Confirm programming switch, the three buttons and the last result.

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
| Panel | Honeywell/Ademco VISTA-21iP, 20P, 15P or 10P for full field programming; VISTA-128BP/250BP for timing only; see [Panel model support](docs/reference.md#panel-model-support) |
| Credentials | The Envisalink's web password; a panel user code and the installer code are optional |
| TPI session | The module's one TPI session, so any other Envisalink integration is disabled |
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

Admin only: a signed-in user who is not an administrator is refused; automations run them. Every guided write opens installer Program Mode. Read [Safety](docs/field-programming.md#safety-read-this) before the first one.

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
| [DEVELOPMENT.md](DEVELOPMENT.md) | Test environment, gates and contributing |
| [SECURITY.md](SECURITY.md) | Reporting a security issue |
| [CHANGELOG.md](CHANGELOG.md) | Changes by version |
| [Issues](https://github.com/heidrickla/ha-envisalink-field-programmer/issues) | Bug reports and requests |
| [LICENSE](LICENSE) | MIT |
