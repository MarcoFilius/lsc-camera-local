# IPB217 battery doorbell

The unified bridge was tested with one existing compatible IPB217 local
integration. It exposes live audio/video, motion and ring events, local
recordings, a ring snapshot, battery information and supported controls.

Reserve a distinct LAN address for the camera and configure the same
address in the shared HA app. Use the existing compatible camera
configuration; no device-side software or initial enrollment tools are
distributed here. Do not disturb a working installation or erase its private
device state. Other hardware and firmware revisions are not verified.

See the [shared installation guide](../../docs/INSTALL.md) and
[doorbell dashboard](../../dashboards/doorbell.yaml). For a doorbell-only
setup, enable the IPB217 and leave the IPC271 list empty. The standalone
project remains available at https://github.com/MarcoFilius/lsc-ipb217-local.
