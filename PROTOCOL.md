# Elsner WS1000 protocol notes

This file records experimentally verified behavior and manufacturer guidance
for planned extensions. The extension notes identify the checks still needed
before enabling new devices.

## Object ranges

- Physical actuators used by the integration: object IDs `100..107`.
- User-configurable WS1000 groups: protocol object IDs `0..19`.
- Internal security/alarm objects such as IDs `70..76` are not drive groups
  and are not exposed as cover entities.

## Drive commands

The actuator/group command payload uses data type `0x14`.

Confirmed sequences:

- Short up: `U -> u`
- Short down: `D -> d`
- Full up/retract: `U -> P -> p`
- Full down/extend: `D -> N -> n`

For a moving actuator, STOP is performed by a short command in the opposite
direction. For physical actuators the integration determines direction from
actual versus target position. For groups, the integration tracks the last
direction initiated by Home Assistant and uses a fallback sequence when the
direction is unknown.

## Direct actuator positioning

Physical actuators support the direct position command:

`0B <obj_hi> <obj_lo> 06 01 14 42 <position> <tilt> 00 00 63`

`0x42` is ASCII `B`; position and tilt are percentages `0..100`.

This command is intentionally not exposed for WS1000 groups: testing showed
that a group percentage value does not represent a usable aggregate target
position.

## Status mapping

The actuator status structure supplied by Elsner maps:

- byte 81: actual travel position (`SFB_Position_In_Percent`)
- byte 82: actual blind/tilt position (`SFB_Blind_In_Percent`)
- byte 108: target travel position (`SH_Target_Position_Percentage`)
- byte 109: target blind/tilt position (`SH_Target_Blind_Percentage`)

GUI_DF fields use the four states:

- `0` = disabled
- `1` = visible
- `2` = highlighted/active
- `3` = alarm

## Automatic flags

Data type `0x17` (`DT_AUTOMATIC_FLAG_DATA`) contains, in order:

1. automatic flag
2. frost flag
3. motor test flag
4. automatic lock
5. actuator lock
6. HCL on/off
7. fan auto
8. extension byte

Flag actions:

- `0` ignore
- `1` set
- `2` reset
- `3` set all slots
- `4` reset all slots

The current integration exposes the confirmed per-actuator controls required by
Home Assistant and leaves unrelated flags untouched.

## Manufacturer guidance for issues #2 and #3

Sources are the technical replies from Elsner support and development
and the status structure supplied in that correspondence.
The subtype assignments and command semantics below come from Elsner.
The affected device classes still need verification on a configured installation.

### Discovering devices by slot subtype

Both wired and wireless devices are addressed by their slot number. The
IG parameter set identifies the device via `Slot_Sub_Typ`. The current
configuration request already uses message type 4 and data type 1, corresponding
to `MT_PARAM_GET` and `DT_IG_PARAMATER` in the vendor description.

| Purpose | Message type | Data type |
| --- | --- | --- |
| Read IG parameters | `MT_PARAM_GET` (4) | `DT_IG_PARAMATER` (1) |
| Read status | `MT_DATA_GET` (8) | `DT_STATE_DATA` (21 / `0x15`) |
| Operate device | `MT_DATA_PUT` (6) | `DT_MOVEMENT_DATA` (20 / `0x14`), version 1 |
| Change automatic mode or locks | `MT_DATA_PUT` (6) | `DT_AUTOMATIC_FLAG_DATA` (23 / `0x17`) |

The legacy discovery accepts covers in slots `100..107`, uses a four-byte
signature at `frame[98:102]` and defaults to window for unrecognized
signatures. The extension retains this behavior for those slots when the
subtype does not identify a documented device or an explicitly excluded slot
type.

Elsner development supplied the layout of the IG parameter reply in a
follow-up. The offsets below are zero-based and include the two-byte TCP
frame length prefix.

| Bytes in frame | Bytes in IG parameter set | Field |
| --- | --- | --- |
| 19–20 | — | Slot number |
| 21–23 | — | Message type 5 (`MT_PARAM_GET_ACK`), version 2, data type 1 (`DT_IG_PARAMATER`) |
| 24 | 0 | Slot version and start of the IG parameter set |
| 41–44 | 17–20 | `Slot_Super_Typ` |
| 45–48 | 21–24 | `Slot_Sub_Typ`, four bytes, big-endian |

For a complete reply of at least 49 bytes with header
`frame[21:24] == bytes.fromhex("05 02 01")`, decode the subtype with
`int.from_bytes(frame[45:49], "big")`. For example, `00 00 0C 83`
decodes to 3203 (RF-MSG window). The extension uses this field to identify
the supported subtypes and matches replies against the full two-byte slot ID.
Verify the mapping against known wired devices and captures from the affected
setups before release.

### Read-only check on the development controller

A probe run from the Home Assistant Web Terminal received 500 IG parameter
replies. Applying the documented subtype offset produced the same four groups
and seven wired drives as the legacy discovery. The controller returned a
status reply for every drive.

| Slots | Subtype | Device |
| --- | --- | --- |
| 100 | 2010 | Window |
| 101, 105 | 2011 | Awning |
| 102, 103, 106, 107 | 2012 | Blind |
| 126 | 101 | Multifunction input 3 |
| 128 | 901 | P04 weather station |
| 129 | 3301 | WGTH 1 room sensor |

This controller reported no supported heating or cooling outputs and no
RF-MSG drives. Those devices and their controls still require checks on the
affected installations.

### Heating and cooling outputs (issue #2)

| `Slot_Sub_Typ` (decimal) | Device |
| --- | --- |
| 1011 | Wired multifunction heating output |
| 1014 | Wired multifunction cooling output |
| 3110 | Wireless heating relay |
| 3111 | Wireless cooling relay |
| 3270, 3271 | Wireless staged heating |

- For binary outputs, `SFB_Position_In_Percent` is `0` for off, `0xFF`
  for unknown and other values for on. For staged heating it represents the
  stage in percent. Decode binary state from the raw field because the existing
  drive parser applies movement and position semantics to it.
- Elsner specifies `U` then `u` for on or a higher stage and `D` then
  `d` for off or a lower stage. These are the existing short-command
  sequences. Automatic mode and locks use the shared automatic and GUI flags.
- The associated room-sensor slot reports the measured temperature through
  `GUI_Temp_In_Dezi_Degreee_With_Offset` in tenths of a degree Celsius.
  `0x7FFF` means unknown. The supplied status structure places this field
  at zero-based offsets 93–94 given the known position offset of 81. This
  matches the earlier WGTH measurement on the development controller.
  The output itself has no temperature or HVAC mode.
  Heating and cooling thresholds for day and night belong to the controller's
  automatic configuration. Elsner advises against changing them externally.
  Subtype 4400 refers to a KNX temperature extension outside this WS1000 scope.
- The extension represents the listed binary outputs as Home Assistant
  switches and reads switch state from the controller after a command.
  Independent temperature exposure depends on decoding the sensor assignment.
  Staged heating requires a separate entity and control decision.

### RF-MSG drives (issue #3)

| Device | Wired subtype | RF-MSG subtype |
| --- | --- | --- |
| Window | 2010 | 3203 |
| Awning | 2011 | 3202 |
| Blind | 2012 | 3207 |
| Roller shutter | 2013 | 3206 |

Subtype 3201 or 3221 denotes an RF-MSG or N-MSG without a configured drive.
Elsner specifies the same status and control for the listed wired and wireless
drives, including position, tilt where applicable, the `B` position command,
up/down, stop, automatic mode, locks and weather alarms. The existing cover
implementation can be evaluated against the RF-MSG device using these mappings.
Only the explicitly mapped subtype pairs above have a confirmed meaning here.

Elsner identifies `RX_Timeout_Connection_Status` as a signed byte.
`0` means no status yet, `1` means connected and `-1` (`0xFF`) means
reception timed out. The supplied status structure places it immediately before
`SFB_Position_In_Percent`. With the integration's confirmed position at
zero-based offset 81, this gives offset 80 in the current framed reply.
The integration treats the explicit timeout value as a failed read for RF
devices only. The value `0` alone does not establish a timeout. Verification
on connected and unreachable RF hardware is still pending. The integration exposes
`GUI_DF_Sensor_Error` at offset 50 as a per-drive status. Its values are
`0` hidden, `1` visible/inactive, `2` active and `3` alarm.

### Availability during polling

- On the first refresh and subsequent polls, a connection error, missing
  matching status reply or explicit radio timeout for an RF-MSG drive or
  binary heating/cooling output affects only that device. Polling continues
  with the next slot. Weather and wired drive read failures still fail the
  entire refresh.
- All entities of the affected device become unavailable together. The
  current snapshot omits the missing slot, so the building automatic mode
  button skips it. A valid reply with `0xFF` at offset 81 instead leaves a
  binary output available with unknown state.
- The next valid poll restores the same entities. There is no extra retry.
  Reads are sequential, so an unresponsive device can still delay the update
  until the existing socket timeout expires.

### Hardware verification before enabling support

- Verify the documented subtype offset using the IG parameter replies from
  known devices. The current diagnostic report records the slot IDs, the
  legacy signature at offset 98 and raw status replies. A new diagnostic run
  must read and record the subtype at offset 45 to verify it on the affected
  installations.
- For Thomas, identify the heating and cooling slot subtypes. Compare the raw
  state with the controller in off and on for each output, including a change
  initiated in the Elsner app. Verify command and state feedback separately.
- For Markus, identify the RF-MSG window subtype and compare status with the
  controller while closed, open and partly open. Verify movement, stop and
  the RF availability states separately.
- With one device unreachable, check that unrelated devices keep updating.
  After reception returns, verify that the same entities recover without
  reloading the integration. Compare offsets 80 and 81 against the controller.
- Compare discovery against existing wired drives and groups on the same
  configurations. Check that unconfigured slots and internal alarm objects
  do not become controllable entities.
