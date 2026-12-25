# IPB217 setup with the unified bridge

## 1. Confirm the firmware before any modifications

Use a separate known-good FAT32 card and a charged, powered-off doorbell that you own. Copy the contents of compatibility/SD (only test_shell/compatibility.sh) to the card root; do not mix with other scripts. Insert while powered off, boot for about 20 seconds (ring if needed to wake), power off and read lsc-compatibility.txt on your PC. Require MATCHED_EXECUTABLES and both exact fingerprints in [DEVICE.md](DEVICE.md). If there is no log or a mismatch, stop rather than loosening guards. Remove the compatibility card after the check.

## 2. Network enrollment

If the native WLAN already works, skip this. For a factory-reset matching reference unit, follow [LOCAL_ENROLLMENT.md](LOCAL_ENROLLMENT.md) carefully. It creates private per-unit SD stages from that exact device's own backup; it does not redistribute an original flash image. A different batch or unsupported firmware is not covered; stop on refusal or mismatch. Preserve backups and never interrupt a write. No universal unattended setup is claimed.

## 3. Generate your matching files on the PC

Reserve HA and doorbell IPv4s on a private /24, using actual addresses (the following are examples):

    python configure.py --ha-ip 192.168.50.10 --doorbell-ip 192.168.50.20 --ha-origin http://homeassistant.local:8123 --timezone utc --output install

Run from the root of this device package (Python 3.10+). The generator refuses existing output, validates checked receiver fingerprints and changes only the reference IP literals, four source-IP comparison immediates and timezone. Output install/SD contains the full integration program. Use utc or cet. No Wi-Fi credentials are required here.

## 4. Install Mosquitto and Samba on HAOS

Use the common [unified bridge guide](https://github.com/MarcoFilius/lsc-camera-local/blob/main/docs/INSTALL.md) to set up MQTT and install LSC Camera Bridge 0.1.0 via the repository or bridge ZIP. In the app configuration, use the same host/IP, set doorbell_enabled true, specify doorbell_ip, and use ipc271_cameras: [] if no solar camera. Enter your existing MQTT credentials privately. Stop old IPB217 bridge, not both at once.

## 5. Copy the integration program

With device off, copy the contents of generated install/SD to a matching FAT32 card root. Do not use the generated enrollment card for daily integration; preserve its private stages/recovery separately. For an existing working card, preserve its own counters and recovery/log folders, replacing only program files if changing addresses. Never format a working card unnecessarily.

## 6. Run HA

Start bridge, verify MQTT connection plus listener startup; power on or wake the camera. The stock native WLAN persists without the enrollment SD, but media integration requires the normal program SD.

## 7. Acceptance checks in this order

PIR wake, live audio/video, standby/sleep, a button ring from standby, snapshot, battery, saved recording in HA Media, a second motion wake. After passive testing use PIR sensitivity, recording window and other verified controls. The 60s doorbell awake window includes startup and can yield less than 60s of video. If only using this camera, import the standalone doorbell dashboard. For upgrades check actual entity IDs; don't delete MQTT entities.
