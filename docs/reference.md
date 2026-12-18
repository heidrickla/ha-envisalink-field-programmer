# Reference

Why this integration exists, its features, every action with its fields, examples and panel model support.

## Why this exists (and how it relates to `envisalink_new`)

[`ufodone/envisalink_new`](https://github.com/ufodone/envisalink_new) is a HACS integration that covers arm/disarm, zone/partition status, and bypass switches for both DSC and Honeywell panels. Home Assistant's built-in [Envisalink](https://www.home-assistant.io/integrations/envisalink) integration, set up in YAML on `pyenvisalink`, covers the same basics. If all you want is basic alarm control, use one of those.

This integration's reason to exist is guided installer field programming: a structured, plain-language layer over Vista's `*56`/`*57` keypad programming language (zone types, entry/exit timing, function keys), with strong confirmation gates given the fire/UL-safety stakes of getting installer programming wrong. Arm, disarm, status and zone entities are included.

Typical uses:

- Retype a zone (say, a former window contact now on a motion detector) from the Home Assistant UI instead of at the keypad, with the zone type chosen by name rather than by remembering that Perimeter is 3.
- Change the exit delay for a season, or assign a keypad function key, as a scripted, repeatable action.
- Arm, disarm, watch zones and bypass one for the night, all locally.

## Features

- Setup in two screens: the Envisalink password (and its address unless discovered), then the panel with its model, counts and optional codes already set to defaults. An optional installer code turns on field programming, and on a VISTA-21iP or 20P the Zone doubling option says how zones 9 to 16 are programmed. See [Panel model support](#panel-model-support) for the full model list and what each one's support level means.
- DHCP discovery: an Envisalink that takes a lease is offered with its address filled in, and one that later moves takes its entry with it. See [Discovery](configuration.md#discovery).
- Reconfigure without losing the entry: address, password, panel model and the zone and partition counts. See [Reconfiguring](configuration.md#reconfiguring).
- One `alarm_control_panel` entity per partition: arm away/home/night, disarm.
- One `binary_sensor` per zone (open/closed), plus per-zone `switch` entities for bypass (disabled by default in the entity registry; enable the ones you want).
- A system trouble `binary_sensor` (AC power, low battery, general trouble per partition, plus installer mode), filed as a diagnostic entity.
- Diagnostic sensors: last user to arm or disarm each partition, and the last raw panel event (disabled by default: it changes on every keepalive acknowledgement, so enable it only while debugging the protocol).
- A repair issue when the Envisalink stops answering for several minutes, naming the usual cause: another client holding its single TPI session.
- Guided field programming on the device page: a configuration entity per programming field, a button per operation, a Confirm programming switch that has to be on for any write and turns itself off again afterwards, and a diagnostic sensor carrying the last result. Nothing to install and no dashboard card to add. See [The device page](field-programming.md#the-device-page).
- Guided field-programming actions `program_zone`, `set_system_timing` and `program_function_key`, the same operations for automations, plus the lower-level `send_keystrokes` and `toggle_zone_bypass`; see [Actions](#actions) and [Safety](field-programming.md#safety-read-this).
- Diagnostics download (Settings, Devices & services, Envisalink Field Programmer, Download diagnostics) with the password, both codes, the Envisalink's address, its MAC and your zone names redacted, and a count of rejected keypad reports by field; see [Backups](field-programming.md#backups-what-this-can-and-cant-capture).

## Actions

Every action takes an `entry_id`, the config entry it should drive. In the UI the config entry picker fills it in. In YAML, every entity from this integration carries a `config_entry_id` attribute, so `{{ state_attr('alarm_control_panel.envisalink_field_programmer_203_0_113_50_partition', 'config_entry_id') }}` resolves it without copying an id by hand.

Every action except `toggle_zone_bypass` needs an administrator when a signed-in user calls it. Calling an action while the entry is not loaded, or with an id no entry has, is refused with a clear message rather than failing silently. Refusals for bad input (an unsupported panel, a missing installer code, a guarded sequence) are validation errors and carry no traceback; a command the Envisalink refuses or never acknowledges is reported as a device error.

### `envisalink_field_programmer.send_keystrokes`

Send a raw ECP keystroke string to a partition, as if typed on a keypad. Refused if the sequence looks like it opens installer Program Mode, or while Program Mode is open or in doubt, unless `confirm_installer_risk` is true. Prefer the guided actions; this is for anything they do not cover.

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry to send to. |
| `partition` | yes | Partition number, 1 to 8. |
| `keys` | yes | Keystrokes: digits, `*` and `#` only. |
| `confirm_installer_risk` | no, default `false` | Must be `true` to send a sequence that opens Program Mode, or to type into one that is open or in doubt. |

### `envisalink_field_programmer.toggle_zone_bypass`

Bypass or un-bypass a single zone with the standard `*1zz#` keypad sequence. Never opens Program Mode and needs no installer code. The resulting `bypassed` state is set optimistically, since the panel does not acknowledge which zone was bypassed; it clears when the partition's bypass flag clears.

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry that owns the zone. |
| `zone` | yes | Zone number, 1 to 64. |

### `envisalink_field_programmer.program_zone`

Guided zone programming (the `*56` menu): set one zone's type, partition, reporting and wiring. Always opens Program Mode, so an installer code must be configured and `confirm` must be true. Available on the residential VISTA models; the commercial VISTA and DSC models refuse it (see [Panel model support](#panel-model-support)). Each answer is typed only after the keypad shows its prompt, and any other display stops the write with nothing more typed and Program Mode left in doubt ([how](field-programming.md#each-answer-waits-for-its-prompt)). Zone 3 as Perimeter on partition 1 with installer code 4112 types `4112800*56003**03*1*01*0*1**000**99`.

The panel asks different questions for different zones, and the keystrokes follow the model's own guide:

| Zones | Sent after zone type, partition and report code |
|---|---|
| Board zones (1 to 8; 1 to 6 on the 15P and 10P) | Hardwire type where the model asks it (zones 2 to 8; 2 to 6 on the 15P; 1 to 6 on the 10P), then response time |
| 10 to 16 with [Zone doubling](configuration.md#options) On (21iP, 20P) | Nothing more: the base zone's wiring and response time apply |
| Expansion zones stated `wired_expander` | Input type aux wired |

Refused before anything is sent: zone 9 with zone doubling On; zones 9 to 16 on a 21iP or 20P while Zone doubling is Not stated; an expansion zone without `zone_connection`, or stated `wireless` (a 5800 transmitter's serial is enrolled at the keypad); every expansion zone on the 10P, whose expansion zones are wireless only; button zones (49 and up); a zone number the model does not have; hardwire type zone doubling while Zone doubling is not On. The 15P and 10P menus have no partition prompt, so none is sent there.

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry that owns the zone. |
| `zone_number` | yes | Zone number, 1 to 64. |
| `zone_type` | yes | Vista zone type code: `0` Not used, `1` Entry/Exit (primary), `2` Entry/Exit (secondary), `3` Perimeter (instant), `4` Interior (follower), `6` Panic (silent), `7` Panic (audible), `8` Auxiliary 24-hour, `9` Fire (smoke/heat), `10` Interior with delay, `12` Monitor (trouble only), `14` Carbon monoxide, `16` Fire with verification, `23` No alarm response, `24` Silent burglary. |
| `partition` | yes | Partition the zone belongs to, 1 to 3 (the `*56` menu takes one digit, 1 to 3). |
| `report_enabled` | no, default `true` | Whether faults and alarms on this zone are reported to the monitoring station. |
| `hardwire_type` | no, default `"0"` | Wiring for the board zones that ask it: `"0"` end-of-line resistor, `"1"` normally closed, `"2"` normally open, `"3"` zone doubling (21iP and 20P, with Zone doubling On), `"4"` double-balanced (21iP and 20P). Ignored for other zones. |
| `response_time` | no, default `"1"` | Loop response for board zones: `"0"` 10 ms, `"1"` 350 ms, `"2"` 700 ms, `"3"` 1.2 s. |
| `zone_connection` | for expansion zones | How the zone is connected now: `wired_expander` (a 4219/4229 zone expander) or `wireless`. Required for zones 9 and up that are not doubled zones. |
| `confirm` | yes | Must be `true`. This always opens Program Mode. |
| `confirm_life_safety` | no, default `false` | Must be `true` when `zone_type` is 9, 14 or 16. Getting a smoke or CO detector's zone wrong silences it. |
| `confirm_unverified_model` | no, default `false` | Must be `true` for any panel model not verified against its own programming guide. Verify the result at the keypad. |

### `envisalink_field_programmer.set_system_timing`

Guided edit of a single timing data field. Always opens Program Mode, so an installer code must be configured and `confirm` must be true. Available on the residential VISTA models; the commercial VISTA and DSC models refuse it (see [Panel model support](#panel-model-support)). It writes partition 1's entry only: after partition 1's two digits it presses `*`, which leaves partition 2's entry as it is. Each key is typed only after the keypad shows the prompt it answers ([how](field-programming.md#each-answer-waits-for-its-prompt)). Entry delay 1 of 60 seconds with installer code 4112 types `4112800*3560**99`.

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry to program. |
| `field` | yes | Timing field id for this panel. Residential VISTA: `34` exit delay, `35` entry delay 1, `36` entry delay 2, each partition 1's entry; `84` auto-stay arm, on the VISTA-21iP only (the 20P, 15P and 10P refuse it: the field their panels move on to after `*84` has not been checked). An id the selected model does not have is refused. |
| `value` | yes | Partition 1's new value. Residential exit and entry delays: seconds, 0 to 96, or the field's extended-time codes; auto-stay arm: 0 to 3. |
| `partition` | no, default `1` | Partition to program, 1 to 8. Reserved for partition-specific timing; every driven panel ignores it and writes partition 1's entry. |
| `confirm` | yes | Must be `true`. This always opens Program Mode. |
| `confirm_unverified_model` | no, default `false` | Must be `true` for any panel model not verified against its own programming guide. |

### `envisalink_field_programmer.program_function_key`

Guided assignment of one keypad function key (the `*57` menu, guide page 12). Always opens Program Mode, so an installer code must be configured and `confirm` must be true. Residential VISTA only. Key A set to Arm Away on partition 1 with installer code 4112 types `4112800*57A*1*03*0**99`.

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry to program. |
| `key` | yes | Which function key: `A`, `B`, `C` or `D`. |
| `partition` | yes | Partition the key acts on, 1 to 3. |
| `action` | yes | `0` default emergency, `1` single-button paging, `2` display time, `3` arm away, `4` arm stay, `5` arm night-stay, `6` step arming, `7` output device command, `8` communication test. |
| `confirm` | yes | Must be `true`. This always opens Program Mode. |
| `confirm_unverified_model` | no, default `false` | Must be `true` for any panel model not verified against its own programming guide. |

## Examples

Entity ids below assume an entry titled "Envisalink Field Programmer (203.0.113.50)"; yours follow your Envisalink's address.

Bypass the garage zone every night at 22:00 and lift the bypass in the morning, using the switch entity (enable it in the entity registry first):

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
  - alias: Lift the garage bypass in the morning
    triggers:
      - trigger: time
        at: "06:30:00"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.envisalink_field_programmer_203_0_113_50_zone_5_bypass
```

Tell someone when the Envisalink drops off the network (every entity goes unavailable together, so watching one is enough):

```yaml
automation:
  - alias: Envisalink connection lost
    triggers:
      - trigger: state
        entity_id: alarm_control_panel.envisalink_field_programmer_203_0_113_50_partition
        to: unavailable
        for: "00:05:00"
    actions:
      - action: notify.notify
        data:
          message: The Envisalink has been unreachable for five minutes.
```

A script that sets the exit delay to 60 seconds. It opens Program Mode, so run it only when nobody is relying on the panel for the next few seconds, and check the result at the keypad afterwards: `#34` inside Program Mode shows the exit delay without changing it ([PROGRAMMING.md](../PROGRAMMING.md#check-the-result-at-the-keypad)):

```yaml
script:
  set_exit_delay_to_one_minute:
    alias: Set the exit delay to 60 seconds
    sequence:
      - action: envisalink_field_programmer.set_system_timing
        data:
          entry_id: "{{ state_attr('alarm_control_panel.envisalink_field_programmer_203_0_113_50_partition', 'config_entry_id') }}"
          field: "34"
          value: 60
          confirm: true
```

Retype zone 6 as an interior follower, reporting on, standard wiring:

```yaml
action: envisalink_field_programmer.program_zone
data:
  entry_id: "{{ state_attr('alarm_control_panel.envisalink_field_programmer_203_0_113_50_partition', 'config_entry_id') }}"
  zone_number: 6
  zone_type: 4
  partition: 1
  report_enabled: true
  confirm: true
```

Retype zone 20, on a wired zone expander, as a perimeter zone:

```yaml
action: envisalink_field_programmer.program_zone
data:
  entry_id: "{{ state_attr('alarm_control_panel.envisalink_field_programmer_203_0_113_50_partition', 'config_entry_id') }}"
  zone_number: 20
  zone_type: 3
  partition: 1
  zone_connection: wired_expander
  confirm: true
```

## Panel model support

You pick your panel model in the config flow. Support is delivered through a dialect layer (`custom_components/envisalink_field_programmer/panels/`) that separates the panel-agnostic guided UI from the family-specific keystroke grammar and zone-type data.

The wrong keystrokes on a fire or security panel can silence a smoke detector or lock the panel up, and TPI gives no read-back to catch it. Every model therefore carries a verification level, and guided programming against anything below Verified requires `confirm_unverified_model: true` on top of the normal confirmations.

| Model | Family | Verification | Notes |
|---|---|---|---|
| VISTA-21iP | Honeywell VISTA | Verified | Built from its own programming guide (K14488PRV3). The reference implementation. |
| VISTA-20P / 15P | Honeywell VISTA | Verified | Cross-checked field by field against the VISTA-15P/20P Programming Guide: program-mode entry, `*56`/`*57` menus, `*34`/`*35`/`*36`/`*84` timing, and the whole zone-type table are identical to the 21iP. The 15P has zones 1-6, 9-34 and 49-56, one partition, and a `*56` menu without the partition prompt, zone doubling or double-balanced wiring. |
| VISTA-10P | Honeywell VISTA | Verified | Cross-checked against the VISTA-10P Programming Guide. Same grammar and zone types; zones 1-6 hardwired, 9-24 wireless and 49-56 buttons, single partition. Its `*56` menu has no partition prompt and asks hardwire type on zones 1 to 6, zone 1 included. |
| VISTA-128BP / 250BP | Honeywell VISTA | Provisional, guided disabled | Commercial panels (K5894PRV6): `<code>8000` entry, partition-specific `*09`-`*12` timing, `#93` zone menu. The timing builder and field table are kept as reference and nothing guided is sent until timing is confirmed on a panel (its own dialect). Arm, disarm and bypass work. |
| DSC PC1555 / 1555MX / 1575 / 5010 / 5020 / 1616 / 1832 / 1864 | DSC PowerSeries | Provisional, guided disabled | Section-based (`*8` + code) grammar and zone-definition reference from the DSC manuals (PC1616/1832/1864 v4.6, PC1555MX, PC5020), with the installer-mode guard. Section keystroke builders (`build_dsc_zone_definitions`, `build_dsc_partition_timing`) are in the dialect; the transport speaks Honeywell TPI framing, so nothing is sent to a DSC panel. |

The four Verified residential VISTA panels are fully field-programmable. The commercial VISTA panels send no guided operation, and arm, disarm and bypass work on them. The DSC models are selectable for the zone-type reference the dialect carries and send nothing to the panel. Planned: a commercial `#93` zone builder and a DSC transport.
