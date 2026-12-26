# Elsner WS1000 protocol notes

This project reference summarizes technical information supplied by Elsner
Elektronik support and development, including the IG parameter reply layout,
device subtypes and status fields. The implementation and verification notes
identify decisions made in this integration and tests still pending.

## Object ranges

- Physical drives and binary outputs are identified by their IG slot subtype.
  Their two-byte slot numbers identify the devices in Home Assistant.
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

STOP sends one short command in the opposite direction. Individual drives
keep the 50 ms pulse and groups keep the 200 ms pulse. The following
decisions describe the integration's behavior.

- A fresh drive status takes precedence. Equal actual and target positions
  cause no pulse. When either value is unknown in a valid reply, use the
  last successfully sent movement direction for that slot.
- Groups have no aggregate position. They use the last group movement sent
  successfully by this integration. A failed send never records a new
  direction. The controller does not confirm physical execution and movement
  from other controls can invalidate this information.
- A successful stop clears the remembered direction. It is also lost on
  reload. Without a usable direction, report an error and send no pulse.
- A socket failure or reported radio timeout aborts the command. No second
  sequence is sent and no command is queued for reconnection. A failed stop
  does not guarantee that the actuator has stopped.

## Direct actuator positioning

Physical drives support the direct position command:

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
Home Assistant and leaves unrelated flags untouched. Elsner also identifies
data type 24 (`DT_AUTOMATIC_FLAG_OF_ALL_SLOTS`). The building automatic mode
button uses individual commands for reachable manual drives. It does not
send an all-slot command.

## Manufacturer guidance for heating, cooling and RF-MSG

Sources are the technical replies from Elsner support and development
and the status structure supplied in that correspondence.
The subtype assignments and command semantics below come from Elsner.
The verification notes below distinguish controller measurements, local tests
and feedback from the hardware test build.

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

The integration creates actuators only for named slots with a supported
subtype in a version 2 IG parameter reply. It no longer guesses the device
class from a slot range or a signature. A different reply format or unknown
subtype can therefore leave a previously inferred device unavailable.
Group discovery requires the same IG header and uses the dedicated user
group range. A group can be loaded even when no drives have been discovered.

The client reads up to 500 frames per discovery request. This is a local
limit, not a required number of replies for every firmware version. On a
timeout or disconnect after some replies, the client logs a warning and
processes complete replies already received. With no replies the original
connection error is raised. A result without supported actuators or groups
cannot complete setup.

Home Assistant retains registered entities for missing slots as unavailable.
Discovery runs again on reload. Registry cleanup runs only after discovery
and the first successful refresh. It selects records for this config entry
and retains conversion of older identifier formats.

### IG parameter reply layout

Elsner development provided the following field layout through the end of
the slot subtype. Both offset columns are zero-based and ranges are inclusive.
Frame offsets include the two-byte length prefix. The IG parameter set
starts at frame offset 24. A dash denotes a field outside the IG set.

| Frame bytes | IG bytes | Length in bytes | Field |
| --- | --- | ---: | --- |
| 0–1 | — | 2 | Packet length |
| 2 | — | 1 | Protocol |
| 3 | — | 1 | Source module ID |
| 4–9 | — | 6 | Source MAC address |
| 10 | — | 1 | Destination module ID |
| 11–16 | — | 6 | Destination MAC address |
| 17–18 | — | 2 | Inner length |
| 19–20 | — | 2 | Slot number |
| 21 | — | 1 | Message type 5 (`MT_PARAM_GET_ACK`) |
| 22 | — | 1 | Version 2 |
| 23 | — | 1 | Data type 1 (`DT_IG_PARAMATER`) |
| 24 | 0 | 1 | `slot_version`, start of the IG parameter set |
| 25–27 | 1–3 | 3 | `productversion` |
| 28–31 | 4–7 | 4 | `Node_Adress_original` |
| 32–35 | 8–11 | 4 | `Node_Adress_modified` |
| 36 | 12 | 1 | `sub_channel_index` |
| 37–40 | 13–16 | 4 | `Produkt_typ` |
| 41–44 | 17–20 | 4 | `Slot_Super_Typ` |
| **45–48** | **21–24** | **4** | **`Slot_Sub_Typ` (big-endian)** |

The first 49 bytes suffice to read the subtype. For a reply with header
`frame[21:24] == bytes.fromhex("05 02 01")`, decode the subtype with
`int.from_bytes(frame[45:49], "big")`. For example, `00 00 0C 83`
decodes to 3203 (RF-MSG window). The controller also sends fields beyond
this table. For discovery, the integration reads a null-terminated UTF-8
name starting at frame offset 569 and skips empty names. This name offset
comes from the existing implementation. The integration uses the subtype to identify
the supported subtypes and matches replies against the full two-byte slot ID.
The slot mapping sets the drive kind and radio flag once. Home Assistant
uses the corresponding cover class directly. A single polling loop reads
drives and binary outputs, each with its own interpretation of byte 81.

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

A second read-only probe compared subtype-only discovery against the installed
integration using the same 500 replies. Slot numbers, names and drive classes
matched, as did all four groups. All seven drives returned status and the
weather query returned eight fields. The probe sent no control commands.
This controller has no supported heating or cooling outputs or RF-MSG drives.

The [optimized test build](https://github.com/danielwatter/elsner-ws1000-home-assistant/commit/49629a9ec2d87e9327a906a5615e6ec59cc41ed2)
was also checked directly against this controller. Its protocol code was
loaded in memory from the verified ZIP. Discovery matched the installed
integration for all seven drives and four groups. Two read cycles each
returned seven drive states and seven weather fields. The optimized reader
omits the unused raw weather flags from its result. No hardware commands
were issued during these checks.

An isolated Home Assistant Core test recreated this layout with synthetic
replies. For version 1.4.2, the first test build and subtype-only
discovery, all 320 entity unique IDs, entity IDs, device associations and
simulated states matched. A second synthetic layout covering all supported
subtypes matched the first test build across 541 entities.

In a simulated partial reload, one blind and one group were omitted.
Home Assistant marked all 46 associated entities unavailable. Service calls
for those covers did not reach the client, while a known window still
accepted a command. Reloading the complete layout restored all 320 entity
and device associations. Commands in these tests were mocked.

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
- Elsner specifies `U` (`0x55`) then release `u` (`0x75`) for on or a
  higher stage and `D` (`0x44`) then release `d` (`0x64`) for off or a
  lower stage. These are the existing short-command
  sequences. Automatic mode and locks use the shared automatic and GUI flags.
- The associated room-sensor slot reports the measured temperature through
  `GUI_Temp_In_Dezi_Degreee_With_Offset` in tenths of a degree Celsius.
  `0x7FFF` means unknown. The supplied status structure places this field
  at zero-based offsets 93–94 given the known position offset of 81. This
  matches the earlier WGTH measurement on the development controller.
  In automatic mode the controller switches the output based on the
  assigned indoor temperature sensor. The output itself has no measured
  temperature, setpoint or HVAC mode.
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

Subtype 3201 denotes an unconfigured RF-MSG and 3221 an unconfigured N-MSG.
Wireless actuators have no dedicated slot number range.
Elsner specifies the same status and control for the listed wired and wireless
drives, including position, tilt where applicable, the `B` position command,
up/down, stop, automatic mode, locks and weather alarms. The integration
uses the same cover implementation for wired and RF-MSG drives.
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
`0` hidden, `1` visible/inactive, `2` active and `3` alarm. Elsner suggests
this flag as a possible problem sensor. The current entity preserves the
four states independently of the radio connection status.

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

### Hardware verification status for 1.5.0

The integration code in 1.5.0 matches the optimized test build. The release
updates the manifest version and documentation. The checks below remain open
on installations with the corresponding devices. See the [hardware guide](HARDWARE_TEST.md)
for steps to verify the mapping and report problems.

- [The RF-MSG window was reported working in the first test build](https://github.com/danielwatter/elsner-ws1000-home-assistant/issues/3#issuecomment-7924228616).
  That report predates removal of the legacy discovery path.
- [Heating and cooling](https://github.com/danielwatter/elsner-ws1000-home-assistant/issues/2)
  have only been tested with simulated replies. Identify the slot subtypes and compare the raw
  state with the controller in off and on for each output, including a change
  initiated in the Elsner app. Verify command and state feedback separately.
- For [RF-MSG](https://github.com/danielwatter/elsner-ws1000-home-assistant/issues/3),
  identify the window subtype and compare status with the
  controller while closed, open and partly open. Verify movement, stop and
  the RF availability states separately.
- With one device unreachable, check that unrelated devices keep updating.
  After reception returns, verify that the same entities recover without
  reloading the integration. Compare offsets 80 and 81 against the controller.
- Compare discovery against existing wired drives and groups on the same
  configurations. Check that unconfigured slots and internal alarm objects
  do not become controllable entities.
