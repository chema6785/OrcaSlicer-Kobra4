# OrcaSlicer for the Anycubic Kobra 4 and ACE 2 Pro

> [!NOTE]
> This is an unofficial fork of [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer). It is not affiliated with, or endorsed by, OrcaSlicer or Anycubic. For OrcaSlicer itself, its documentation and how to contribute to it, see the [official repository](https://github.com/OrcaSlicer/OrcaSlicer).

This fork lets OrcaSlicer slice for the **Anycubic Kobra 4** with the **ACE 2 Pro** multi-color unit and send prints to it through the **Anycubic Cloud**, the same way Anycubic Slicer Next does, without switching the printer to LAN mode.

## What it adds

- **Kobra 4 profiles** for the 0.25, 0.4, 0.6 and 0.8 mm nozzles, with their process and filament presets.
- **The ACE header** that the Kobra 4 firmware reads from the G-code, so it knows which ACE slot feeds each filament.
- **Cloud printing**: the print dialog uploads the G-code to your Anycubic account and starts it on the printer, with the filament-to-ACE-slot mapping you choose, an optional timelapse and optional bed leveling before printing.
- **Device page**: the printer's state, job progress, layers, remaining time and temperatures; the filament loaded in each ACE slot, which you can change (material, colour and preset) and sync to the Prepare page; and the printer's camera.
- **Printer control**: bed and nozzle temperature, fan speed, the light, axis moves and homing at any time; pause, resume and stop while a job runs.
- **ACE 2 Pro dryer**: humidity is shown for each unit and drying can be started or stopped from the device page.
- **Printing from your phone** with [Kobra 4 Server](tools/kobra4_server/README.md) (see below).

## Setting it up

1. Install a build of this fork (see *Downloads* below) and add the **Anycubic Kobra 4** printer from the printer selection.
2. Open the physical printer dialog (the connection icon next to the printer), choose **Log in to Anycubic** and sign in with your Anycubic account. The sign-in token stays in OrcaSlicer's local settings on your computer.
3. In **Host**, type the printer's name as it appears in your Anycubic account. With a single printer on the account, any text works. Don't use the dialog's **Test** button: it checks an OctoPrint connection, not the Anycubic Cloud, so it always fails.
4. Turn on printer agents: open **Preferences**, enable **Developer mode** in the *General* tab, then in the *Developer* tab, under *Experimental Features*, tick **Use printer agents instead of print hosts**. Without it the **Device** tab tries to open `http://<host>` as a web page and fails with "address not found", and **Print** uploads through the print host instead of the cloud.
5. The **Device** tab then shows the printer, and **Print** sends jobs to it. In the print dialog, **Bed Leveling** makes the printer level the bed before it starts.
<img width="958" height="566" alt="Captura de pantalla 2026-11-25 084915" src="https://github.com/user-attachments/assets/eda27c98-c6f7-4c78-a6ff-74c05b8eb4f5" />


## Printing from your phone: Kobra 4 Server

[Kobra 4 Server](tools/kobra4_server/README.md) is a small Windows program that runs next to this fork. Open its page
on your phone (scan the QR code it shows) to send STL, 3MF, OBJ or STEP files, pick the nozzle, quality, filament and
ACE slot, see the print time and grams before printing, and follow, pause or stop the running print. Multi-colour 3MF
projects are mapped to the ACE slots automatically. With Tailscale it also works away from home, and Android's *Share*
menu sends files straight to it. It can also watch a folder, such as a Google Drive one.

Download `Kobra4Server.exe` from the *Artifacts* of the [Build Kobra 4 Server](../../actions/workflows/build_kobra4_server.yml)
workflow; it finds OrcaSlicer and your Anycubic sign-in by itself. Its [README](tools/kobra4_server/README.md) (in
Spanish) explains everything, including how to run it with Python on Linux or macOS.

## Limitations

- Everything goes through the Anycubic Cloud, so the printer and your computer need internet access. LAN mode is not supported.
- The cloud is polled every 15 seconds, so the device page lags behind the printer by up to that long.
- Axis moves go in whole millimetres, and extruding or retracting from the device page and other manual G-code are not available through the cloud.
- Timelapses recorded by the printer cannot be downloaded from OrcaSlicer; take them from the printer's USB drive.
- The camera needs internet access to load Agora's web player, which the printer streams through.

## Downloads

Download the Windows installer or portable build from the [Releases](../../releases) page. No GitHub account is needed.

Builds of every change, including Linux, are produced by the [Build all](../../actions/workflows/build_all.yml) workflow and can be downloaded from the *Artifacts* of a successful run (a GitHub account is needed to download them).

## Installing on Windows

Run the installer, or unzip the portable build and start `orca-slicer.exe`. OrcaSlicer needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), which recent Windows versions already include. The installer uses the same folder as the official OrcaSlicer and replaces it, and both share the same settings.

## Building from source

The build is the same as OrcaSlicer's: see [How to build](https://www.orcaslicer.com/wiki/how_to_build) on the OrcaSlicer wiki.

## License

Like OrcaSlicer, this fork is licensed under the GNU Affero General Public License, version 3: see [LICENSE.txt](LICENSE.txt). OrcaSlicer includes a pressure advance calibration pattern adapted from Andrew Ellis' generator, licensed under the GNU General Public License, version 3. The Anycubic Cloud client follows the protocol documented by the [anycubic-cloud-api](https://pypi.org/project/anycubic-cloud-api/) project (GPL-3.0-or-later).
