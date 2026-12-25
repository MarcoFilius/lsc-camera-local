# IPC271 battery/solar camera

The unified bridge was physically tested with one IPC271 camera using an
existing compatible local integration, alongside the IPB217 doorbell.
It supports local media, independent motion events, staged settings, bounded
recording, battery telemetry and native timer heartbeat.

An already working local camera-side integration and reserved LAN address are
prerequisites. This repository does not distribute camera-side installation,
initial WLAN enrollment tools, private recovery files or firmware. It is not
a factory-reset installer.

See the [shared installation guide](../../docs/INSTALL.md) and
[solar dashboard](../../dashboards/ipc271-primary.yaml).

For solar-only use, disable the doorbell in the app. Use the stable ID
primary for the original solar camera; additional units require distinct
IDs, reserved addresses and media ports. Multi-camera routing has been
tested on the host; a second physical solar unit has not yet been verified.
