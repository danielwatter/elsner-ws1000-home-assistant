# WS1000 Connect · Hardware test 01

**Quick test:** Back up Home Assistant, install the folder from the ZIP,
restart and compare your devices with the Elsner app. A short reply in
your issue saying what worked or what was missing is enough. No Python
script, traffic capture or log upload is required. The detailed checks
and report template below are optional.

This is an experimental build for [heating and cooling outputs](https://github.com/danielwatter/elsner-ws1000-home-assistant/issues/2) and the [RF-MSG window](https://github.com/danielwatter/elsner-ws1000-home-assistant/issues/3). Elsner supplied the device mapping. We verified discovery on a controller with wired drives and simulated missing devices in Home Assistant. The new hardware still needs testing. No traffic capture is needed to start.

**This build can operate real devices.** Start by comparing readings. Only try controls after confirming the mapping, when you can observe the equipment and safely use its regular controls. If anything is unexpected, stop the test and use the rollback steps below. Leave safety features enabled.

## Before you start

- Allow about 10–15 minutes for installation if you already have file access, plus time for backup, restart and testing. Pick a time when Home Assistant can be offline for a restart.
- Record your Home Assistant Core version, the installed integration version, the existing device count and the current equipment settings. Create a Home Assistant backup and make sure you can restore it. Keep a separate copy of the original integration folder outside `custom_components`, preferably on your computer.
- Check for automations that control all covers or switches, groups, or the building automatic mode button. Pause any that might operate test devices unexpectedly. Note which ones you paused. Avoid integration updates during the test.
- Use the **fixed ZIP in your issue**. Keep the archive name for your report. The integration manifest still shows the base version `1.4.2`. The ZIP name identifies the exact test build.

## Install on your existing Home Assistant system

1. Download the ZIP on your computer and extract it. Open the outer repository folder, then `custom_components`. The folder you need is `elsner_ws1000`. It contains `manifest.json`, Python files, `brand` and `translations`.
2. Open the Home Assistant configuration directory with your usual file manager or network share. Look for the directory containing `configuration.yaml`, normally `/config`. In a VM, use the Home Assistant configuration **inside the VM**.
3. Check that `custom_components/elsner_ws1000` is present and backed up. If it is missing, stop and describe your installation in the issue. Move the original folder out of `custom_components` and copy in the extracted `elsner_ws1000` folder. Replace the whole folder to avoid mixing versions.
4. Check the final path is `/config/custom_components/elsner_ws1000/manifest.json` with only one `elsner_ws1000` directory. Leave the existing integration entry and its settings in place.
5. Restart Home Assistant. Under **Settings → Devices & services → Elsner WS1000**, check the device list. If the integration fails to load, save a short redacted error message and roll back.

## Checks for everyone

- Compare existing devices, groups and weather readings with the previous installation. Check that familiar entities still work in your dashboards and that no duplicates appeared.
- Check names and readings against the Elsner app or controller. If an entity is missing or the mapping looks wrong, report that first and skip controls.
- If a new device happens to go offline, observe whether the others keep updating and whether it returns after reconnection. There is no need to create an outage. A timeout can delay a refresh.
- After testing, restore the original positions, output states and operating modes using the regular controls. Re-enable paused automations once their targets are correct.

## Thomas · Heating and air conditioning

Expect **two separate on/off switches** if both outputs have supported subtypes. This test covers binary output state and control only. Temperature, setpoints, automatic mode, staged heating and a climate entity are outside its scope.

1. For each output separately, compare Home Assistant with the Elsner app in both normal off and on states. Use normal operating cycles if possible. Check that the other switch does not change unexpectedly. Record any unknown or unavailable reading.
2. Only if appropriate for the connected equipment, try each switch separately from Home Assistant. Respect normal equipment operating intervals. Confirm the correct output at the controller and check the reported state again. Mark any skipped operation as untested.

## Markus · RF-MSG window

1. Check that the eight wired drives are still present once each, plus one new window. Compare names and the state of a known wired drive.
2. Use the Elsner app to operate the window under supervision. After it stops, compare closed, partly open and fully open readings. Record the percentages shown by both systems. Home Assistant should report 0% closed and 100% fully open.
3. Only if the mapping is correct and the path is clear, try open, stop and close from Home Assistant while observing the window. Keep the normal local control available. Record direction and final position separately.

## Roll back

1. Keep relevant automations paused. Move the test folder out of `custom_components`. Copy the saved original folder back to `/config/custom_components/elsner_ws1000` and restart Home Assistant.
2. Check the existing devices, dashboards and automation targets. Restore normal equipment settings and resume the automations you paused. The file rollback does not undo physical actions or remove every new registry entry. Test entities may remain unavailable.
3. If the original setup does not recover, use the backup you made before the test. Restoring a backup can undo unrelated changes made since then.

## Optional details for your GitHub reply

A partial result is welcome. Please say which operations you skipped. The issue is public. Omit IP addresses, names of rooms, credentials, full logs, backups and raw captures.

```text
Hardware test 01 / ZIP name:
Home Assistant Core / previous integration version:
WS1000 software / interface version (if changed):
Existing devices, groups and dashboard:
New devices found / missing / duplicated:
Elsner state → Home Assistant reading for each device:
Home Assistant command → observed result, or skipped:
Unexpected behaviour / short redacted error:
Recovery or rollback, if tested:
```
