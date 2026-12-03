# Envisalink Field Programmer

[![CI](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/ci.yml) [![Tests](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml/badge.svg)](https://github.com/heidrickla/ha-envisalink-field-programmer/actions/workflows/tests.yml) [![HACS](https://img.shields.io/badge/HACS-custom-orange.svg)](https://hacs.xyz) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A standalone Home Assistant custom integration for a Honeywell/Ademco VISTA alarm panel, bridged locally over an EyezOn Envisalink (EVL-3/EVL-4) module, with no cloud and no Total Connect, that adds guided installer field programming to arm, disarm and zone entities.

Envisalink Field Programmer talks the Envisalink TPI (Third Party Interface) protocol directly over TCP (port 4025) with its own asyncio client. It does not depend on `pyenvisalink` or any other integration.

## Screenshots

![The Connect to the Envisalink setup screen with the Address and port section collapsed](docs/images/setup.png)

The first setup screen asks for the address and the Envisalink password.

![The setup screen shown when the Envisalink is busy](docs/images/busy.png)

When another client holds the module's one TPI session, setup says so and logs in again on Submit.

![The Your alarm panel setup screen with the panel model, partition and zone counts and the two optional codes](docs/images/panel.png)

The last setup screen holds the panel model, the counts and the optional codes.

![The Envisalink device page with the partition and eight zones](docs/images/device.png)

The device page, captured against the test suite's fake TPI server.

![The device page's Configuration and Diagnostic sections: the programming form, its three buttons and the result sensor](docs/images/programming.png)

Field programming on the same device page: the form, the Confirm programming switch, the three buttons and the last result.

## Requirements

| Need | Detail |
|---|---|
| Home Assistant | 2026.3 or newer |
| Module | EyezOn Envisalink EVL-3 or EVL-4 on the local network, TPI port 4025 reachable from Home Assistant |
| Panel | Honeywell/Ademco VISTA; see [Panel model support](#panel-model-support) |
| Credentials | The Envisalink's web password; a panel user code and the installer code are optional |
| TPI session | The module's one TPI session, so any other Envisalink integration is disabled first |

## Installation

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=heidrickla&repository=ha-envisalink-field-programmer&category=integration)

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=envisalink_field_programmer)

1. Open the repository in HACS with the first button, download Envisalink Field Programmer, and restart Home Assistant (2026.3 or newer).
2. Disable any other integration connected to this Envisalink, such as `envisalink_new` or the built-in Envisalink integration: the module admits one TPI client at a time.
3. Add the integration with the second button. A module Home Assistant found on the network is also offered under Settings, Devices & services, with its address filled in.
4. Connect to the Envisalink: type the Envisalink password, and the address unless it was found. The port, 4025, waits under Address and port.
5. If The Envisalink is busy appears, another client still holds the module's session: disable it and press Submit to check again.
6. Your alarm panel: the panel model, partitions and zones are set for a VISTA-21iP with one partition and eight zones, and both codes are optional. Change what differs on your panel and press Submit.

Expected result: the device page shows one Partition entity (Disarmed on a disarmed panel) and one Closed or Open sensor per zone, as in the device screenshot above. If setup stops at The Envisalink is busy instead, another client holds the module's session; see [below](#the-envisalink-only-accepts-one-tpi-client-at-a-time).

Without the buttons: in HACS add `https://github.com/heidrickla/ha-envisalink-field-programmer` as a custom repository (category Integration) and download it, restart, then Settings, Devices & services, Add integration, Envisalink Field Programmer.

Manual: copy `custom_components/envisalink_field_programmer/` into your Home Assistant `config/custom_components/` directory and restart.

Home Assistant 2026.3 or newer is needed for two things: the DHCP discovery helper the config flow imports (2025.2), and the brands component that serves an integration's own `brand/` directory (2026.3). This integration ships its icon and logo in `custom_components/envisalink_field_programmer/brand/` and is in no brands repository.

`hacs.json` sets no `country`. That key filters the store listing to the countries it names and hides the repository from every other viewer. This integration speaks Envisalink TPI over TCP 4025 on the local network, with no cloud and no regional service, and the EyezOn module and the Honeywell VISTA and DSC PowerSeries panels behind it sell outside the United States.

### Setup screens

| Screen | Field | Required | Description |
|---|---|---|---|
| Connect to the Envisalink | Host | yes | The Envisalink's IP address or hostname on your LAN. Not asked when discovery found the module; its address is then under Address and port. A changed address is followed: see [Discovery](#discovery) and [Reconfiguring](#reconfiguring). |
| Connect to the Envisalink | Envisalink password | yes | The password for the Envisalink's local web page. Not a panel code. |
| Address and port (collapsed) | Port | no | The TPI port, 4025 unless you changed it on the Envisalink's web page. |
| Your alarm panel | Alarm panel model | no | The panel behind the Envisalink, VISTA-21iP unless changed. Sets the zone and partition limits and, for field programming, which keystroke grammar is used and how much of it is verified. |
| Your alarm panel | Number of partitions | no | Partitions configured on the panel, 1 to 8 within the model's limit, 1 unless changed. One alarm control panel entity per partition. |
| Your alarm panel | Number of zones | no | Zones to create sensors for, 1 to 250 within the model's limit, 8 unless changed. Unused zones stay closed. |
| Your alarm panel | Default user code | no | A panel user code Home Assistant types to arm and disarm when a call supplies none: four digits, or four or six on a DSC panel. A code in any other form, given here or on a call, is refused before anything is typed. Blank means every arm and disarm needs a code. See [Safety](#safety-read-this). |
| Your alarm panel | Installer code | no | Enables field programming. Every guided operation types this code followed by `800` to open Program Mode. Blank leaves field programming off. |

The first screen logs in to the Envisalink before going on, so a wrong password ("The Envisalink rejected that password") or an unreachable address ("Could not connect") is caught there, with Address and port opened. A login the module answers with its prompt and then drops unanswered, which is how it turns a client away while another holds its TPI session, opens The Envisalink is busy, which logs in again on Submit. The test hands the module's single client slot back before the entry's own connection opens, and the entry tries a second time if the module has not caught up yet. The panel screen dials nothing. Both codes are stored in the options, where they can be changed or removed later.

### Options

Settings, Devices & services, Envisalink Field Programmer, Configure.

| Field | Description |
|---|---|
| Default user code | Replaces the stored default user code. Blank keeps the stored code. |
| Remove the stored default user code | Clears it, so every arm and disarm needs a code again. |
| Installer code | Enables field programming. Every guided action types this code followed by `800` to open Program Mode. Blank keeps the stored code. |
| Remove the stored installer code | Clears it and disables field programming. |
| Keepalive interval | Seconds between keepalive polls that detect a silently dead connection, 10 to 300, default 30. Zone state is refreshed every 30 seconds regardless. |
| Zone doubling | VISTA-21iP and 20P only. Not stated, Off or On: whether any of board zones 2 to 8 is wired for zone doubling (hardwire type ZD). On makes zones 10 to 16 the doubled zones and removes zone 9; Off leaves zones 9 to 16 to a zone expander or wireless. The keypad check of zones 2 to 8 (`*58`) shows each one's hardwire type under HW; zone doubling is type 3, ZD. Guided zone programming refuses zones 9 to 16 while it is Not stated. |

The stored codes are never shown in the form, only whether one is set. Saving the options reloads the entry.

### Discovery

Envisalink modules carry a MAC address from `00:1C:2A`, the block the IEEE registry assigns to Envisacor Technologies Inc., who make them. When one takes a DHCP lease, Home Assistant offers it under Settings, Devices & services as a discovered device with its address already filled in. Nothing is created automatically: the first screen asks only for the Envisalink password, with the address under Address and port, and the panel screen follows as usual.

Setting an entry up from a discovery also stores the module's MAC with it, which is the only way this integration can ever know one. TPI reports no serial number and no MAC of its own, so without that a module that reappears at a new address is indistinguishable from a second module. With it:

- A lease at a new address for a stored MAC moves that entry. The host, the unique id and the entry title follow, and the entry reloads. Nothing else has to be touched.
- An entry set up by hand at an address that later shows up in a lease adopts the MAC at that point, so the first move after that is handled too.

The device page also links to the Envisalink's own web page, which is where its password, network settings and firmware live.

### Reconfiguring

Settings, Devices & services, Envisalink Field Programmer, the three-dot menu on the entry, Reconfigure. The entry keeps its entities, its history and its entity ids, except for the zones and partitions dropped by lowering a count, which are described below the table.

| Field | Description |
|---|---|
| Host | The Envisalink's current address. Changing it moves the entry there. |
| Port | The TPI port, 4025 unless you changed it on the Envisalink's web page. |
| Envisalink password | Blank keeps the stored password. Type one only to change it. |
| Alarm panel model | The panel behind the Envisalink; sets the zone and partition limits and the field-programming grammar. |
| Number of partitions | Lowering this deletes the entities of the partitions above it when the entry reloads. |
| Number of zones | Lowering this deletes the entities of the zones above it when the entry reloads. |

The counts are checked against the selected model before anything is dialled. An address another entry already uses is refused. The default user code and the installer code are not touched here; they live in the options.

The login is proved at the new address before the entry is changed, but only when there is something to prove: a form that leaves host, port and password alone changes nothing a login could test, so nothing is dialled and the running session is left alone. When one of the three did change, the entry hands its TPI session over for the length of the test and takes it back straight afterwards, because the Envisalink admits only one client at a time (see below). Entities are unavailable for that second or two. An entry that is mid-reconnect when the form is submitted hands over just the same: the reconnect is stopped and the connection it had already opened is closed before the test dials, so the test does not meet a module still counting that connection against its one slot. If the test fails, the form comes back with the error and the entry carries on exactly as it was.

Lowering a count reloads the entry, and setup then deletes the registry entries for the zones or partitions above the new count: the zone sensor and its bypass switch, or the alarm control panel and its Last User sensor. Home Assistant would otherwise keep them forever as unavailable entities, because an entity that is simply no longer added is never removed on its own. Anything below the new count, and the entities that are not numbered, are untouched. Raising the count again creates the entities fresh; they take the same entity ids unless something else has claimed them in the meantime.

### The Envisalink only accepts one TPI client at a time

While `envisalink_new`, the built-in Envisalink integration or any other app is connected over TPI, the Envisalink's TPI server (port 4025) turns this integration away. Setup shows The Envisalink is busy when the module drops the login unanswered, and "Could not connect" when it refuses the connection outright; neither means the host, port or password is wrong. This is a limit of the module's firmware.

Check whether another integration holds the connection (Settings, Devices & services, find it, confirm it is enabled), disable it, and press Submit. The two integrations cannot both be connected at the same time, so plan your setup around whichever one you want active day to day (for example keep `envisalink_new` enabled for daily zone and arm status, and only temporarily disable it and enable this one when you need to do field programming).

The one client is also released and reclaimed rather than shared. An EVL-4 frees its slot only when it has seen the previous connection close, and a client that connects a few milliseconds later is dropped part-way through the login with no answer at all. So this integration waits for its own disconnect to land, the setup form waits a further half second after testing a login, and setup makes a second connection attempt before giving up on a module that is still catching up.

### Removing the integration

1. Settings, Devices & services, Envisalink Field Programmer, the three-dot menu on the entry, Delete. This closes the TPI session (freeing the Envisalink's single client slot for whatever you use next), removes the device and every entity, deletes the stored password and codes with the entry, and takes any repair issue it raised with it.
2. If you installed through HACS, remove the repository from HACS as well; for a manual install delete `custom_components/envisalink_field_programmer/` and restart Home Assistant.
3. Nothing else is left behind: the integration registers no dashboard resource and ships no card, so there is nothing to unregister.

Nothing is written to the panel by installing or removing the integration.

## Why this exists (and how it relates to `envisalink_new`)

[`ufodone/envisalink_new`](https://github.com/ufodone/envisalink_new) is a mature, actively maintained HACS integration that already covers arm/disarm, zone/partition status, and bypass switches for both DSC and Honeywell panels well. Home Assistant's built-in [Envisalink](https://www.home-assistant.io/integrations/envisalink) integration, set up in YAML on `pyenvisalink`, covers the same basics. If all you want is basic alarm control, use one of those.

This integration's reason to exist is guided installer field programming: a structured, plain-language layer over Vista's `*56`/`*57` keypad programming language (zone types, entry/exit timing, function keys), with strong confirmation gates given the fire/UL-safety stakes of getting installer programming wrong. Nothing else exposes this through Home Assistant today. Arm, disarm, status and zone entities are included.

Typical uses:

- Retype a zone (say, a former window contact now on a motion detector) from the Home Assistant UI instead of at the keypad, with the zone type chosen by name rather than by remembering that Perimeter is 3.
- Change the exit delay for a season, or assign a keypad function key, as a scripted, repeatable action.
- Arm, disarm, watch zones and bypass one for the night, all locally.

## Features

- Setup in two screens: the Envisalink password (and its address unless discovered), then the panel with its model, counts and optional codes already set to defaults. An optional installer code turns on field programming, and on a VISTA-21iP or 20P the Zone doubling option says how zones 9 to 16 are programmed. See [Panel model support](#panel-model-support) for the full model list and what each one's support level means.
- DHCP discovery: an Envisalink that takes a lease is offered with its address filled in, and one that later moves takes its entry with it. See [Discovery](#discovery).
- Reconfigure without losing the entry: address, password, panel model and the zone and partition counts. See [Reconfiguring](#reconfiguring).
- One `alarm_control_panel` entity per partition: arm away/home/night, disarm.
- One `binary_sensor` per zone (open/closed), plus per-zone `switch` entities for bypass (disabled by default in the entity registry; enable the ones you want).
- A system trouble `binary_sensor` (AC power, low battery, general trouble per partition, plus installer mode), filed as a diagnostic entity.
- Diagnostic sensors: last user to arm or disarm each partition, and the last raw panel event (disabled by default: it changes on every keepalive acknowledgement, so enable it only while debugging the protocol).
- A repair issue when the Envisalink stops answering for several minutes, naming the usual cause: another client holding its single TPI session.
- Guided field programming on the device page: a configuration entity per programming field, a button per operation, a Confirm programming switch that has to be on for any write and turns itself off again afterwards, and a diagnostic sensor carrying the last result. Nothing to install and no dashboard card to add. See [The device page](#the-device-page).
- Guided field-programming actions `program_zone`, `set_system_timing` and `program_function_key`, the same operations for automations, plus the lower-level `send_keystrokes` and `toggle_zone_bypass`; see [Actions](#actions) and [Safety](#safety-read-this).
- Diagnostics download (Settings, Devices & services, Envisalink Field Programmer, Download diagnostics) with the password, both codes, the Envisalink's address, its MAC and your zone names redacted, and a count of rejected keypad reports by field; see [Backups](#backups-what-this-can-and-cant-capture).

## How it updates

The connection is push-driven (`local_push`): the integration keeps one TCP session open to the Envisalink and updates entities the moment the panel reports a change (keypad updates, partition state, CID events). Two things run on a timer because the protocol offers nothing better:

- A keepalive poll every 30 seconds (adjustable in the options), purely to notice a silently dead connection.
- A zone timer dump request every 30 seconds, the only source of zone open/closed state a Honeywell panel gives over TPI. Zone sensors are therefore up to 30 seconds behind a door; partition state is immediate.

When the session drops, every entity becomes unavailable, one line is logged at info level, and the integration reconnects with a backoff that starts at 5 seconds and caps at 5 minutes. When it is back, one more line is logged, zone state is refreshed, and each tracked partition's keypad report is requested (the module's default partition is changed to each in turn and returned to partition 1). If the Envisalink rejects the stored password, the entry asks you to re-authenticate instead of retrying.

After five failed reconnects, about two and a half minutes, a repair issue appears under Settings, System, Repairs. It names the address and the usual cause, which is another client holding the Envisalink's single TPI session, and it clears itself as soon as the connection comes back.

## Field programming

New to programming a VISTA panel? [PROGRAMMING.md](PROGRAMMING.md) explains the terms, what to prepare, which zone type fits which device, each change step by step on the device page, how to check it at the keypad, and how to get out of trouble.

Three guided operations, each translating validated, structured input into the exact keystroke sequence Vista expects (see `custom_components/envisalink_field_programmer/field_programming.py`, built from the ADEMCO VISTA-21iP/VISTA-21iPSIA Programming Guide, K14488PRV3):

- `envisalink_field_programmer.program_zone`: zone type (offered as plain-language options like "Perimeter (instant)" or "Fire (smoke/heat detector)", not raw Vista field numbers), partition, reporting and wiring settings for one zone.
- `envisalink_field_programmer.set_system_timing`: exit delay, entry delay 1/2, and auto-stay-arm.
- `envisalink_field_programmer.program_function_key`: assign the keypad's A/B/C/D function keys.

This is a curated subset, not the full installer field set. Output and relay programming (`*79`/`*80`/`*81`), alpha descriptors (`*82`) and the installer-only configurable zone types (90 and 91) are out of scope.

Each operation has two front ends onto the same code: the entities and buttons on the panel's [device page](#the-device-page), which is where a person does this, and the [action](#actions) of the same name, for automations. The guards live in the operation, not in either front end, so they are identical whichever way it is driven.

Every one of these always opens the panel's installer Program Mode (typing the installer code followed by `800`), which is why they require an installer code configured and an explicit confirmation -- the Confirm programming switch on the device, or `confirm: true` in the action; see [Safety](#safety-read-this).

After `800` each one waits up to 10 seconds for the panel to report Program Mode Entry, Contact ID event 627, which the Envisalink forwards as a `%03` frame, and sends nothing more without it. Every key is checked at the moment it is written, not when the keypad is taken, so a report that lands while a key waits for its turn is seen before that key goes out. The entry needs Program Mode closed before its first key, each entry key needs every tracked partition disarmed and nothing changed since the first key, and each key after the entry needs the open state the panel reported for that entry, on the same connection, with nothing changed since. After `*99` the operation waits for the panel to report leaving it (Contact ID 628). Every guided operation types on the keypad of partition 1, which every entry tracks: Program Mode governs the whole panel, and the partition being programmed is an answer at the `*56` or `*57` PARTITION prompt, not the keypad the keys go to. That answer is bounded by the panel model, as on the device page: 1 to 3 for zones and function keys and 1 to 8 for commercial timing, capped by the model's partition count. It holds the keypad from the entry to `*99`, so an arm, disarm, bypass or `send_keystrokes` call waits for it.

The integration owns Program Mode state as CLOSED, OPEN or DOUBT, with an operation id, a doubt generation and a durable record of whether 627 was seen. Its state transition table is in [PROGRAM_MODE_STATE.md](PROGRAM_MODE_STATE.md). Before an operation types its first key, it saves the doubt to its own storage and waits for that save. A repair issue mirrors an ended doubt; it is not the safety store. A repair flow can settle only the generation and revision it was opened for, while no operation holds the keypad; a repair opened for an older state aborts as stale, and one submitted after the doubt ended or while an operation holds the keypad says so. During an operation the System trouble diagnostic shows installers_mode; an ERROR repair appears if it ends unresolved. A 628 settles it; an armed report settles it only if no 627 was seen since the doubt began and the keypad is idle. A disconnect preserves that 627 history and makes every partition arm state unknown until its next fresh report. A partition reads unknown, and is never taken as disarmed or absent, until a keypad report arrives on the current session. A press that needs one asks for it, waits up to 5 seconds, and otherwise refuses with the partition named and says to try again or raise or lower the partition count with Reconfigure. Guided entry refuses unknown or armed partitions. A doubt raised for keys that never went out (the send failed before any write) is dropped when the operation ends.

### Where each keystroke comes from

Pages are in the ADEMCO VISTA-21iP/VISTA-21iPSIA Programming Guide, K14488PRV3 10/12 Rev B. The VISTA-20P, 15P and 10P guides give the same commands; [Panel model support](#panel-model-support) lists the differences.

| Keystrokes | Field or prompt | Guide |
|---|---|---|
| `<installer code>800` | Open Program Mode | Page 4, "To enter programming mode", method B |
| `*99` | Leave Program Mode, re-enterable by code | Page 4, Programming Mode Commands |
| `*56`, then one entry and `*` per prompt: SET TO CONFIRM, ENTER ZN NUM, summary, ZONE TYPE, PARTITION, REPORT CODE, HARDWIRE TYPE, RESPONSE TIME or INPUT TYPE, PROGRAM ALPHA, `00` to quit | Zone programming | Page 11, "*56 Zone Programming Menu Mode" |
| Zone type codes | ZONE TYPE | Page 21, "Zone Type Definitions" |
| `*34`, `*35`, `*36` and the value | Exit delay, entry delay 1, entry delay 2 | Page 5, Data Field Programming Form |
| `*84` and the value | Auto stay arm | Page 7, Data Field Programming Form |
| `*57` | Function key menu | Page 4 ("Unlabeled keypad keys (known as ABCD keys)") and page 12 |
| `A` to `D`, then `*` | PRESS KEY TO PGM: the function key itself, one of the four keys beside the digit keys | Page 12, "*57 Function Key Programming" |
| `1` to `3`, then `*` | PARTITION | Page 12 |
| `00` to `08`, then `*` | KEY "A" FUNC; `*` returns to the key prompt | Page 12, options 00 to 08 |
| `0`, then `*` | Leave the function key menu for data field mode | Page 12 |

The Envisalink carries each key as one `^03` keypress frame. Over that link a bare `A` to `D` is the key's emergency function, so the keystroke guard passes a letter only directly after `*57` in a sequence that opens Program Mode, and `send_keystrokes` never sends one. The letter goes out only after the panel has reported Program Mode, so a wrong installer code, an armed panel or a `*98` lockout stops the sequence at `800`.

## Safety (read this)

Opening Vista's installer Program Mode gives access to every data field on the panel, including fire-zone and UL-listing-relevant settings, and once inside, most functions (including disarm) are unavailable until you exit. At worst that means a physical power cycle to get out. Two important specifics:

- Program Mode opens via `<installer code>800`, for example `4112800` with the factory-default code. A Vista panel has no `*8` menu; that sequence is the DSC one, and the Envisalink TPI spec's generic installer-mode warning describes it. See `programming.py`'s module docstring.
- The TPI protocol cannot read back what is on the keypad display. Every field-programming operation here is blind: if a keystroke sequence has a bug, or the panel is in an unexpected state, there is no channel to detect it before it is too late. The device page shows you the field values you are about to send, and the result sensor shows what the module said about them. Nothing can show you what the panel did in response. The one step the panel does report is opening Program Mode (Contact ID 627), and every guided operation waits for it.

Given that, this integration:

- Checks raw sequences for the Program Mode trigger before sending, and routes every key from every operation through one per-write gate in the coordinator. The gate checks the session, a fresh partition report, required disarmed state and Program Mode ownership before each key and retry.
- Requires an explicit confirmation for every guided write -- the Confirm programming switch on the device page, or `confirm: true` in the action -- because they always open Program Mode by design, plus an additional life-safety confirmation on a zone whenever the target zone type is fire or CO, because this integration cannot verify what a zone's current type is before overwriting it.
- Types nothing past `<installer code>800` until the panel reports Program Mode Entry (Contact ID 627), and checks every key at its write: each later key goes out only while that report is still the latest on the same connection. Refuses before typing anything, and stops part-way, when any tracked partition is armed or arming or when Program Mode is open or in doubt. Holds the keypad for the whole sequence, so no other keystroke lands inside it. Leaves a repair issue whenever an operation ends without the panel reporting Program Mode closed, and refuses every other keystroke send, unless confirmed as installer work, until that is settled.
- Spends the confirmation on the device page after every button press, so one confirmation authorizes exactly one write.
- Puts no raw keystroke field on the device page. The guided form is what is offered there; `send_keystrokes` exists for anything it does not cover, and carries its own confirmation.
- Treats zone bypass (`toggle_zone_bypass`, `*1zz#`) as the one keystroke sequence that is always allowed without confirmation, because it is an ordinary end-user keypad function that never opens Program Mode.
- Lets only an administrator program the panel: `send_keystrokes`, `program_zone`, `set_system_timing`, `program_function_key`, the three programming buttons and the programming form's switches, numbers and selects refuse a signed-in user who is not one. Automations and scripts started by the system run them. Zone bypass, as an action or a zone's switch, is open to every user.
- Never logs the installer code, the user code or the Envisalink password, redacts them in diagnostics, and masks any run of four or more digits in a guard error before it reaches the log, an error message or the result sensor.

With a default user code stored, the alarm control panel entity arms and disarms without asking for a code. Leave it blank and every arm and disarm needs the code on the call.

If you do not need field programming, ignore it entirely and do not configure an installer code. Arm, disarm, status and zone bypass never touch any of this.

## Backups: what this can and can't capture

Home Assistant's standard Download diagnostics button (on this integration's entry) captures a timestamped JSON snapshot of everything Home Assistant currently knows: partition, zone and system state, armed mode, open and bypassed zones, trouble flags, last user, plus what the programming form currently holds and what became of the last button press. Grab one before you experiment with field programming. The file is safe to attach to a public issue: the password, the default user code, the installer code, the Envisalink's address, its MAC and your zone names are all redacted. The last event carries only the fields the state machine reads; every other field of it, including the keypad's display text and any unparsed frame payload, is redacted by name.

What it cannot capture: the panel's actual installer field programming (zone types, entry/exit delays, alpha descriptors, output/relay assignments, communicator settings). The TPI protocol has no command that reads that data back; it only exposes live status events (icon-LED keypad state, realtime CID events, the zone timer dump), never the underlying `*56`/`*58`/`*79`/`*80`/ `*82`-style configuration fields. To back up your panel's programming you need to either:

- Walk each installer menu field at the keypad and record it by hand, or
- Use a Honeywell-side tool (Compass Downloader, Total Connect installer access) if you have access to one.

A tool that claims to read back Vista programming over a keypad-emulation link like this one is not getting it from TPI; that data does not come back over the wire.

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

Guided zone programming (the `*56` menu): set one zone's type, partition, reporting and wiring. Always opens Program Mode, so an installer code must be configured and `confirm` must be true. Available on the residential VISTA models; the commercial VISTA and DSC models refuse it (see [Panel model support](#panel-model-support)).

The panel asks different questions for different zones, and the keystrokes follow the model's own guide:

| Zones | Sent after zone type, partition and report code |
|---|---|
| Board zones (1 to 8; 1 to 6 on the 15P and 10P) | Hardwire type where the model asks it (zones 2 to 8; 2 to 6 on the 15P; 1 to 6 on the 10P), then response time |
| 10 to 16 with [Zone doubling](#options) On (21iP, 20P) | Nothing more: the base zone's wiring and response time apply |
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

Guided edit of a single timing data field. Always opens Program Mode, so an installer code must be configured and `confirm` must be true. Available on the residential VISTA models (system-wide fields) and the commercial VISTA-128BP/250BP (partition-specific fields, provisional).

| Field | Required | Description |
|---|---|---|
| `entry_id` | yes | Config entry to program. |
| `field` | yes | Timing field id for this panel. Residential VISTA: `34` exit delay, `35` entry delay 1, `36` entry delay 2, `84` auto-stay arm. Commercial VISTA: `09` to `12`, entry/exit delay 1 and 2. An id the selected model does not have is refused. |
| `value` | yes | Residential exit and entry delays: seconds, 0 to 96, or the field's extended-time codes; auto-stay arm: 0 to 3. Commercial fields: units of 15 seconds, 0 or 2 to 15 (4 is 60 seconds). |
| `partition` | no, default `1` | Partition to program, 1 to 8. Used only by panels with partition-specific timing (commercial VISTA); ignored for residential. |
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

A script that sets the exit delay to 60 seconds. It opens Program Mode, so run it only when nobody is relying on the panel for the next few seconds, and check the result at the keypad afterwards: `#34` inside Program Mode shows the exit delay without changing it ([PROGRAMMING.md](PROGRAMMING.md#check-the-result-at-the-keypad)):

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

## The device page

Field programming lives on the panel's own device page: Settings, Devices & services, Envisalink Field Programmer, then the device. There is nothing to add to a dashboard and no card to install. Everything below is in the device's Configuration section, except the result, which is under Diagnostic.

Setting any of these changes nothing on the panel. They are a form. The panel hears nothing until you press a button, and a button refuses unless Confirm programming is on.

| Field | Entity | Notes |
|---|---|---|
| Zone to program | Zone to program (number) | 1 to 64, within the model's zone count. |
| Zone type | Zone type (select) | Plain-language names, not Vista codes. |
| Partition | Zone partition (select) | 1 to 3, as the `*56` menu takes. |
| Reporting | Zone reports to monitoring station (switch) | On by default. |
| Wiring style | Zone hardwire type (select) | Board zones that ask it; offers only the model's wiring types. |
| Response time | Zone response time (select) | Board zones only. |
| Expansion zone connection | Zone connection (select) | Wired on a zone expander, or wireless. Needed for zones 9 and up that are not doubled zones; cleared after every press. Not shown on the 10P. |
| Timing field | Timing field (select) | Only the fields this panel's dialect has. |
| Timing value | Timing value (number) | Range checked against the chosen field on press. |
| Timing partition | Timing partition (select) | Commercial panels only, where timing is per partition. |
| Function key | Function key (select) | A, B, C or D. |
| Function key action | Function key action (select) | Arm Away, Show the time, and so on. |
| Function key partition | Function key partition (select) | 1 to 3, as the `*57` menu takes. |

Three buttons submit what the form holds: Program zone, Set system timing, Program function key. Each one runs exactly the operation the action of the same name runs.

The safety model is the Confirm programming switch. It has to be on for any write, and it turns itself off again after every attempt -- whether the panel accepted the sequence, a guard refused it, or the module never answered. One confirmation authorizes one write, so a switch left on cannot arm a later press nobody meant. Two more switches work the same way and are spent by the same press:

- Confirm life-safety zone type, needed to program a zone to a fire or CO type. Nothing can read back what type a zone is now, so this is the only thing standing between a slip and a silenced smoke detector.
- Confirm unverified panel model, shown only for a model whose field numbers are not verified against its own programming guide (the commercial VISTA panels). Not shown on the models built from their own guide, because there is nothing there to acknowledge.

Last programming result (diagnostic) reports what became of the last press: `Accepted`, `Refused before sending`, or `Failed while sending`, with the reply that decided it in its `detail` attribute and which operation it was in `action`. Note what "Accepted" means: the Envisalink acknowledged every keystroke, which is as far as this protocol can see. The panel's own opinion of what it stored is still only visible at the keypad.

What the device page offers depends on the panel model: a DSC entry gets none of this (no guided operation is driven for that family), and a commercial VISTA gets the timing form only, with arm, disarm and bypass unaffected.

The form is held in memory for as long as the entry is loaded. Reloading the entry or restarting Home Assistant clears it back to unset, which is deliberate: a half-filled programming form should not survive a restart and be submitted later out of context.

## Protocol behaviour

| Behaviour | Detail |
|---|---|
| One TPI client | The Envisalink serves one client at a time. See [above](#the-envisalink-only-accepts-one-tpi-client-at-a-time). |
| No read-back | Nothing about the panel's programming can be read over TPI. Past the Program Mode Entry report every field-programming action is blind and must be checked at the keypad. |
| No entry-delay state | Exit delay is detected from the keypad's display text. Entry delay, "pending", is not represented, matching the reference `pyenvisalink` implementation. |
| Zone state lags up to 30 seconds | That is the zone timer dump cadence. Partition state is immediate. |
| Bypass state is optimistic | The panel does not say which zone was bypassed, so the switch assumes success and clears with the partition's bypass flag. |
| Commercial VISTA: timing only | Arm, disarm, bypass and guided timing. The device page leaves the zone fields out. |
| DSC PowerSeries: reference | `client.py` speaks Honeywell TPI framing. The DSC dialect supplies the section grammar and the zone-type table and sends nothing. |
| The programming form is not remembered | It lives in memory while the entry is loaded and clears on a reload or restart. |
| The panel has no identity over TPI | No serial and no MAC, so an entry is identified by its address. A module's MAC is known only if a DHCP discovery supplied it, and that is what lets a move be followed. |

## Troubleshooting

Hit "Could not connect", a config entry that fails to set up, a request to re-authenticate, an action refused as "not loaded", or a programming button that refuses? See [TROUBLESHOOTING.md](TROUBLESHOOTING.md). It covers the real issues hit setting this up: connection errors including the single-TPI-client limit, a Home Assistant update breaking compatibility, what each programming refusal means, and what to check when field programming does not seem to have done anything.

Check Settings, System, Repairs too: a session that has been down for a few minutes puts the reason there rather than leaving it in the log.

### Turning on debug logging

Nothing here needs a restart or a change to `configuration.yaml`. In Developer tools, Actions, run `logger.set_level` with:

```yaml
action: logger.set_level
data:
  custom_components.envisalink_field_programmer: debug
```

Set it back to `info` the same way when you are done. What you get is the login handshake in full: the prompt the module sent, the length of the password being sent, whether it is plain ASCII and whether it has whitespace around it, and the module's answer. The password itself is never written to the log, and a test enforces that. This is what tells a password the module rejected (`answered 'FAILED'`) apart from a password that never arrived intact (`answered None`, meaning the module closed the connection without replying, which usually means it has not yet noticed the previous client leave). Reconnect attempts, refused commands and the zone timer dumps log at the same level.

## Tests

What the automated test suite exercises (`pytest tests/`; the count is in the CI run):

- TPI wire protocol: sentinel stripping, frame parsing and per-event field tokenizing (`%00` keypad updates, `%03` realtime CID events, `%FF` zone timer dumps) against hand-built frames.
- Login handshake, keepalive, disconnect and reconnect, one-keystroke-per-frame transmission, and acknowledgements that arrive late or never (a command given up on holds the next until its acknowledgement arrives, and one that never does closes the session), against an asyncio TCP server standing in for the Envisalink and speaking the same protocol (`tests/helpers.py::FakeEnvisalinkServer`), not a mocked transport.
- State machine: icon-LED flag decoding into partition state (ready, armed mode, alarm, trouble, AC/battery), zone open/closed detection from the periodic zone timer dump, and CID-event-based installer-mode and last-armed/disarmed-user tracking.
- Keystroke safety guard: every branch (valid characters, Program Mode detection with and without a known installer code, confirmation override).
- Program Mode handling uses fake panels and a derandomized interleaving property test. It covers 627 and 628 reports, armed and unknown partitions, disconnects and reloads, stale and in-progress repair flows, acknowledgements, overruns and refusals. Each menu key requires this operation's unchanged 627; a normal key is refused while Program Mode may be open.
- A property test (Hypothesis, derandomized) generates interleavings of 627, 628, armed and disarmed reports from tracked, untracked and garbled partitions, held and late acknowledgements, cancelled writers, dropped sessions, reconnects, reloads, repairs, and everyday, guided and installer writers, against the real coordinator and client over an in-memory session. A reference model folds the same steps by the rules above without reading the integration's state; every keypress is checked against it at its write, and the integration's Program Mode and whether it saw a 627 must equal the model's after every step. The integration is started by its own setup, so the restore path is covered, and repairs opened earlier are submitted later against the model's rule for a stale one.
- Field-programming keystroke translation: every builder function (zone programming for each residential model's zone layout under each Zone doubling setting, system timing including the extended-delay codes, function keys) checked against exact expected keystroke strings, both as pure unit tests and end to end against the fake TPI server.
- Config flow with recovery from every error, reauth, options, entity creation, setup failure handling, disconnect and reconnect, action refusals, diagnostics redaction, and all three field-programming actions' confirm / confirm_life_safety / installer-code gates: against the real Home Assistant config-entry machinery via `pytest-homeassistant-custom-component`, still driven by the fake TPI server.

### Check on your own panel

These behaviours are built from the TPI protocol reference and the programming guide. Check each on your own panel before relying on it:

| Behaviour | Built from | Check on your panel |
|---|---|---|
| Arm and disarm by keystrokes | User code plus a mode digit, the mechanism a physical keypad uses. | Arming and disarming a live partition end to end. |
| Zone bypass `*1zz#` | Standard Vista/Ademco keypad behaviour. | Bypassing a zone on your panel revision. |
| Zone open/closed from `%FF` | Decode logic matching the reference `pyenvisalink` implementation. | Reading a zone that is genuinely open and one that is closed. |
| Exit-delay detection | A substring check for "You may exit now" or "May Exit Now" against the keypad's free-text display. Fuller alpha-text parsing is not attempted (see `state_machine.py`), so entry-delay state is not represented, as in the reference implementation. | Watching an exit delay run on the panel. |
| The Program Mode reports | The TPI reference's `%03` realtime Contact ID events, 627 Program Mode Entry and 628 Program Mode Exit. | A guided operation that completes. Without the 627 it stops after `800`; without the 628 it reports the exit unconfirmed. |
| The field-programming keystroke sequences | The programming guide's documented prompt flow: `*56` zone prompt order, the `*57` function key prompts, numbered data field entry ([sources](#where-each-keystroke-comes-from)). | Programming a non-critical zone and reading the result at the keypad. |

Test any field-programming change on a non-critical zone first and verify it at the physical keypad ([PROGRAMMING.md](PROGRAMMING.md#check-the-result-at-the-keypad)) before trusting it on a fire or security zone.

## Panel model support

You pick your panel model in the config flow. Support is delivered through a dialect layer (`custom_components/envisalink_field_programmer/panels/`) that separates the panel-agnostic guided UI from the family-specific keystroke grammar and zone-type data.

The wrong keystrokes on a fire or security panel can silence a smoke detector or lock the panel up, and TPI gives no read-back to catch it. Every model therefore carries a verification level, and guided programming against anything below Verified requires `confirm_unverified_model: true` on top of the normal confirmations.

| Model | Family | Verification | Notes |
|---|---|---|---|
| VISTA-21iP | Honeywell VISTA | Verified | Built from its own programming guide (K14488PRV3). The reference implementation. |
| VISTA-20P / 15P | Honeywell VISTA | Verified | Cross-checked field by field against the VISTA-15P/20P Programming Guide: program-mode entry, `*56`/`*57` menus, `*34`/`*35`/`*36`/`*84` timing, and the whole zone-type table are identical to the 21iP. The 15P has zones 1-6, 9-34 and 49-56, one partition, and a `*56` menu without the partition prompt, zone doubling or double-balanced wiring. |
| VISTA-10P | Honeywell VISTA | Verified | Cross-checked against the VISTA-10P Programming Guide. Same grammar and zone types; zones 1-6 hardwired, 9-24 wireless and 49-56 buttons, single partition. Its `*56` menu has no partition prompt and asks hardwire type on zones 1 to 6, zone 1 included. |
| VISTA-128BP / 250BP | Honeywell VISTA | Provisional, timing only | Commercial panels (K5894PRV6): `<code>8000` entry, partition-specific `*09`-`*12` timing, `#93` zone menu. Guided timing (its own dialect, Provisional, so it needs `confirm_unverified_model`); guided zone programming is refused. Arm, disarm and bypass. |
| DSC PC1555 / 1555MX / 1575 / 5010 / 5020 / 1616 / 1832 / 1864 | DSC PowerSeries | Provisional, guided disabled | Section-based (`*8` + code) grammar and zone-definition reference from the DSC manuals (PC1616/1832/1864 v4.6, PC1555MX, PC5020), with the installer-mode guard. Section keystroke builders (`build_dsc_zone_definitions`, `build_dsc_partition_timing`) are in the dialect; the transport speaks Honeywell TPI framing, so nothing is sent to a DSC panel. |

The four Verified residential VISTA panels are fully field-programmable. The commercial VISTA panels add guided timing at Provisional, so check the result at the keypad; arm, disarm and bypass work on them. The DSC models are selectable for the zone-type reference the dialect carries and send nothing to the panel. Planned: a commercial `#93` zone builder and a DSC transport.

## Development

See [DEVELOPMENT.md](DEVELOPMENT.md) for the environment setup, how to contribute, the asyncio test-harness traps, and where the protocol and programming-guide data came from. Quick start on Linux with Python 3.14:

```bash
python3.14 -m venv .venv
.venv/bin/pip install "pytest-homeassistant-custom-component==0.13.357" "mypy==1.18.2" "ruff==0.15.21" "hypothesis==6.170.10"
for gate in tests mypy ruff validate; do PYTHON=.venv/bin/python tools/gates.sh $gate; done
```

`.github/workflows/tests.yml` runs the same steps on every push with Home Assistant installed; `.github/workflows/ci.yml` runs the `hassfest` and HACS validation actions. `custom_components/envisalink_field_programmer/quality_scale.yaml` records this integration against all 54 Integration Quality Scale rules: 49 done and 5 exempt, each exemption with a written reason.

## Documentation

| Document | Covers |
|---|---|
| [PROGRAMMING.md](PROGRAMMING.md) | Field programming step by step, for a first-time installer |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Setup errors, refusals and what each means |
| [PROGRAM_MODE_STATE.md](PROGRAM_MODE_STATE.md) | The Program Mode state transition table |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Test environment, gates and contributing |
| [SECURITY.md](SECURITY.md) | Reporting a security issue |
| [CHANGELOG.md](CHANGELOG.md) | Changes by version |

## License

MIT; see [LICENSE](LICENSE).
