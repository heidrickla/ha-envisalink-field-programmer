# How it works

Envisalink Field Programmer talks the Envisalink TPI (Third Party Interface) protocol directly over TCP (port 4025) with its own asyncio client. It does not depend on `pyenvisalink` or any other integration.


## How it updates

The connection is push-driven (`local_push`): the integration keeps one TCP session open to the Envisalink and updates entities the moment the panel reports a change (keypad updates, partition state, CID events). Two things run on a timer because the protocol offers nothing better:

- A keepalive poll every 30 seconds (adjustable in the options), purely to notice a silently dead connection.
- A zone timer dump request every 30 seconds, the only source of zone open/closed state a Honeywell panel gives over TPI. Zone sensors are therefore up to 30 seconds behind a door; partition state is immediate.

When the session drops, every entity becomes unavailable, one line is logged at info level, and the integration reconnects with a backoff that starts at 5 seconds and caps at 5 minutes. When it is back, one more line is logged, zone state is refreshed, and each tracked partition's keypad report is requested (the module's default partition is changed to each in turn and returned to partition 1). If the Envisalink rejects the stored password, the entry asks you to re-authenticate instead of retrying.

After five failed reconnects, about two and a half minutes, a repair issue appears under Settings, System, Repairs. It names the address and the usual cause, which is another client holding the Envisalink's single TPI session, and it clears itself as soon as the connection comes back.

## Protocol behaviour

| Behaviour | Detail |
|---|---|
| One TPI client | The Envisalink serves one client at a time. See [above](configuration.md#the-envisalink-only-accepts-one-tpi-client-at-a-time). |
| No read-back | Nothing about the panel's programming can be read over TPI. The zone and timing writes type each answer only after the keypad display shows its prompt, which shows where in the menu the panel is but not what it stored; the function key write is typed in one go. Check the result at the keypad. |
| No entry-delay state | Exit delay is detected from the keypad's display text. Entry delay, "pending", is not represented, matching the reference `pyenvisalink` implementation. |
| Zone state lags up to 30 seconds | That is the zone timer dump cadence. Partition state is immediate. |
| Bypass state is optimistic | The panel does not say which zone was bypassed, so the switch assumes success and clears with the partition's bypass flag. |
| Commercial VISTA: arm, disarm and bypass only | No guided operation is driven, so the device page has no programming form. |
| DSC PowerSeries: reference | `client.py` speaks Honeywell TPI framing. The DSC dialect supplies the section grammar and the zone-type table and sends nothing. |
| The programming form is not remembered | It lives in memory while the entry is loaded and clears on a reload or restart. |
| The panel has no identity over TPI | No serial and no MAC, so an entry is identified by its address. A module's MAC is known only if a DHCP discovery supplied it, and that is what lets a move be followed. |
