# Factory-reset Wi-Fi enrollment without LSC Smart Connect or Tuya

**Hardware-verified on the project owner's single IPB217, firmware 6.9.46
(build 2026-08-03), 22–23 December 2026.** The owner factory-reset the
previously used doorbell, captured its own backup, committed the native
Wi-Fi parameters and SDK direct-connect configuration, and confirmed a
successful cold boot and LAN ping **with the enrollment SD removed**.
The doorbell's Internet access was blocked and no app or vendor pairing
was performed during this test. The owner then completed the existing
V38.3 Home Assistant installation, with one MQTT reinstallation caveat
documented in [INSTALL.md](INSTALL.md#4-install-mosquitto-and-samba-on-haos).

This is evidence for one matching factory-reset unit, not a claim that
every new manufacturing batch or firmware is supported. A never-enrolled
second device has not been tested. The staged on-device scripts are
the physically tested v0.2.2 (backup), v0.3 (PARAM) and v0.4 (SDK) scripts.
The public wrapper that prepares both SD stages in one offline command
has host tests, but the combined packaging convenience has not had a
second independent hardware run.

## Before starting

- If the doorbell already works on your intended Wi-Fi, **skip enrollment**.
  Do not reset a working unit just to remove cloud access. For the new
  route, use a factory-reset unit you own. A factory reset removes existing
  settings; use the normal reset procedure for your device.
- First follow [the compatibility check](INSTALL.md#1-confirm-the-firmware-before-any-modifications).
  Both exact stock executable fingerprints must match. Do not bypass guards.
- Prepare an isolated 2.4 GHz WPA2-Personal network with DHCP. Block the
  doorbell's WAN access before enrollment; allow its eventual local
  connection to Home Assistant. No pairing app, vendor account, vendor
  cloud access or phone Bluetooth pairing is required by these scripts.
- Fully charge the bell and ensure stable power. Use a known-good FAT32
  microSD card and enough local PC storage to keep its private backup.
  Power off before inserting/removing a card, safely eject from the PC,
  and **never interrupt a persistent write**.
- A PC with Python 3.10+ and the `cryptography` package is needed.
  Install the dependency on the PC (not on the bell) if necessary:
  `python -m pip install -r enrollment/requirements.txt`.
  Once dependencies are installed, the enrollment preparer is offline.
  HAOS itself may still need Internet for its initial app build, entirely
  separate from doorbell enrollment.

## 1. Capture the device's private factory-state backup (v0.2.2)

1. Copy the contents of `enrollment/capture/SD/` to a clean FAT32 card.
   Its root contains `private-backup.enabled` and
   `test_shell/diagnostic.sh`. Do not mix with other scripts.
2. Start the powered-off, unpaired doorbell with that card inserted.
   Allow at least 60 seconds for the copy (wait longer if still active).
3. Power off, retrieve the card, and open `ipb217-backup-status.txt`.
   Require `BACKUP_COMPLETE` (and `backup.complete` in the output
   directory). The capture never writes to the native device inputs.
4. Save the **entire** `ipb217-private-backup/` folder to a secure local
   PC directory **outside the repository**, e.g.
   `C:\IPB217-private\ipb217-private-backup`. Retain the original
   unchanged. The folder contains 12 raw MTD partition snapshots, two
   regular SDK DB files, the device-local SDK encryption key and the
   completion marker. If capture refuses or finishes incompletely, retain
   what you have privately, do not proceed, and review the log.

The full raw snapshot is not atomic; the regular SDK files and PARAM
have a separately verified stable capture window. This is a private
working backup, not a verified bootable recovery image. Never flash
another unit's dump. Do not upload backups, their contents, or full SD
archives to GitHub or public troubleshooting posts.

## 2. Enter Wi-Fi details and generate both SD stages on the PC

Copy `enrollment/wifi.example.txt` to a safe local folder **outside the
repository** as `wifi.txt`. Replace its two lines with the exact SSID
and WPA2 passphrase, respectively. No labels, quotes, BOM, extra lines,
or whitespace trimming. LF/CRLF accepted. Use printable ASCII only.
Standard SSID/passphrase bounds apply (1–32 / 8–63 characters), plus the
fixed SDK record capacity of this firmware. For this reference layout
the sum of the two rounded-up lengths divided by three must not exceed
17: use a short test SSID and a strong 16-character randomly generated
temporary network passphrase to start. Longer combinations may be
refused rather than truncated. WPA3-only, enterprise or captive-portal
networks are not validated.

Run from the device package root, substituting paths to your own local files.
Windows PowerShell example:

```powershell
python enrollment/prepare_enrollment.py "C:\IPB217-private\ipb217-private-backup" --wifi "C:\IPB217-private\wifi.txt" --out "C:\IPB217-private\enrollment-ready"
```

On Linux/macOS, use `python3` and your own local absolute paths. The
output parent must exist and the output directory must **not** already
exist. The wrapper validates factory backup geometry, PARAM CRC and
matching blank records, both SDK copies, record layout, CRC, AES
decryption and the exact offline direct-mode candidate. It refuses
unsupported/corrupt state or oversized credentials before persistent
writes are attempted. Successful preparation prints
`ENROLLMENT_SD_FOLDERS_PREPARED=1`.

You get two private directories:

- `01-param-sd/`: native PARAM Wi-Fi save.
- `02-sdk-sd/`: per-unit SDK direct-mode commit, generated locally using
  the owner's backup key; no original key file or raw firmware bundled.

Use the same Wi-Fi values for both stages. Do **not** edit the generated
files or mix the folders. If a valid credential change is needed before
enrollment begins, regenerate both stages into a fresh output directory.
This is one PC command and two controlled commit boots, **not** an
unattended single-boot installer.

## 3. Commit native PARAM (v0.3)

1. With the doorbell powered off, copy the contents of `01-param-sd/`
   to a clean FAT32 card. Insert it, power on, and allow at least
   60 seconds; wait until the operation has completed. The unit may
   appear unresponsive because the native application is deliberately
   paused during the guarded save. Do not interrupt the writer.
2. Power off, retrieve the card and check `ipb217-param-status.txt`.
   Require these lines:
   ```text
   PARAM_PRIMARY_EXPECTED_READBACK_VERIFIED
   PARAM_ONLY_COMMIT_COMPLETE
   ```
3. Save `ipb217-param-private-recovery/` privately with the original
   backup; the one-shot recovery directory prevents accidental retries.
   The native save uses a minimal, signature-checked temporary in-RAM
   copy of the stock CLI, not an installed executable patch. It writes
   only the primary native PARAM record via the native save routine.
   Whole-partition predicted readback is verified. The SDK has not yet
   been provisioned; Wi-Fi need not connect at this point.

Stop on any refusal or incomplete save. Do not factory-reset or try
to restore raw MTD files to continue the next stage.

## 4. Commit the SDK WLAN direct-connect state (v0.4)

1. Use a separate clean card, or after securely copying the previous
   stage's logs/recovery files onto your PC, clear that card for reuse.
   Copy **only** the contents of `02-sdk-sd/` to its root. With the
   bell powered off, insert and power on. No separate PARAM postboot
   diagnostic is necessary: v0.4 checks the exact native WLAN credentials
   in live RAM and confirms the SDK remains in the known factory state.
2. Allow at least 60 seconds and do not interrupt a write. Power off,
   remove the card and inspect `ipb217-sdk-status.txt`. Expected:
   ```text
   NATIVE_PARAM_RAM_MATCH_VERIFIED
   BACKUP_COMMIT_READBACK_VERIFIED
   BOTH_DATABASES_COMMITTED_AND_VERIFIED
   SDK_COMMIT_COMPLETE
   POWER_CYCLE_REQUIRED_DO_NOT_RETRY
   ```
3. Preserve `ipb217-sdk-private-recovery/` privately. Do not run this
   SD again after any commit attempt. If a guard refuses or readback
   fails, stop and retain the log and backups. No automatic retry or
   raw partition restoration is supported.

The SDK helper derives and validates the expected encrypted record
offline, changes only `gw_wsm` WLAN fields and the native direct-connect
policy (`nc_tp` 2 → 6), preserves the unrelated state and identity, and
writes only the required scoped record bytes and metadata through the
mounted USR_CONFIG JFFS2 files. The backup DB is committed and verified
first, then the primary. It flushes and checks the **full** file
readback, and leaves app_boot paused rather than resume stale cached
configuration. No cloud registration or credentials are synthesized or
removed. The encryption key, installed executables, other partitions,
LED/MCU behavior and media integration are not changed here.

## 5. Confirm independent native Wi-Fi and install Home Assistant

1. **Remove the enrollment SD** and cold boot. Leave WAN blocked.
2. Locate the unit in the AP's DHCP/client list and ping its local IPv4
   while it is awake. It may stop replying in battery standby; that is normal.
   Only successful cold-boot association and DHCP/ping establish independent
   provisioning; the SDK success log alone is not sufficient.
3. Reserve its IP and HA's IP on the intended private /24 LAN. Continue
   from [INSTALL.md section 3](INSTALL.md#3-generate-your-matching-files-on-the-pc)
   with the device package `configure.py` and the unified LSC Camera Bridge. Use a clean
   generated integration SD, not the enrollment payload.
4. If reinstalling the bridge, explicitly open its Configuration and
   re-enter/check `mqtt_username` and `mqtt_password`; the app may not
   prompt during reinstall. Save/start/restart it and require
   `MQTT connected; publishing discovery` before testing events or video.
   These are MQTT broker credentials, not Wi-Fi credentials.
5. Run the normal acceptance checks in [INSTALL.md](INSTALL.md#7-acceptance-checks-in-this-order).

Once provisioned, the **stock Wi-Fi connection persists without an SD
card**. The ordinary integration still requires its own SD for the local
media/event helpers. Removing the integration SD or uninstalling the
bridge does not undo Wi-Fi enrollment.

## Privacy and troubleshooting

The generated SDs contain WLAN credentials, device-specific encrypted
record data, and private recovery originals. FAT32 file permissions are
not a confidentiality boundary; deletion is not secure erasure. Keep
them locally and use dedicated test credentials. Keep your original
backup private and never commit actual `wifi.txt`, generated folders,
logs, backups, proprietary firmware, cryptographic key material or
identity data. For help, share only the relevant sanitized status lines.
The public repository contains only project-created helpers, guarded
firmware-specific signatures, source, templates and placeholder text.

All compatibility and state refusals are intentional. A successful
run does not imply compatibility with another unit or other firmware.
No recovery from interrupted persistent writes is guaranteed. If the
device is already connected to Wi-Fi, do not use this one-shot workflow.
For broader support or a truly single-boot installer, gather additional
hardware evidence with the same safety checks.
