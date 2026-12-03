# Configuration

Install detail, every setup and options field, discovery, reconfiguring, the one-client limit and removal.

## Install detail

1. Open the repository in the Marketplace with the [README](../README.md#install)'s first button, download Envisalink Field Programmer, and restart Home Assistant (2026.3 or newer).
2. Disable any other integration connected to this Envisalink, such as `envisalink_new` or the built-in Envisalink integration: the module admits one TPI client at a time.
3. Add the integration with the README's second button. A module Home Assistant found on the network is also offered under Settings, Devices & services, with its address filled in.
4. Connect to the Envisalink: type the Envisalink password, and the address unless it was found. The port, 4025, waits under Address and port.
5. If The Envisalink is busy appears, another client still holds the module's session: disable it and press Submit to check again.
6. Your alarm panel: the panel model, partitions and zones are set for a VISTA-21iP with one partition and eight zones, and both codes are optional. Change what differs on your panel and press Submit.

Expected result: the device page shows one Partition entity (Disarmed on a disarmed panel) and one Closed or Open sensor per zone, as in the [README](../README.md)'s device screenshot. ![The Envisalink device page with the partition and eight zones](images/device.png)

The device page, captured against the test suite's fake TPI server.

If setup stops at The Envisalink is busy instead, another client holds the module's session; see [below](#the-envisalink-only-accepts-one-tpi-client-at-a-time).

Without the buttons: in HACS add `https://github.com/heidrickla/ha-envisalink-field-programmer` as a custom repository (category Integration) and download it, restart, then Settings, Devices & services, Add integration, Envisalink Field Programmer.

Manual: copy `custom_components/envisalink_field_programmer/` into your Home Assistant `config/custom_components/` directory and restart.

Home Assistant 2026.3 or newer is needed for two things: the DHCP discovery helper the config flow imports (2025.2), and the brands component that serves an integration's own `brand/` directory (2026.3). This integration ships its icon and logo in `custom_components/envisalink_field_programmer/brand/` and is in no brands repository.

`hacs.json` sets no `country`. That key filters the store listing to the countries it names and hides the repository from every other viewer. This integration speaks Envisalink TPI over TCP 4025 on the local network, with no cloud and no regional service, and the EyezOn module and the Honeywell VISTA and DSC PowerSeries panels behind it sell outside the United States.

![The Connect to the Envisalink setup screen with the Address and port section collapsed](images/setup.png)

The first setup screen asks for the address and the Envisalink password.

![The setup screen shown when the Envisalink is busy](images/busy.png)

When another client holds the module's one TPI session, setup says so and logs in again on Submit.

![The Your alarm panel setup screen with the panel model, partition and zone counts and the two optional codes](images/panel.png)

The last setup screen holds the panel model, the counts and the optional codes.

## Setup screens

| Screen | Field | Required | Description |
|---|---|---|---|
| Connect to the Envisalink | Host | yes | The Envisalink's IP address or hostname on your LAN. Not asked when discovery found the module; its address is then under Address and port. A changed address is followed: see [Discovery](#discovery) and [Reconfiguring](#reconfiguring). |
| Connect to the Envisalink | Envisalink password | yes | The password for the Envisalink's local web page. Not a panel code. |
| Address and port (collapsed) | Port | no | The TPI port, 4025 unless you changed it on the Envisalink's web page. |
| Your alarm panel | Alarm panel model | no | The panel behind the Envisalink, VISTA-21iP unless changed. Sets the zone and partition limits and, for field programming, which keystroke grammar is used and how much of it is verified. |
| Your alarm panel | Number of partitions | no | Partitions configured on the panel, 1 to 8 within the model's limit, 1 unless changed. One alarm control panel entity per partition. |
| Your alarm panel | Number of zones | no | Zones to create sensors for, 1 to 250 within the model's limit, 8 unless changed. Unused zones stay closed. |
| Your alarm panel | Default user code | no | A panel user code Home Assistant types to arm and disarm when a call supplies none: four digits, or four or six on a DSC panel. A code in any other form, given here or on a call, is refused before anything is typed. Blank means every arm and disarm needs a code. See [Safety](field-programming.md#safety-read-this). |
| Your alarm panel | Installer code | no | Enables field programming. Every guided operation types this code followed by `800` to open Program Mode. Blank leaves field programming off. |

The first screen logs in to the Envisalink before going on, so a wrong password ("The Envisalink rejected that password") or an unreachable address ("Could not connect") is caught there, with Address and port opened. A login the module answers with its prompt and then drops unanswered, which is how it turns a client away while another holds its TPI session, opens The Envisalink is busy, which logs in again on Submit. The test hands the module's single client slot back before the entry's own connection opens, and the entry tries a second time if the module has not caught up yet. The panel screen dials nothing. Both codes are stored in the options, where they can be changed or removed later.

## Options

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

## Discovery

Envisalink modules carry a MAC address from `00:1C:2A`, the block the IEEE registry assigns to Envisacor Technologies Inc., who make them. When one takes a DHCP lease, Home Assistant offers it under Settings, Devices & services as a discovered device with its address already filled in. Nothing is created automatically: the first screen asks only for the Envisalink password, with the address under Address and port, and the panel screen follows as usual.

Setting an entry up from a discovery also stores the module's MAC with it, which is the only way this integration can ever know one. TPI reports no serial number and no MAC of its own, so without that a module that reappears at a new address is indistinguishable from a second module. With it:

- A lease at a new address for a stored MAC moves that entry. The host, the unique id and the entry title follow, and the entry reloads. Nothing else has to be touched.
- An entry set up by hand at an address that later shows up in a lease adopts the MAC at that point, so the first move after that is handled too.

The device page also links to the Envisalink's own web page, which is where its password, network settings and firmware live.

## Reconfiguring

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

## The Envisalink only accepts one TPI client at a time

While `envisalink_new`, the built-in Envisalink integration or any other app is connected over TPI, the Envisalink's TPI server (port 4025) turns this integration away. Setup shows The Envisalink is busy when the module drops the login unanswered, and "Could not connect" when it refuses the connection outright; neither means the host, port or password is wrong. This is a limit of the module's firmware.

Check whether another integration holds the connection (Settings, Devices & services, find it, confirm it is enabled), disable it, and press Submit. The two integrations cannot both be connected at the same time, so plan your setup around whichever one you want active day to day (for example keep `envisalink_new` enabled for daily zone and arm status, and only temporarily disable it and enable this one when you need to do field programming).

The one client is also released and reclaimed rather than shared. An EVL-4 frees its slot only when it has seen the previous connection close, and a client that connects a few milliseconds later is dropped part-way through the login with no answer at all. So this integration waits for its own disconnect to land, the setup form waits a further half second after testing a login, and setup makes a second connection attempt before giving up on a module that is still catching up.

## Removing the integration

1. Settings, Devices & services, Envisalink Field Programmer, the three-dot menu on the entry, Delete. This closes the TPI session (freeing the Envisalink's single client slot for whatever you use next), removes the device and every entity, deletes the stored password and codes with the entry, and takes any repair issue it raised with it.
2. If you installed through HACS, remove the repository from HACS as well; for a manual install delete `custom_components/envisalink_field_programmer/` and restart Home Assistant.
3. Nothing else is left behind: the integration registers no dashboard resource and ships no card, so there is nothing to unregister.

Nothing is written to the panel by installing or removing the integration.
