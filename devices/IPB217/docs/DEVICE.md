# Device and firmware compatibility

## Tested reference unit

| Item | Observed information |
| --- | --- |
| Manufacturer/branding | LSC Smart Connect |
| Retailer / article number | Action / 3229532 (printed on the tested box) |
| Model identifier | IPB217 (also found in native application strings) |
| Product type | Battery-powered Wi-Fi video doorbell with PIR, microphone, speaker, IR illumination and separate USB-powered chime |
| Firmware release | 6.9.46 (recorded reference version in the development notes) |
| Application build date | 3 August 2026 (string in original app_boot) |
| SDK version | V0.10.01, from original /etc/Version |
| Platform | AK3918AV130, as identified in the Tuya IPC build strings |
| Native application ABI | 32-bit ARM EABI5, static ELF executables |
| Wi-Fi | 2.4 GHz; WPA2-Personal used in testing; AIC8800 driver present |
| Original flash capacity | 8 MiB (8,388,608 bytes in original dump) |
| Video used | H.264 main stream, observed 2304 x 1296, nominal ~15 fps (actual varies) |
| Microphone | G.711 A-law, 8 kHz mono before bridge conversion |
| Speaker | Native local media IPC; 8 kHz mono G.711 A-law input |
| Wireless chime | Native support observed; 433drv driver present, exact RF protocol not validated |

These observations describe one device and one firmware variant. The separate
Tuya IPC SDK build string includes 6.2.16; that is not the device release
number. Do not confuse the build date with release number.

## Retail packaging

Retail packaging is described in the original [IPB217 project](https://github.com/MarcoFilius/lsc-ipb217-local). No photos or personal camera captures are included in this package.

The retailer's **labelled specifications**, not independently measured
performance or project compatibility claims, are:

| Feature | Retail box specification |
| --- | --- |
| Article no. | 3229532 |
| Image resolution | 2304 × 1296 (1296p HD) |
| Wi-Fi | 2.4 GHz, 802.11 b/g/n, WPA/WPA2 |
| Advertised Wi-Fi range | 25 m |
| Bluetooth | Channels 0–39, advertised range 10 m |
| Viewing angle | 100° |
| Night vision range | 5 m |
| Weather resistance | IP54 |
| MicroSD card | Up to 128 GB (not included) |
| Audio and chime | Two-way audio, 22 melodies |
| Doorbell battery | 2 × rechargeable 18650 lithium cells, 4400 mAh as labelled |
| Power / accessories | 5 V DC, USB-C cable (1 m); USB-A chime, 5 V DC |

Use the manufacturer's charging and battery-handling instructions. The
128 GB retail card claim does not establish compatibility with the SD
hook; use a known-working FAT32 card for this project's initial setup.
The original retail two-way audio and chime features are not a claim
that complete Home Assistant talk-back or chime melody selection has
been implemented. Firmware checks are still required even for a box
with the same article number.

## Exact executable fingerprints

The reference applications were extracted from the factory flash before
registration. Check the native files on your own device, not a downloaded
firmware from another owner.

| Native file | MD5 (runtime guards) |
| --- | --- |
| /moobox/bin/app_boot | 062d8061b69c3348c47b77f854896c81 |
| /moobox/bin/app_media | 9e46c4fa5cac68c2de2971dc906e3567 |

SHA-256 for reproducible identification:

```text
app_boot   3a736af8256e81b7fe5b1cb58d2a5bdd52b149c72e13316f49ed184982627a52
app_media  fe9df34bd7779bc74795af1e55af1ca45c30b83164f11b041531a66b063b4ac9
```

MD5 is used only as a compatibility fingerprint in the stock BusyBox
environment, not as a security signature. Fingerprint matches are necessary
but not sufficient to establish hardware compatibility.

## Why no original firmware download?

The project uses the firmware already installed on the device. It does not
replace bootloader, kernel, application executables or partitions. The project
maintainer has a complete 8 MiB flash dump of the original factory firmware,
made before the doorbell was registered, and retains it privately for reference
and recovery. It cannot be included in this public repository: permission to
redistribute the third-party proprietary firmware has not been established,
and factory and configuration areas can contain per-device identity,
calibration, onboarding secrets or credentials, including on an unregistered
unit. Later registration-state backups are also private. No downloaded
firmware dump is needed. The factory-reset enrollment route requires a
privately captured backup of your own device; see
[LOCAL_ENROLLMENT.md](LOCAL_ENROLLMENT.md). Do not flash another owner's dump.

The reference partition inventory was:
SPL, ENV, ENVBK, DTB, KERNEL, ROOTFS, FACTORY, PARAM, CONFIG, USR_CONFIG,
APP2, FASTSYS. Previous comparison after registration showed changes only
in configuration/parameter areas, not the native executable partitions.
This is an observation, not a guarantee that future vendor updates are safe.

If you want a hardware recovery backup, make and privately retain your own
device-specific backup before experiments; verify duplicate read hashes.
Hardware flash programming needs correct board voltage/pinout, isolated
power and skills; it is not required for installing this project. Recovery
from an unsupported firmware or a damaged unit is outside this release.

## First check: read-only SD

See [INSTALL.md](INSTALL.md). The factory firmware contains a boot-time SD
test hook that looks in /tmp/sdcard/test_shell and runs files in that
directory. The compatibility package uses it to write only SDK text and
two executable fingerprints to the SD card. There is no Wi-Fi configuration,
audio/video capture, firmware memory access or flash write in that probe.
If the hook is absent, or either fingerprint differs, stop. Do not proceed
by modifying the hash guards.
