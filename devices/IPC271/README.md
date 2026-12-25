# IPC271 — battery solar camera device package

**Public beta supports an already LAN-connected reference IPC271.** The owner demonstrated native cloudless WLAN reconnect without the SD on one unit after private staged investigation; the original SDK helper payloads were per-unit. This package deliberately excludes those generated data and is NOT a factory-reset enrollment installer. If the unit is not locally connected, wait for a separately validated public per-unit enrollment tool. Do not deploy the historical research code or use someone else's backup.

Exact stock application MD5s (known hardware; retail branding alone is not enough):

| Native executable | Required MD5 |
| --- | --- |
| app_boot | ee42654b4a9c07e96988cb1fc83ae9df |
| app_media | 9e46c4fa5cac68c2de2971dc906e3567 |

The project does not distribute these files. The compatibility card (compatibility/SD contents, only test_shell/compatibility.sh) is a read-only check adapted from IPB217 for the known hashes. Power off before inserting/removing a FAT32 card, fully charge, boot, stop and require MATCHED_EXECUTABLES in lsc-compatibility.txt. This new solar standalone checker is host-checked but not separately tested on hardware; if no log/mismatch, stop, do not weaken the guards. The integration scripts also independently check exact native firmware/process/helper fingerprints.

## Configure an already connected device

Reserve distinct HA and camera IPs on the same private /24, block camera WAN while allowing local traffic, and use the exact same values in the HA app. **Do not copy example IPs blindly.**
From this device package root, run (Python 3.10+):

    python prepare_sd.py --host 192.168.50.10 --camera 192.168.50.21 --timezone utc --output solar-install

This prepares the entire SD program directory with checked source-IP guards, receiver address, checksum-verified speaker receiver IP comparison and timezone (utc or cet). The example SD/ folder is a build template; use the generated directory, not the original. Do not copy the whole package to the camera.

Keep native Wi-Fi unchanged. With camera off, copy the generated folder's contents to its FAT32 SD root. For an existing working installation, **do not format or discard config_wake_run.txt or PRIVATE_HA_CONFIG_RECOVERY_DO_NOT_UPLOAD/**; preserve all per-device recovery markers and logs, replacing only the program files. Do not copy another camera's counter/recovery data.

Install the [unified bridge](https://github.com/MarcoFilius/lsc-camera-local/blob/main/docs/INSTALL.md). Under ipc271_cameras add the matched IP with id primary for the original/first solar camera. If you have only this camera, disable doorbell. Use separate stable IDs and media ports for any additional cameras. Second-camera hardware validation remains pending.

## Validate

Power on; look for MQTT discovery, media receiver ready, PIR motion event, audio/video, battery state and recording in HA Media. Let it sleep. A normal PIR recording obeys configured native duration with a bounded additional awake margin and verified trimming. A timer wake (native cause 146) sends a read-only heartbeat and battery update only. Observed timer interval is unknown until another heartbeat; it measures observed reports rather than a guaranteed schedule. Do not intentionally force periodic wakes.

Only after passive testing: stage one configuration change, explicitly Apply, wait for the next eligible PIR and verify the saved native value on a subsequent fresh wake. Status refusal or mismatch means stop and inspect sanitized logs. The request attempt markers prevent automatic retry. A native persistent write can be interrupted by power loss; keep backups private and preserve the markers.

The new generalized SD generator preserves the known helper fingerprints and was host-tested across three private /24s including the reference host. Original 0.10.0 SD and the combined HA bridge passed physical operation on the reference LAN; the newly personalized public IP profiles and additional units still need hardware testing.

## Enrollment research

See the [source-only investigation](https://github.com/MarcoFilius/lsc-camera-local/tree/main/devices/IPC271/research) in the repository. The public device download intentionally excludes the research code and every original device-specific enrollment payload. No vendor binaries, personal WLAN data, recovery records or raw flash dumps are required for an already-LAN-connected unit.
