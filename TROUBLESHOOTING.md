# Troubleshooting

Issues hit setting this integration up, in the order they usually arrive: connecting, then field programming. If none of these match, read [Settings, System, Logs](https://my.home-assistant.io/redirect/logs/), or `ha core logs` over SSH, for the traceback and open an issue with it. Attach a diagnostics download for a full state snapshot; see [Backups](docs/field-programming.md#backups-what-this-can-and-cant-capture).

## Setup / config flow

### "Could not connect to the Envisalink at that host/port"

Two causes produce this same message. Check both before assuming the host, port or password is wrong:

1. Wrong host, address or port. The TPI port is 4025 by default. Confirm the Envisalink's address has not changed; check your router's DHCP leases if it is not reserved.
2. Another client already holds the Envisalink's one TPI session, covered in the next section. That is the more common cause once the host and port are confirmed.

### The Envisalink accepts one TPI client at a time

Port 4025 accepts exactly one client connection. It does not queue a second connection and does not share the feed. When the module answers with its login prompt and then hangs up, setup shows The Envisalink is busy and checks again on Submit; when it refuses the connection outright, setup shows "Could not connect to the Envisalink at that host/port", indistinguishable from a wrong host or port. This is a limit of the module's firmware; see [Installation](docs/configuration.md#the-envisalink-only-accepts-one-tpi-client-at-a-time).

- While `envisalink_new`, this integration, the Envisalink's own mobile app, Total Connect or anything else holds a TPI session to the module, nothing else can connect until that one disconnects.
- This integration and `envisalink_new` cannot both be connected to the same Envisalink. Pick the one you want active day to day, for example `envisalink_new` for arm, disarm and status and this one for field programming, and disable the other.
- Disabling one to enable the other is a manual toggle. Nothing re-enables the one you disabled.

To check: Settings, Devices & services, find any other Envisalink integration on this Home Assistant instance, and see whether it is enabled. If it is, that is the likely cause of a "cannot connect" error here.

### "The Envisalink rejected that password"

This is the plain-text password from the Envisalink's own local web page login, Settings tab. It is not your Vista user code or installer code; those are separate, optional fields on the setup's Your alarm panel screen. If it looks right, check whether it was changed from the device's local web page (`http://<envisalink-address>`), and check for leading or trailing whitespace if you pasted it.

Finding the password: it is whatever logs in to the Envisalink's own local web page. If it has never been changed from the factory default, the sticker on the device and the manual carry it. EyezOn's default is commonly `user`; check rather than assume, since a previous owner or installer may have changed it.

Reading what Home Assistant has saved for another integration, to compare against a working `envisalink_new` setup: it is in `/config/.storage/core.config_entries`, under that integration's entry, `data.password`. Treat that file as a secrets file: it holds the credentials of every integration configured on this Home Assistant instance. Read the one field you need and paste its contents nowhere, including into a chat with an AI assistant.

A password read byte-for-byte out of that file can still fail to connect. Check the single-TPI-session cause above before re-checking the password, and if that is not it, take the traceback from the log rather than trusting the generic "rejected" or "cannot connect" message.

### The entry asks you to re-authenticate

The Envisalink rejected the stored password at setup, so the entry stops retrying and opens a repair-style prompt asking for the current password. Enter the password from the Envisalink's local web page (Settings tab); the flow tests it before storing it and reloads the entry on success. If the old password still works from the web page, check that nothing else changed it, and read the single-TPI-session section above, because a busy port is reported separately as "Could not connect" and never as a rejected password.

### A repair issue says the Envisalink is not answering

Settings, System, Repairs shows "Envisalink at &lt;address&gt; is not answering" once five reconnects in a row have failed, about two and a half minutes. It is not a separate fault. It names the likeliest cause of a silence the integration cannot see past, which is another client holding the single TPI session, above. Disconnect that client, or power-cycle the Envisalink, and the issue clears itself when the session comes back. Deleting the entry removes it too.

If nothing else is connected, the module has probably lost power or its network link, or its address has changed. If the address changed and Home Assistant has seen a DHCP lease from the module, the entry follows on its own; otherwise reconfigure the entry (three-dot menu on the entry, Reconfigure) and type the new address. The entry keeps its entities and their history either way.

### An action is refused with "is not loaded" or "No Envisalink Field Programmer entry has the id"

The actions are registered as soon as the integration loads, whether or not an entry is connected, so a call while the entry is failing to set up, is disabled, or is mid-reload is refused with a message naming the entry rather than sent nowhere. Fix the entry first (Settings, Devices & services). The id message means the `entry_id` in the call matches no entry of this integration; use the config entry picker in the UI, or read the `config_entry_id` attribute off any of the integration's entities.

### Integration shows "Failed to set up" after installing or after a Home Assistant update

Check the log for an `ImportError` or `AttributeError` naming something from `homeassistant.const` or `homeassistant.components.*`. Home Assistant renames or removes constants and enums between releases. `STATE_ALARM_ARMING` and its siblings were removed from `homeassistant.const` in favour of an `AlarmControlPanelState` enum, for example. That means a Home Assistant update broke compatibility with the version of this integration you have installed. Check for a newer release, or [open an issue](https://github.com/heidrickla/ha-envisalink-field-programmer/issues) with the exact traceback and your Home Assistant version.

## The device page

### Where the programming fields are

Settings, Devices & services, Envisalink Field Programmer, then the device. The fields are in the Configuration section and Last programming result is under Diagnostic. There is no card to add and no dashboard resource to register.

### The card from 0.3.x is gone

0.4.0 removed the bundled `envisalink-field-programmer-card` and everything that served it. A card you placed on a dashboard shows as a missing custom element until you delete it. Delete it and use the device page instead. Nothing else is left behind: the resource was registered at runtime and never written into your dashboard resources.

### I don't see any programming fields at all

The device page only offers the operations the selected panel model's dialect drives. A DSC entry gets none of them, and a commercial VISTA (128BP/250BP) gets the timing form only, rather than buttons that always refuse. Arm, disarm and bypass work on every VISTA model. On DSC they wait on a DSC transport, the same one guided programming waits on. See [Panel model support](docs/reference.md#panel-model-support).

### A button says it needs the Confirm programming switch on

That is the safety gate. Turn on Confirm programming, then press the button. It turns itself off again after every attempt, so two presses need it turned on twice. One confirmation authorizes one write.

### A button says to set a field first

The operation needs a value that is unset, and the message names which one. Set it and press again. Nothing was sent to the panel.

### Last programming result says "Refused before sending"

A guard said no and the panel heard nothing. The `detail` attribute of the sensor carries the exact reason. The usual ones: no installer code set, a life-safety zone type without Confirm life-safety zone type, an unverified panel model without Confirm unverified panel model, or a timing value the chosen field cannot take.

Program zone has more, each because the panel would ask a question the keystrokes do not answer:

| Refusal | What to do |
|---|---|
| Zones 9 to 16 need Zone doubling stated | Set Zone doubling in the options (Configure) to On or Off. The keypad check of zones 2 to 8 shows each one's hardwire type under HW; zone doubling is type 3, ZD. |
| The zone does not exist while zone doubling is on | Zone 9 with zone doubling On. If doubling is off on the panel, correct the option. |
| State how the zone is connected | Set Zone connection to Wired, on a zone expander, for an expansion zone. It clears after every press. |
| The zone is wireless, or a button zone | Program it at the keypad with `*56`: its transmitter's serial is enrolled there. |
| The zone does not exist on this panel model | The message lists the model's zone numbers. Check the panel model chosen at setup. |
| Zone doubling wiring needs Zone doubling on | Set Zone doubling to On in the options first, because doubling a board zone changes what zones 9 to 16 are. |
| The hardwire type is not available on this model | The 15P and 10P offer end-of-line, normally closed and normally open only. |

### Last programming result says "Failed while sending"

When the detail says the panel did not report Program Mode within 10 seconds, only the installer code and `800` went out: the integration waits for the panel's Program Mode Entry report (Contact ID 627, or the keypad's `Installer Code` prompt) before typing the rest. The usual causes are a wrong installer code in the options, an armed partition, and a code locked out by leaving programming with `*98`. [PROGRAMMING.md](PROGRAMMING.md#getting-out-of-trouble) has the power-up method that opens Program Mode without the code.

### An action is refused because the entry does not track that partition

Arm, disarm, bypass and `send_keystrokes` name a partition, and one above the entry's partition count is refused before any key, since nothing reports its arm state here. If the panel has that partition, raise the count with Reconfigure on the entry. After a disconnect or reload, each partition is unknown until its own fresh keypad report. The integration asks the panel for each report when it reconnects, and a press that needs one asks again and waits up to 5 seconds. If the report does not come, the press is refused with the partition named; try again, and if it persists check the partition count under Reconfigure. A partition armed during the outage is refused once it reports.

### A repair says "Program Mode may still be open"

Program Mode may be open when the panel reports 627 or installer keys may have reached it without a later 628. The integration saves this doubt before its first key and keeps its generation and 627 history across reloads and restarts. During an operation, the System trouble diagnostic shows installers_mode; if the operation ends without a 628, an ERROR repair appears. Ordinary keys and new guided operations are paused. At the keypad, leave any field number with `*99` (never `*98`), then submit the current repair. A repair opened for an older state (a newer 627, a reload or an operation since) aborts as stale, one submitted while an operation holds the keypad says an operation is in progress, and one submitted after the doubt already ended says it is settled; each leaves the doubt as it is. A send that failed before any key went out does not leave a doubt. A tracked partition reporting armed settles an idle doubt only if no 627 was seen since it began. The integration also clears a doubt on a later 628. See [the transition table](PROGRAM_MODE_STATE.md).

The sequence was sent and the module rejected it, or the session dropped part-way, so what reached the panel is unknown. Check the log and the `detail` attribute, then verify at the keypad before pressing anything again.

## Field programming

### I programmed something and nothing seems to have changed

This protocol has no read-back, so the integration cannot confirm what the panel did. Before assuming it failed:

- Confirm an installer code is set, at setup or in this integration's options, Configure, Installer code. Without it, field programming is disabled.
- Check Last programming result on the device. `Accepted` means the Envisalink acknowledged every keystroke; anything else names the reason in its `detail` attribute. If you used the action rather than the buttons, the refusal is in the response to the call and in the log.
- Verify at the physical keypad. Inside Program Mode, `*58` then the zone number shows the zone's current programming on one line, and `#` backs out without saving; `#` plus a field number, such as `#34`, shows a timing field without changing it. [PROGRAMMING.md](PROGRAMMING.md#check-the-result-at-the-keypad) has the keys step by step. That is the only way to confirm a field-programming change took.

See [Safety](docs/field-programming.md#safety-read-this) for why the confirmation gates are where they are.

## Repairs and debug logging

Check Settings, System, Repairs too: a session that has been down for a few minutes puts the reason there rather than leaving it in the log.

### Turning on debug logging

Nothing here needs a restart or a change to `configuration.yaml`. In Developer tools, Actions, run `logger.set_level` with:

```yaml
action: logger.set_level
data:
  custom_components.envisalink_field_programmer: debug
```

Set it back to `info` the same way when you are done. What you get is the login handshake in full: the prompt the module sent, the length of the password being sent, whether it is plain ASCII and whether it has whitespace around it, and the module's answer. The password itself is never written to the log. This is what tells a password the module rejected (`answered 'FAILED'`) apart from a password that never arrived intact (`answered None`, meaning the module closed the connection without replying, which usually means it has not yet noticed the previous client leave). Reconnect attempts, refused commands and the zone timer dumps log at the same level.
