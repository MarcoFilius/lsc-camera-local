# IPB217 staged local Wi-Fi enrollment

Start with [the user guide](../docs/LOCAL_ENROLLMENT.md). This optional
feature is independent of the V38.3 media and MQTT bridge.

| Directory | Role |
| --- | --- |
| capture/SD | Physically tested v0.2.2, read-only capture of native device inputs |
| param/SD | Physically tested v0.3 native PARAM write template; intentionally no real wifi.txt |
| param/source | Original ARMv5 helper generator code and instruction-level synthetic tests |
| sdk/PC | Physically tested v0.4 PC offline candidate/ARM helper generator |
| sdk/SD_TEMPLATE | Physically tested v0.4 shell template; not a runnable card until generated |
| prepare_enrollment.py | New host-side wrapper: build both private commit folders, checking Wi-Fi/backup once |
| wifi.example.txt | Public placeholder for a private two-line WLAN configuration |

Use the host wrapper, not the unprocessed templates (except the read-only
capture SD). Keep actual inputs and output outside the repository.
The stage scripts and existing helper binaries are unchanged from the
reference test versions. The PC wrapper adds validation of the shared
credentials and creates both private stage directories before any native
write. Both stages still require separate boots and successful readbacks.
The public archive includes no vendor binary or device-specific key,
ciphertext, credentials or backup. The license of the project-created
source is the repository's MIT license.

## Host regression checks

Python 3.10+ and cryptography are required for the SDK and wrapper tests.
From the repository root:

```sh
python enrollment/tests/test_prepare_enrollment.py
python enrollment/sdk/tests/test_sdk.py
python enrollment/param/source/test_param_save.py
python enrollment/param/source/test_probe.py
python enrollment/param/source/test_db_probe.py
```

On Linux the read-only capture and PARAM shell tests also work with
mock files and process state:

```sh
python enrollment/capture/tests/test_backup_mock.py
python enrollment/param/tests/test_shell_mock.py
```

These tests do not access a doorbell. The fixture data are synthetic;
the shell mocks do not execute actual flash writes. In the hardware
test, separate commit v0.3 and v0.4 success logs and cold boot without
enrollment SD verified persistent Wi-Fi. The SDK helper tests exercise
the actual generated ARM instructions against mock files; the wrapper
itself has not been hardware-rerun as a separate public package.

To reproduce the checked target helpers, use the builders in
param/source/. The native signature/patch verification requires the
owner's exact original app_boot locally (never distributed or published).
The generated per-unit SDK helpers come from sdk/PC/prepare_sdk.py,
called by the wrapper. There is deliberately no universal ready-to-copy
SDK writer that embeds an owner's data. A change to a helper requires
appropriate verified fingerprints and new tests — never disable guards.

No direct raw MTD writes, permanent vendor executable patches, device
identity modifications, or cloud account creation are part of enrollment.
Persistent configuration saves have a real risk if interrupted. Do not
try recovery by writing factory partitions or using a different unit's dump.
