# Changelog

Notable changes to this integration, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the version numbers follow [semantic versioning](https://semver.org/spec/v2.0.0.html).

Dates are the day the work landed on `main`, which is not the day a release was cut.

## [Unreleased]

## [0.8.8] - 2026-12-29

### Fixed

- Accept LF as well as CRLF in TPI login responses. The published barros001 Envisalink proxy sends LF; the previous reader waited for CRLF and timed out during setup. Outgoing framing and exact authentication checks are unchanged. An incomplete, malformed or rejected authentication response cannot establish a session. The original and fixed login were tested against the published proxy with a simulated panel; simultaneous panel programming has not been verified.

### Changed

- The field programming guide's "Check on your panel" table records the 2026-12-17 zone and timing writes on a VISTA-21iP, which it still listed as not run.
- The README is the short store page now that the integration is in the HACS default list: the HACS badge reads Default, and the panel runs moved from its "How it is checked" section to [Runs on a panel](docs/field-programming.md#runs-on-a-panel).

## [0.8.7] - 2026-12-17

### Fixed

- Guided zone and timing writes type each answer only after the keypad shows the prompt it answers, and stop at anything else. On a VISTA-21iP behind an EVL-4 on 2026-12-17 the blind `*56` sequence sent a `*` after `Set to Confirm? 0`, which the panel had already left on the `0`: the `*` took the filled-in zone 01, every later key answered the prompt before it, zone 2's values went to zone 1, the `1` for reporting answered `Program Alpha?` yes, and `*99` never left Program Mode. The panel also shows the zone summary again after the zone's last prompt, which the sequence did not expect. Now each prompt's keys go out once the Program Mode partition's display shows it; a display that is neither that prompt nor the next one, or no display for 10 seconds, stops the write with nothing more typed, Program Mode in doubt with its repair issue, and an error that names the prompt expected and what the keypad showed. Report code is typed as `01` or `00`, `Set to Confirm?` and `Program Alpha?` get `0` alone, and `00` quits the zone menu without a `*`.
- Timing writes set partition 1's entry only and leave partition 2's as it is; the services, the timing field names and the documentation say so.
- Auto-stay arm (`*84`) waits for its prompt too. After its one digit the VISTA-21iP moves on to `*85` (`Cross Zn Timer`) by itself; the write waits for that display and types only the `*` back to `Field?`, so `*85` keeps its value.
- Keypad updates for the Program Mode "Field?" prompt are no longer rejected as malformed. That prompt carries two hex digits (`FF`, `F9`) where a zone number usually is, which logged a "Rejected %00 keypad update" warning and dropped the update while an operation was in Program Mode.
- On an entry with two or more partitions, a disarmed display from another partition no longer ends Program Mode. Only the partition that showed the `Installer Code` prompt, or the one the opening sequence typed on, closes it with its disarmed display; otherwise only Contact ID 628 does. Before this, partition 2 staying disarmed while partition 1 was in Program Mode cleared the state and its repair issue, and arm, disarm and bypass were allowed again.

### Changed

- The device's network connection is passed to Home Assistant when the device info is built, instead of set on it afterwards, which Home Assistant deprecates.
- The README's How it is checked section records the zone and timing writes on an EVL-4 and VISTA-21iP.
- Auto-stay arm is refused on the VISTA-20P, 15P and 10P: the field their panels move on to after `*84` has not been checked, so the write could not wait for it. Set it at the keypad on those models.

### Removed

- Guided timing on the commercial VISTA-128BP/250BP. Its `*09`-`*12` builder is derived from the guide and has not been confirmed on a panel, so no guided operation is offered on these models; arm, disarm and bypass still work.

## [0.8.6] - 2026-12-13

### Fixed

- Guided operations recognise Program Mode from the keypad display when the panel sends no Contact ID 627 or 628. A VISTA-21iP behind an EVL-4 shows `Installer Code 20` on entry and its disarmed display after `*99`, and sends nothing else. Before this, every guided operation on that panel stopped after `800`.

### Changed

- The README's How it is checked section records the function key test on an EVL-4 and VISTA-21iP.

## [0.8.5] - 2026-12-03

### Fixed

- The continuous integration installer is uv 0.13.12, which carries the fix for PYSEC-2026-4321.
- Three connection tests wait for the disconnect or the unavailable state instead of a fixed delay, so a loaded host no longer fails them.

### Changed

- The README states the requirements, the expected result of setup and a documentation index, and shows refreshed screenshots plus the panel setup screen and the programming form.
- DEVELOPMENT.md has a contributing section; agent instruction files are gitignored.
- Code comments name `translations/en.json`, the only translation file shipped.

## [0.8.4] - 2026-11-17

### Fixed

- Rejected keypad reports now log the invalid field and length without exposing panel text, and diagnostics count rejections by field.
- Panel reports received during a pending Program Mode save are applied in order after it settles, without reusing a failed save's revision.
- Cancelling a keypad caller now waits for cleanup and then propagates cancellation; holder cleanup survives issue-sync failures.
- A repair whose Program Mode state could not be saved now gives a storage-specific reason and guidance.

## [0.8.3] - 2026-11-17

### Fixed

- Honeywell keypad reports with two-digit partition numbers now refresh partition state; malformed wire fields still cannot authorize a key.
- Cancelling an operation or repair no longer cancels the shared Program Mode save or strands keypad holders.
- A repair confirmation succeeds only after its CLOSED state is durably visible for the flow's revision.

## [0.8.2] - 2026-11-17

### Fixed

- Every keystroke now crosses one write gate that checks the operation's session revision, a fresh report for its partition, required disarmed state, and Program Mode ownership at the instant of writing and on retries.
- Malformed keypad reports are discarded before they can make a partition fresh or change its arm state.
- Only acknowledged keys can explain a 627; a module refusal during retry backoff cannot claim an unrelated Program Mode entry.
- A transition that clears Program Mode doubt becomes visible after its durable state is saved and read back.

## [0.8.1] - 2026-11-17

### Fixed

- A partition's arm state is unknown until a keypad report arrives on the current session, and the integration now asks for it: on setup, resume and every reconnect it changes the module's default partition to each tracked partition in turn (`^01`) and returns it to partition 1. A press that needs a report asks again and waits up to 5 seconds; if none comes it is refused with the partition named and what to do next. The alarm panel entity reads unknown until its partition reports. Whether a real Envisalink answers `^01` with a keypad report is unverified.
- A 627 is attributed to the operation only when its own keys explain it: a guided operation with its whole entry sent while the state is its own doubt, or an installer operation that has begun a key write. A second 627 ends a guided operation's binding, and any other 627 leaves the state open with no owner.
- A doubt raised for an operation whose keys never went out (the send failed before any write, or the first key was refused) is dropped when the operation ends, so no repair issue appears for it.
- A repair flow carries the revision of the state it was opened for as well as the generation. One opened for an older state aborts as stale, one submitted while an operation holds the keypad says so, and one submitted after the doubt ended says it is settled, each with its own wording.
- The doubt save reads the stored record back inside the save chain, and a newer record from a later save no longer counts as a failed save.
- The refusal and repair text no longer says the panel was opened by something else; it says keys may have gone out.

### Changed

- The transition table in PROGRAM_MODE_STATE.md is first in the file and has one row per event, with the rules for attributing a 627, dropping an unsent doubt and confirming a repair stated in it. The table-driven test checks the rows against the table and every event and mode pair for coverage.
- The interleaving property test starts the integration through its own setup, answers partition requests, compares the integration's Program Mode and 627 history with the model after every step, and submits repairs opened earlier.

## [0.8.0] - 2026-11-17

### Changed

- Program Mode has one transition function and a durable state record. A doubt is saved to this integration's own storage and the save completes before an operation's first key. Its generation and whether a 627 was seen survive disconnects, reloads and restarts. A repair confirms only its own generation while the keypad is idle; an in-progress doubt becomes a visible repair when the operation ends.
- Every partition's arm state is unknown after a disconnect or reload until that partition reports again. Guided entry waits for a fresh report and refuses an armed or arming partition.
- Progress counts keystrokes the module acknowledged with `00`, including when a command was retried after an overrun.

## [0.7.0] - 2026-11-04

### Changed

- Every guided operation types the installer code and `800`, then waits up to 10 seconds for the panel to report Program Mode Entry (Contact ID 627) before it sends anything else. Without the report it stops and says so, so a wrong installer code, an armed panel or a `*98` lockout no longer receives the rest of the sequence. For `program_function_key` that keeps the `A` to `D` letter, which is the key's emergency function outside Program Mode, from reaching a panel in normal mode.
- Every key is checked at the moment it is written, not when the keypad is taken, so a report that lands while a key waits for the command lock or an earlier acknowledgement is seen before that key goes out. Arm, disarm, bypass and unconfirmed `send_keystrokes` keys need Program Mode closed. A guided operation's entry keys need every tracked partition disarmed and nothing changed since its first key; each key after the entry needs the open state the panel reported for that entry, on the same connection, unchanged. After `*99` the operation waits for the panel to report leaving it (Contact ID 628).
- A guided operation is refused before anything is sent when any tracked partition is armed or arming, or when Program Mode is open or in doubt. It types on the keypad of partition 1; the partition being programmed is data at the `*56` or `*57` PARTITION prompt, bounded by the panel model as the device page bounds it: 1 to 3 for zones and function keys, 1 to 8 for timing, capped by the model's partition count.
- A guided operation holds the keypad from the entry to `*99`: arm, disarm, bypass and `send_keystrokes` wait for it, so none of their keys lands in a programming field.

### Added

- At 0.7.0 the repair issue held Program Mode uncertainty across reloads. Version 0.8.0 replaces that safety store with integration-owned durable state and a generation-checked repair flow.

### Fixed

- Arm, disarm, zone bypass and unconfirmed `send_keystrokes` are refused unless Program Mode is closed, so none of their keys lands in a programming field. A `send_keystrokes` call with `confirm_installer_risk` still goes through, as the way to type `*99` from Home Assistant.
- Arm, disarm, bypass and `send_keystrokes` to a partition above the entry's partition count are refused before any key, since nothing reports that partition's arm state here.
- A command whose acknowledgement the integration stopped waiting for, after a timeout or a cancelled call, holds the next command until that acknowledgement arrives, so each acknowledgement is matched to the command it answers. One that never arrives closes the session, which reconnects; a new session owes nothing from the last. No error is logged when an owed acknowledgement is failed with its session.

## [0.6.0] - 2026-10-30

### Changed

- Setup asks only for the Envisalink password, and the address unless DHCP discovery found it. The port waits in a collapsed Address and port section, which an error opens with what was typed kept.
- The first screen submits with Address and port left collapsed: the section opens holding the port and any discovered address, where before the frontend sent it empty and refused Submit with "Not all required fields are filled in."
- A last setup screen, Your alarm panel, holds the panel model, the partition and zone counts, the default user code and the installer code, all preset (VISTA-21iP, one partition, eight zones, no codes), so Submit finishes the setup. Both codes are stored in the options.
- The integration ships `translations/en.json` alone; `strings.json` is gone, and `hacs.json` drops `render_readme`.
- The README starts with the installation: My Home Assistant buttons for HACS and for adding the integration, then the setup screens in order.

### Added

- The Envisalink is busy: a setup step shown when the module prompts for the login and then hangs up unanswered, which it does while another client holds its one TPI session. It names the cause and logs in again on Submit. Reconfigure and reauthentication show the same cause as a form error.

## [0.5.3] - 2026-10-24

### Fixed

- `program_function_key` and the Program function key button press the chosen A, B, C or D key at the `*57` PRESS KEY TO PGM prompt, as the programming guide's page 12 gives it, where they had typed a digit 1 to 4. The sequence leaves the function key menu with `0` and `*` and nothing after it.

### Changed

- The keystroke guard accepts an A to D letter only directly after `*57` in a sequence that opens Program Mode, and only from the guided function key operation. `send_keystrokes` refuses every letter.
- The README lists the programming guide page for each guided keystroke, and PROGRAMMING.md gives the factory emergency function of each key.

## [0.5.2] - 2026-10-22

### Changed

- An arm or disarm takes the code as one keypad user code: four digits, or four or six on a DSC panel. Any other code is refused before a keystroke is sent.
- The programming form's switches, numbers and selects on the device page refuse a change by a signed-in user who is not an administrator, as the programming buttons do. Automations are unaffected.

## [0.5.1] - 2026-10-19

### Changed

- `send_keystrokes`, `program_zone`, `set_system_timing` and `program_function_key` are admin actions, and the three programming buttons refuse a press by a signed-in user who is not an administrator. Automations are unaffected. `toggle_zone_bypass` and the zone bypass switches stay open to every user.

## [0.5.0] - 2026-09-29

### Added

- `PROGRAMMING.md`, a first-time guide to programming a VISTA panel with this integration: the terms, what to prepare, which zone type fits which device, each change step by step on the device page, how to check it at the keypad, and how to get out of Program Mode or a `*98` lockout.
- A Zone doubling option (Not stated, Off, On) for the VISTA-21iP and 20P. With it On, `program_zone` programs zones 10 to 16 as doubled zones: zone type, partition and report code, then out, the prompts the panel shows for them.
- A `zone_connection` field on `program_zone` and a Zone connection select on the device page: an expansion zone is programmed once it is stated to be wired on a zone expander. The select clears after every press.

### Fixed

- `program_zone` sends the `*56` prompts each model's own guide lists. It had sent the VISTA-21iP's for every model and zone, so the keys after the report code could answer the wrong prompt. Doubled zones 10 to 16 were sent an input type the panel does not ask; the 15P and 10P, whose menus have no partition prompt, were sent a partition; the 10P's zone 1 was sent no hardwire type, which its menu asks; zones 9 and up were sent input type aux wired whatever they were. Zones whose prompts depend on what cannot be known are refused before anything is sent: zones 9 to 16 on a 21iP or 20P until Zone doubling is stated, zone 9 with it On, wireless and button zones, zone numbers the model does not have, and hardwire type zone doubling unless Zone doubling is On.
- The device page's Zone hardwire type offers only the wiring types the model has: the 15P and 10P have no zone doubling or double-balanced wiring.
- The life-safety refusal and the `confirm_unverified_model` descriptions named a keypad check the guide does not document and said every model other than the 21iP was unverified. They name the `*58` check and the commercial VISTA and DSC models.
- The keypad checks in the README, TROUBLESHOOTING.md and the `program_zone` action's description follow the VISTA-21iP programming guide: `#` plus a field number shows a timing field without changing it, and `*58` then a zone number shows a zone's programming. They had named "installer code + # + 56", which the guide does not document, and `*34`, which starts an edit of the exit delay instead of showing it.

## [0.4.2] - 2026-09-16

### Fixed

- Diagnostics redact the Envisalink's address, the module's MAC and the zone names. The config entry was dumped whole with only the password and the two alarm codes redacted, so a diagnostics file attached to a public issue carried the panel's address on the user's LAN and whatever text the user had typed as zone names.
- Diagnostics publish the last event's fields by allowlist: `partition`, `icon_led_hex`, `zone_or_beep_field`, `beep_hex`, `qualifier`, `cid_event`, `zone_or_user` and `response_code`, the keys the state machine consumes. Every other key is redacted with its name left in place. The %00 keypad update's `alpha` field carries the panel's own display text, which repeats the installer's zone descriptors ("FAULT 01 JANE DOE BEDROOM"), and %00 is the most frequent TPI event, so the file named rooms and people even with the zone-name option redacted. Any code that is not %00, not %03 and not a ^xx ack (%01, %02, %20 and %FF) has its whole payload copied to `raw`, which was dumped verbatim; %20 is the module's debug frame and carries free text.
- The documentation says what a DSC panel reaches. Three places said arm, disarm and bypass work on DSC while `panels/dsc.py` records that `client.py` speaks Honeywell TPI framing, so DSC arm, disarm and zone state need a transport of their own. A DSC selection reaches the panel with nothing.
- `tools/validate_local.py` matches development host names again. The name half of the published-tree scan called `globals().get("internal_names")`, nothing in the tree defined it, so no name could ever match. `internal_names` reads `HA_DEV_HOST_NAMES`, and the run's note states how many names it was given, so a scan given none does not read like a scan that found none.
- `.github/workflows/ci.yml` runs hassfest and the HACS action on a `v*` tag as well as on `main`. The newest release tag is the tree a store install and a HACS review read, and it was the one ref no check of this repository ran on.

### Changed

- `brand/logo.png` is 512x256 and `brand/logo@2x.png` is 1024x512, the sizes the other integrations in this set ship. The artwork is unchanged, fitted to the new canvas rather than stretched.
- `tools/validate_local.py` fails a `documentation` or `issue_tracker` URL whose host resolves on one network only, and pins the logo sizes instead of accepting the brands repository's shortest-side range.
- `tools/validate_local.py` also reads every text file the repository publishes and fails on a development host named anywhere in it. The manifest rule and the tree rule share one address table in `tools/_netblocks.py`: private, CGNAT, link-local, reserved, ULA and internal-suffix hosts fail both; loopback, the unspecified address and `localhost` fail the manifest rule only, since they name no machine here and are ordinary in a socket test.
- `tests/winposix.py` lets the `tests/ha` suite run on Windows. It stands in for the POSIX-only `fcntl` and `resource` imports in Home Assistant's own startup path, lets the ProactorEventLoop self-pipe through `pytest_socket`, and runs the suite on the selector loop, which `aiodns` accepts. It replaces `tools/winshim/`, which covered the first two and needed `PYTHONPATH` set on every invocation. `pyproject.toml` loads it with `addopts = "-p tests.winposix"`; it returns immediately off Windows.
- `[tool.mypy]` in `pyproject.toml` is Home Assistant core's own generated `[mypy]` block for 2026.8.3 plus `strict`. `python_version` is pinned to 3.14, `warn_unreachable` and core's `enable_error_code` list are on, and core's three `disable_error_code` entries replace `ignore_missing_imports`. The `tests.*` override drops `strict = false`, which mypy does not support per-module and which made it discard the whole section. `explicit-override` comes with core's list, so the 37 methods that override a Home Assistant base method carry `@typing.override`.
- `.github/workflows/dependabot-automerge.yml` is removed. Minor and patch bumps merged to `main` with no human reading them; the weekly grouped Dependabot pull requests stay.
- Module docstrings, the README, TROUBLESHOOTING.md and DEVELOPMENT.md state the protocol the hardware speaks without the narrative of how an earlier reading of it was corrected.
- No bold outside table cells in README.md, CHANGELOG.md, TROUBLESHOOTING.md, DEVELOPMENT.md and SECURITY.md. Counted 2026-09-16 over those five files, excluding fenced code and counting a line starting with a pipe as a table row: 122 spans outside table rows before this round, 0 after. 32 remain inside table cells, against 17 before, because three lists became tables.
- `[tool.ruff]` targets py314, the interpreter the workflow installs and the version the mypy block pins, and `line-length` is 88. 33 files are reformatted to it. `requires-python` is `>=3.14.2`: the source uses PEP 758 unparenthesised `except` tuples, and Home Assistant 2026.3.0, the oldest release `hacs.json` admits, itself declares `requires-python >=3.14.2`.
- `const.VERSION` carries the version, and `tools/validate_local.py` pins it against `manifest.json` and `pyproject.toml`.
- `tools/validate_local.py` scans `.html` as published text.
- `tools/validate_local.py` validates `hacs.json` against HACS's own `HACS_MANIFEST_JSON_SCHEMA` key list, which is `PREVENT_EXTRA`, and checks a `country` value against HACS's `LOCALE` list. An unknown key, a wrong type and a bad country code each failed the reviewer's `hacs/action` run while passing offline.
- `tools/validate_local.py` matches IPv6 in the published-tree scan. The two IPv6 blocks in `tools/_netblocks.py` were refused in the manifest URLs only: the literal matcher took dotted quads, and the URL pattern truncated a bracketed host at its opening bracket. A ULA and a link-local address, bare and in a URL, now fail the scan.
- The `no_installer_code` message names the options menu path with commas, the form the README, TROUBLESHOOTING.md and the issue template use.
- `hacs.json` sets no `country` and the README says why: the integration is local-only and the module and panels behind it sell outside the United States, so naming a country would hide the store listing and gate nothing.
- The tree holds no character above U+007F. Four right arrows and a vertical ellipsis in the bug report template and one em dash in DEVELOPMENT.md were the last six.
- `home-assistant/actions/hassfest` is pinned to 58bff37c.

## [0.4.1] - 2026-09-05

### Fixed

- Refusal messages name entities the way the user sees them. "Set X before pressing Y", "Y needs the Z switch on", and the life-safety and unverified-model refusals carried the English defaults of the button, field and switch names, whatever language Home Assistant runs in and whatever the user had renamed them to. They now read the names from the entity registry at the moment of the refusal.

## [0.4.0] - 2026-09-05

Field programming moves onto the panel's own device page, and the Lovelace card that used to carry it is gone. A user should not have to know how to add a custom card to change a zone type.

### Added

- A configuration entity per programming field, on the panel device. The zone to program, its type, partition, reporting, wiring style and response time; the timing field, its value and, on commercial panels, its partition; the function key, what it should do and its partition. Setting any of them changes nothing on the panel -- they are a form, held for as long as the entry is loaded.
- A button per operation: Program zone, Set system timing, Program function key. Each submits the current values through the same guided operation the action of the same name runs, so every guard is identical whichever way it is driven. A button refuses, saying which, when the confirm switch is off or a value it needs is unset.
- A Confirm programming switch that has to be on for any write, and turns itself off again after every attempt -- accepted, refused or failed. One confirmation authorizes exactly one write. Confirm life-safety zone type and Confirm unverified panel model work the same way and are spent by the same press; the second appears only on a model whose fields are not verified against its own programming guide.
- A Last programming result diagnostic sensor carrying the outcome (Accepted, Refused before sending, Failed while sending), which operation it was, and the reply that decided it. "Accepted" means the Envisalink acknowledged every keystroke, which is as far as this protocol sees; the panel's own opinion of what it stored is still only visible at the keypad.
- The device page offers only what the panel's dialect actually drives: a DSC entry gets no programming entities at all, and a commercial VISTA gets the timing form only, rather than buttons that always refuse.
- Diagnostics carry the programming form and the last result, which is what a report of "I programmed a zone and nothing happened" needs. No code is in either.

### Removed

- The bundled `envisalink-field-programmer-card` Lovelace card, and with it `frontend.py`, the committed card bundle, the `www/` source workspace, the `frontend` and `http` manifest dependencies, the npm build job in CI and the npm Dependabot job. A card placed on a dashboard shows as a missing custom element until it is deleted; nothing else is left behind, because the resource was registered at runtime and never written into a dashboard's resources.

### Changed

- The five actions are unchanged and still take the same fields. What moved is where their guards live: `field_programming_services.py` now exposes the three guided operations themselves, and the actions and the buttons are two front ends onto them.

## [0.3.1] - 2026-09-05

Everything here comes from running 0.3.0 against a real EVL-4 and a VISTA-21iP on 2026-09-05. The Envisalink admits one TPI client at a time and frees that slot only once it has seen the previous connection close; both defects below were that fact going unhandled.

### Fixed

- Reconfigure works on an entry that is loaded. The form's connection test wanted the same single session the running entry was holding, so it answered "Could not connect" whatever was typed, and host, port, password, panel model and the counts could not be changed without deleting the entry. The entry now hands its session over for the length of the test and takes it back straight afterwards. A form that leaves host, port and password alone is not tested at all, because a login proves nothing about a changed zone count, and the session is left undisturbed.
- Setup no longer races the module. The setup form's login test disconnected and the entry's own connection opened four milliseconds later, which the module dropped part-way through the login; the entry failed and came up on Home Assistant's retry five seconds afterwards. Disconnecting now waits for the close to land, the test waits a further half second, and setup makes one more attempt before failing the entry. A rejected password is still not retried, so reauthentication is as immediate as it was.
- A reconfigure during an outage no longer leaves the module busy. Handing the session over while the entry was mid-reconnect cancelled that reconnect without waiting for the cancellation to land, and the socket it had already opened stayed open until the garbage collector reached it -- so the connection test could still meet a module that thought its one slot was taken. The handover now waits the reconnect out, and a login cancelled part-way through closes its own socket.
- A dropped connection cannot be reported against the session after it. The read loop's parting "connection lost" could arrive once the next session was already up, which started a reconnect on top of a healthy connection. Disconnecting now waits that loop out before returning.

### Added

- The login handshake is logged at debug level. The prompt the module sent, the length of the password being sent, whether it is plain ASCII, whether it has whitespace around it, and the module's answer. The password itself is never logged and a test enforces that. This is what tells a password the module rejected apart from one that never arrived intact -- a distinction that could not be made at all while this was blind. See "Turning on debug logging" in the README.

## [0.3.0] - 2026-09-05

### Added

- A brand logo. `brand/` now ships a real landscape logo, the icon art beside the integration's name, at `logo.png` (504x160) and `logo@2x.png` (1008x320), alongside the 256x256 and 512x512 icons. Home Assistant serves all four out of the integration itself, so the name is drawn wherever the interface wants a logo rather than the icon being stretched into the space.
- DHCP discovery. An Envisalink that takes a lease from the `00:1C:2A` block (Envisacor Technologies, who make the module) is offered under Settings, Devices & services with its address filled in. The password still has to be typed, so nothing is set up unattended.
- The entry follows a module that moves. The MAC learned at discovery is stored with the entry; a later lease for that MAC at a different address updates the host, unique id and title and reloads the entry. An entry set up by hand at an address that later appears in a lease adopts the MAC then.
- Reconfigure step. Host, port, password, panel model and the zone and partition counts can be changed without deleting the entry, so entity ids and history survive. A blank password keeps the stored one; an address another entry already uses is refused.
- Lowering a zone or partition count deletes the entities above it. Setup removes the registry entries for the zones and partitions the entry no longer has, instead of leaving them in the entity list as unavailable forever. Entities below the count, and the ones that are not numbered, are left alone.
- A repair issue for a session that stays down. After five failed reconnects, about two and a half minutes, Settings, System, Repairs names the address and the usual cause, which is another client holding the Envisalink's single TPI session. It clears when the connection returns, and goes when the entry is deleted.
- A reauthentication step. A password the Envisalink rejects now asks for the current one instead of retrying forever.
- The device links to the Envisalink's own web page, and carries the module's MAC as a network connection once discovery has learned it.
- `icons.json`: an icon for each of the five actions and for the two diagnostic text sensors, which have no device class to supply one.
- Every config-flow field has a description under it explaining what to type.
- `quality_scale.yaml` records this integration against all 54 Integration Quality Scale rules, with a written reason on everything not done, and `tools/validate_local.py` checks those claims against the file set offline.
- README: removal instructions, discovery, reconfiguring, every field of every action, the installation and options parameters, the update model, example automations and troubleshooting.

### Changed

- Entity names are translated. Every entity takes its name from a translation key rather than an English literal, with the partition or zone number as a placeholder. A zone named in the options still shows that name as typed. The displayed names are unchanged, so entity ids do not move.
- Every error message is translated, including the keystroke-guard refusals and all six guided field-programming refusals. The refused keystroke sequence is still redacted before it is shown.
- The actions are registered when the component loads, not per entry, so calling one while the entry is unloaded gives a message naming the entry instead of an unknown-action error.
- The Envisalink password and both alarm codes are password fields and are never sent back to the browser. In the options a blank code field keeps the stored code and a remove switch clears it.
- The Last Event sensor is disabled by default. It changes on every keepalive acknowledgement, which is a state write every 30 seconds for a value only useful while debugging the protocol. Enable it in the entity settings if you want it; the bundled card does not use it.
- System Trouble is a diagnostic entity, alongside Last Event and Last User: it reports the panel's own health, not the security state.
- Arming, disarming and zone bypass are sent one at a time. Each writes a keystroke sequence and the client's lock is held per frame, so a script that armed two partitions at once, or a call that toggled several bypass switches together, could interleave their keypresses at the panel. Reads are unaffected and still run in parallel.
- Input mistakes in the actions are reported as validation errors without a traceback; a command the panel refuses is reported as a device error.
- A protocol or command failure during setup is a retry rather than an error, and the socket is released so the retry can log in again.
- Losing the connection logs one line at info level, and so does getting it back.
- The coordinator lives on the config entry rather than in `hass.data`, and its keepalive and reconnect tasks are tied to the entry's lifecycle.
- Minimum Home Assistant is now 2026.3, up from 2025.2. Two releases matter: 2025.2 first has the DHCP discovery helper this integration imports, and 2026.3 is where Home Assistant began serving an integration's own `brand/` directory. This integration is in no brands repository, so on anything older it loads with no icon anywhere in the interface. HACS enforces the floor.

### Removed

- The old `brand/logo.png`, which was a byte-for-byte copy of the icon and told the interface nothing the icon did not. A real logo replaces it, and `tools/validate_local.py` now fails a logo whose bytes match an icon's.

### Fixed

- A failure between logging in and the first zone timer dump left the Envisalink's single TPI session half open, so every retry looked like an unreachable host.
- `tools/validate_local.py` compared the `hacs.json` Home Assistant floor as text, where `"2026.10.0"` sorts below `"2026.3.0"`, so raising the floor past 2026.9 would have failed the check. It parses the parts as integers now; 2026.3.0 and above pass, below it fails.

## [0.2.1] - 2026-09-04

The last tagged release, cut before the work above. See its [release notes](https://github.com/heidrickla/ha-envisalink-field-programmer/releases/tag/v0.2.1).

## Earlier

The protocol rewrite, the panel model registry, the guided field-programming layer and the Lovelace card predate this file. See the commit history, and `DEVELOPMENT.md` for the TPI wire format and where it was read from.
