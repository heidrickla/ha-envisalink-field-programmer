# Field programming

## Guided operations

New to programming a VISTA panel? [PROGRAMMING.md](../PROGRAMMING.md) explains the terms, what to prepare, which zone type fits which device, each change step by step on the device page, how to check it at the keypad, and how to get out of trouble.

Three guided operations, each translating validated, structured input into the keystrokes Vista expects (see `custom_components/envisalink_field_programmer/field_programming.py`, built from the ADEMCO VISTA-21iP/VISTA-21iPSIA Programming Guide, K14488PRV3, and the prompts a VISTA-21iP showed on 2026-12-17):

- `envisalink_field_programmer.program_zone`: zone type (offered as plain-language options like "Perimeter (instant)" or "Fire (smoke/heat detector)", not raw Vista field numbers), partition, reporting and wiring settings for one zone.
- `envisalink_field_programmer.set_system_timing`: exit delay and entry delay 1/2. It writes partition 1's entry and leaves partition 2's as it is. Auto-stay arm (`*84`) is written on the VISTA-21iP; the 20P, 15P and 10P refuse it, since the field their panels move on to after `*84` has not been checked.
- `envisalink_field_programmer.program_function_key`: assign the keypad's A/B/C/D function keys.

This is a curated subset, not the full installer field set. Output and relay programming (`*79`/`*80`/`*81`), alpha descriptors (`*82`) and the installer-only configurable zone types (90 and 91) are out of scope.

Each operation has two front ends onto the same code: the entities and buttons on the panel's [device page](#the-device-page), which is where a person does this, and the [action](reference.md#actions) of the same name, for automations. The guards live in the operation, not in either front end, so they are identical whichever way it is driven.

Every one of these always opens the panel's installer Program Mode (typing the installer code followed by `800`), which is why they require an installer code configured and an explicit confirmation -- the Confirm programming switch on the device, or `confirm: true` in the action; see [Safety](#safety-read-this).

After `800` each one waits up to 10 seconds for the panel to report Program Mode Entry and sends nothing more without it. The report is Contact ID event 627, which the Envisalink forwards as a `%03` frame, or the keypad's Program Mode entry prompt (`Installer Code` with field `20`), which is all a VISTA-21iP behind an EVL-4 sends. Every key is checked at the moment it is written, not when the keypad is taken, so a report that lands while a key waits for its turn is seen before that key goes out. The entry needs Program Mode closed before its first key, each entry key needs every tracked partition disarmed and nothing changed since the first key, and each key after the entry needs the open state the panel reported for that entry, on the same connection, with nothing changed since. After `*99` the operation waits for the panel to report leaving it: Contact ID 628, or the disarmed normal-mode display once Program Mode was reported open. Every guided operation types on the keypad of partition 1, which every entry tracks: Program Mode governs the whole panel, and the partition being programmed is an answer at the `*56` or `*57` PARTITION prompt, not the keypad the keys go to. That answer is bounded by the panel model, as on the device page: 1 to 3 for zones and function keys, capped by the model's partition count. It holds the keypad from the entry to `*99`, so an arm, disarm, bypass or `send_keystrokes` call waits for it.

### Each answer waits for its prompt

`program_zone` and `set_system_timing` type one prompt's keys at a time. After each, they wait up to 10 seconds for the keypad display of the partition in Program Mode to show the next prompt, and type nothing until it does. Only the prompts whose value the write sets get digits; a summary screen gets a bare `*`. A value prompt gets its digits, then `*` once it shows them; if the panel moves to the next prompt by itself, no `*` follows. Displays of the prompt just answered (a refresh, a blinking cursor, a digit going in) are passed over; any other display, or silence for 10 seconds, stops the write with nothing more typed. Program Mode is then still open, so it goes into doubt with a repair issue, and the error names the prompt expected and what the keypad showed. Finish at the keypad: get back to the `Field?` prompt (in the zone menu, `00` at `Enter Zn Num.` and then `*`), press `*99`, then confirm the repair. The write never tries to recover by typing more keys.

The prompts, from a VISTA-21iP behind an EVL-4 on 2026-12-17 (Lewis's walk at the keypad, and a run that typed each key over the TPI and read the display after it):

| Prompt | Typed there | Next |
|---|---|---|
| `Installer Code` (field 20) | `*` | `Field?` |
| `Field?` | `56` | `Set to Confirm? 0=No,1=Yes` |
| `Set to Confirm?` | `0` alone; a `*` after it would take the zone number the panel fills in | `Enter Zn Num.` |
| `Enter Zn Num.` | the zone, two digits, then `*` | the summary, `Zn ZT P RC HW:RT` over the zone's values; one for any other zone stops the write |
| summary | `*` | `NN Zone Type` |
| `NN Zone Type`, `NN Partition`, `NN Report Code`, `NN Hardwire Type`, `NN Resp Time` | the value, then `*` | the zone's next prompt, then the summary again |
| summary, again | `*` | `Program Alpha?` |
| `Program Alpha?` | `0` alone; `*` after it would open the next zone's summary | `Enter Zn Num.` |
| `Enter Zn Num.` | `00`, which quits at once | `Enter * or #` |
| `Enter * or #` | `*` | `Field?` |
| `Field?` | `34`, `35` or `36` | `Exit Delay 1 2`, `Entry 1 Dly 1 2`, `Entry 2 Dly 1 2` |
| delay prompt | partition 1's two digits, each shown as it goes in (`6` shows `06`), then `*`, which leaves partition 2's entry as it is | `Field?` |
| `Field?` | `84` | `Auto Stay Opt` |
| `Auto Stay Opt` | the value, one digit; the panel shows it and moves on by itself | `Cross Zn Timer` (`*85`) |
| `Cross Zn Timer` | `*` alone, which leaves `*85` as it is | `Field?` |
| `Field?` | `*99` | the disarmed display |

Report code takes `01` with reporting on and `00` with it off. Hardwire type comes only where the model asks it, Partition only on the 21iP and 20P, and an expansion zone answers `NN Input Type` with `2` (aux wired) in place of hardwire type and response time. The 20P, 15P and 10P are taken to show the same prompt texts, with each model's prompt list from its own guide; only the VISTA-21iP has been run. `program_function_key` (`*57`) still types its keys in one go, as it did when it passed on a panel on 2026-12-13.

The integration owns Program Mode state as CLOSED, OPEN or DOUBT, with an operation id, a doubt generation and a durable record of whether 627 was seen. Its state transition table is in [PROGRAM_MODE_STATE.md](../PROGRAM_MODE_STATE.md). Before an operation types its first key, it saves the doubt to its own storage and waits for that save. A repair issue mirrors an ended doubt; it is not the safety store. A repair flow can settle only the generation and revision it was opened for, while no operation holds the keypad; a repair opened for an older state aborts as stale, and one submitted after the doubt ended or while an operation holds the keypad says so. During an operation the System trouble diagnostic shows installers_mode; an ERROR repair appears if it ends unresolved. A 628 settles it; an armed report settles it only if no 627 was seen since the doubt began and the keypad is idle. A disconnect preserves that 627 history and makes every partition arm state unknown until its next fresh report. A partition reads unknown, and is never taken as disarmed or absent, until a keypad report arrives on the current session. A press that needs one asks for it, waits up to 5 seconds, and otherwise refuses with the partition named and says to try again or raise or lower the partition count with Reconfigure. Guided entry refuses unknown or armed partitions. A doubt raised for keys that never went out (the send failed before any write) is dropped when the operation ends.

### Where each keystroke comes from

Pages are in the ADEMCO VISTA-21iP/VISTA-21iPSIA Programming Guide, K14488PRV3 10/12 Rev B. The VISTA-20P, 15P and 10P guides give the same commands; [Panel model support](reference.md#panel-model-support) lists the differences.

| Keystrokes | Field or prompt | Guide |
|---|---|---|
| `<installer code>800` | Open Program Mode | Page 4, "To enter programming mode", method B |
| `*99` | Leave Program Mode, re-enterable by code | Page 4, Programming Mode Commands |
| `*56`, then one entry per prompt: SET TO CONFIRM, ENTER ZN NUM, summary, ZONE TYPE, PARTITION, REPORT CODE, HARDWIRE TYPE, RESPONSE TIME or INPUT TYPE, the summary again, PROGRAM ALPHA, `00` to quit ([each answer waits for its prompt](#each-answer-waits-for-its-prompt)) | Zone programming | Page 11, "*56 Zone Programming Menu Mode" |
| Zone type codes | ZONE TYPE | Page 21, "Zone Type Definitions" |
| `*34`, `*35`, `*36`, partition 1's value and `*` | Exit delay, entry delay 1, entry delay 2, partition 1's entry | Page 5, Data Field Programming Form |
| `*84` and the value, then `*` at `*85` | Auto stay arm | Page 7, Data Field Programming Form |
| `*57` | Function key menu | Page 4 ("Unlabeled keypad keys (known as ABCD keys)") and page 12 |
| `A` to `D`, then `*` | PRESS KEY TO PGM: the function key itself, one of the four keys beside the digit keys | Page 12, "*57 Function Key Programming" |
| `1` to `3`, then `*` | PARTITION | Page 12 |
| `00` to `08`, then `*` | KEY "A" FUNC; `*` returns to the key prompt | Page 12, options 00 to 08 |
| `0`, then `*` | Leave the function key menu for data field mode | Page 12 |

The Envisalink carries each key as one `^03` keypress frame. Over that link a bare `A` to `D` is the key's emergency function, so the keystroke guard passes a letter only directly after `*57` in a sequence that opens Program Mode, and `send_keystrokes` never sends one. The letter goes out only after the panel has reported Program Mode, so a wrong installer code, an armed panel or a `*98` lockout stops the sequence at `800`.

## Safety (read this)

Opening Vista's installer Program Mode gives access to every data field on the panel, including fire-zone and UL-listing-relevant settings, and once inside, most functions (including disarm) are unavailable until you exit. At worst that means a physical power cycle to get out. Two important specifics:

- Program Mode opens via `<installer code>800`, for example `4112800` with the factory-default code. A Vista panel has no `*8` menu; that sequence is the DSC one, and the Envisalink TPI spec's generic installer-mode warning describes it. See `programming.py`'s module docstring.
- The TPI protocol cannot read back the panel's programming. What it does carry is the keypad display, and the zone and timing writes type each answer only after the display shows its prompt and stop at anything else. That checks where in the menu the panel is, not what it stored: a prompt whose value does not change shows the same display before and after its digits. The function key write is still typed in one go. Every guided operation waits for the panel to report opening Program Mode (Contact ID 627 or the entry prompt). Check the result at the keypad.

Given that, this integration:

- Checks raw sequences for the Program Mode trigger before sending, and routes every key from every operation through one per-write gate in the coordinator. The gate checks the session, a fresh partition report, required disarmed state and Program Mode ownership before each key and retry.
- Requires an explicit confirmation for every guided write -- the Confirm programming switch on the device page, or `confirm: true` in the action -- because they always open Program Mode by design, plus an additional life-safety confirmation on a zone whenever the target zone type is fire or CO, because this integration cannot verify what a zone's current type is before overwriting it.
- Types nothing past `<installer code>800` until the panel reports Program Mode Entry (Contact ID 627 or the keypad's entry prompt), and checks every key at its write: each later key goes out only while that report is still the latest on the same connection. Refuses before typing anything, and stops part-way, when any tracked partition is armed or arming or when Program Mode is open or in doubt. Holds the keypad for the whole sequence, so no other keystroke lands inside it. Leaves a repair issue whenever an operation ends without the panel reporting Program Mode closed, and refuses every other keystroke send, unless confirmed as installer work, until that is settled.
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
| Function key | Function key (select) | A, B, C or D. |
| Function key action | Function key action (select) | Arm Away, Show the time, and so on. |
| Function key partition | Function key partition (select) | 1 to 3, as the `*57` menu takes. |

Three buttons submit what the form holds: Program zone, Set system timing, Program function key. Each one runs exactly the operation the action of the same name runs.

The safety model is the Confirm programming switch. It has to be on for any write, and it turns itself off again after every attempt -- whether the panel accepted the sequence, a guard refused it, or the module never answered. One confirmation authorizes one write, so a switch left on cannot arm a later press nobody meant. Two more switches work the same way and are spent by the same press:

- Confirm life-safety zone type, needed to program a zone to a fire or CO type. Nothing can read back what type a zone is now, so this is the only thing standing between a slip and a silenced smoke detector.
- Confirm unverified panel model, shown only for a model whose field numbers are not verified against its own programming guide. Not shown on the models built from their own guide, because there is nothing there to acknowledge, and every model that drives a guided operation is built from its own guide.

Last programming result (diagnostic) reports what became of the last press: `Accepted`, `Refused before sending`, or `Failed while sending`, with the reply that decided it in its `detail` attribute and which operation it was in `action`. Note what "Accepted" means: the Envisalink acknowledged every keystroke, which is as far as this protocol can see. The panel's own opinion of what it stored is still only visible at the keypad.

What the device page offers depends on the panel model: a DSC entry gets none of this (no guided operation is driven for that family), and a commercial VISTA gets none of it either, with arm, disarm and bypass unaffected.

The form is held in memory for as long as the entry is loaded. Reloading the entry or restarting Home Assistant clears it back to unset, which is deliberate: a half-filled programming form should not survive a restart and be submitted later out of context.

## Check on your own panel

These behaviours are built from the TPI protocol reference and the programming guide. Check each on your own panel before relying on it:

| Behaviour | Built from | Check on your panel |
|---|---|---|
| Arm and disarm by keystrokes | User code plus a mode digit, the mechanism a physical keypad uses. | Arming and disarming a live partition end to end. |
| Zone bypass `*1zz#` | Standard Vista/Ademco keypad behaviour. | Bypassing a zone on your panel revision. |
| Zone open/closed from `%FF` | Decode logic matching the reference `pyenvisalink` implementation. | Reading a zone that is genuinely open and one that is closed. |
| Exit-delay detection | A substring check for "You may exit now" or "May Exit Now" against the keypad's free-text display. Fuller alpha-text parsing is not attempted (see `state_machine.py`), so entry-delay state is not represented, as in the reference implementation. | Watching an exit delay run on the panel. |
| The Program Mode reports | The TPI reference's `%03` realtime Contact ID events, 627 Program Mode Entry and 628 Program Mode Exit, and the `%00` keypad display: the `Installer Code` prompt with field `20` and the disarmed display, captured from an EVL-4 and VISTA-21iP on 2026-12-13. | A guided operation that completes. Without an entry report it stops after `800`; without an exit report it reports the exit unconfirmed. |
| The field-programming keystroke sequences | The programming guide's documented prompt flow: `*56` zone prompt order, the `*57` function key prompts, numbered data field entry ([sources](#where-each-keystroke-comes-from)), and the `*56`, `*35` and `*84` prompts a VISTA-21iP showed on 2026-12-17. | Programming a non-critical zone and reading the result at the keypad. On 2026-12-17 the prompt-driven `program_zone` and `set_system_timing` (`*35`, `*84`) ran end to end on an EVL-4 and VISTA-21iP, and `*58`, `#35` and `#84` reviews read the values back ([Runs on a panel](#runs-on-a-panel)); the 20P, 15P and 10P have not been run. |

### Runs on a panel

- 625 automated tests run against a simulated Envisalink that answers each key with the keypad displays captured from a real panel.
- On 2026-12-17 `program_zone` and `set_system_timing` ran on an EVL-4 and a VISTA-21iP, writing the values the panel already held. Zone 2 (entry/exit 1, partition 1, report code 10, zone doubled, response time 1) finished in 16 seconds and `*35` (entry delay 1, 60 seconds) in 8, each ending disarmed and ready. A `*58` and `#35` review at the keypad afterwards showed zone 1, zone 2 and both partitions' entry delays unchanged.
- On 2026-12-17 `*84` (auto-stay arm) was written as 0, the value it held, first key by key over the TPI and then by `set_system_timing` in 10 seconds. The panel moves on to `*85` by itself after the digit, and a `#84` review afterwards read 0.
- The build before typed the `*56` keys in one go. On that panel `Set to Confirm?` moves on at `0`, so its next `*` took zone 01 and every later key answered the prompt before it. That is why each answer now waits for its prompt.
- On 2026-12-13 `program_function_key` ran on the same panel: key A, partition 1, Default emergency (the value the key already held). The panel sent no Contact ID 627 or 628 over the TPI; Program Mode showed only on the keypad display, as `Installer Code 20` on entry and the disarmed display after `*99`. The operation finished in 10 seconds and left the panel disarmed and ready.
- Guided operations on the VISTA-20P, 15P and 10P use prompt lists from their installation guides and have not run on those panels.

Test any field-programming change on a non-critical zone first and verify it at the physical keypad ([PROGRAMMING.md](../PROGRAMMING.md#check-the-result-at-the-keypad)) before trusting it on a fire or security zone.

![The device page's Configuration and Diagnostic sections: the programming form, its three buttons and the result sensor](images/programming.png)

Field programming on the same device page: the form, the Confirm programming switch, the three buttons and the last result.
