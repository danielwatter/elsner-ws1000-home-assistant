# WS1000 Connect diagnostic capture

[Deutsche Anleitung](README.de.md)

This tool collects configuration and status replies directly from your WS1000 Connect. It makes read-only requests. Operate the heating, AC or window yourself through the Elsner app or the controller display. Home Assistant can keep running during the capture.

## Set up the tool

1. [Download the script](ws1000_mitschnitt.py) using GitHub’s **Download raw file** button and save it in a writable folder.
2. Connect your Mac or Windows PC to a network that can reach the WS1000 Connect. Have the controller’s local IP address ready.
3. Use [Python 3](https://www.python.org/downloads/). The script uses the Python standard library and needs no additional packages.
4. Open Terminal on macOS or PowerShell on Windows. Use `cd` to change to the folder where you saved the script. You can type `cd ` with a trailing space and drag the folder into the terminal to insert its path.

## Thomas – heating and air conditioning

On macOS:

```sh
python3 ws1000_mitschnitt.py --profil heizung-klima
```

In Windows PowerShell:

```powershell
py -3 ws1000_mitschnitt.py --profil heizung-klima
```

1. Enter the controller’s local IP address. The script lists discovered object IDs and names. Enter the ID for **Heizung** (heating) and **Klima** (AC). If you cannot match one of them to an ID, leave that answer blank and press Enter.
2. For each output, the script prompts for **aus** (off) and **ein** (on). Set the output in the Elsner app or on the display. Once it shows the requested state, press Enter to record it. If a state is unavailable, type `s` and press Enter to skip it.
3. Restore your previous settings when you finish.

## Markus – RF-MSG window

On macOS:

```sh
python3 ws1000_mitschnitt.py --profil rf-msg
```

In Windows PowerShell:

```powershell
py -3 ws1000_mitschnitt.py --profil rf-msg
```

1. Enter the controller’s local IP address. Find the RF-MSG window by name and enter its object ID. If you cannot identify it, leave the ID blank and press Enter. The script will still save the discovery summary.
2. The prompts are **geschlossen** (closed), **geöffnet** (open), and **Zwischenposition** (partly open). Move the window in the Elsner app or on the display. Wait for it to stop, then press Enter. Type `s` and press Enter to skip an unavailable state.
3. Restore the previous setting when you finish.

## Send the results

The script prints the full path of a `ws1000-…json` file. Send that file to Daniel even if a device is missing or a read times out. If a device was missing from discovery, include its label as shown in the Elsner app. If available, include your WS1000 software version.

The file includes object IDs, discovery metadata, raw status replies for selected objects and byte differences between recorded states. It omits the IP address you enter and the displayed list of device names. Share the file directly with Daniel.

If PowerShell cannot find `py`, try `python` in place of `py -3`. If the connection fails, check the controller’s IP address and that your computer can reach it from the local network.
