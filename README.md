# LSC Camera Local

Local Home Assistant integration for selected battery-powered LSC Smart Connect cameras. One bridge, independent devices, no vendor cloud connection needed for normal operation once the cameras are on the LAN.

**First unified beta: v0.1.0-beta.1 (bridge version 0.1.0).** Tested with one IPB217 doorbell and one IPC271 solar camera simultaneously, using their original firmware. Not a replacement firmware. Please read the compatibility and privacy requirements before using a device package.

| Model | Local integration | Initial network enrollment |
| --- | --- | --- |
| [IPB217 doorbell](devices/IPB217/README.md) | Tested on one device | Staged app-free enrollment tested on a previously used, factory-reset reference device |
| [IPC271 solar camera](devices/IPC271/README.md) | Tested on one device alongside IPB217 | Requires existing native LAN connectivity for this public beta. Cloudless enrollment demonstrated on the reference unit; the public per-device workflow is not ready |
| Additional IPC271 cameras | Per-IP routing implemented and host tested | Second physical unit not tested |
| Mains-powered models / other firmware | Not supported yet | Not supported yet |

### Choose your camera

Use just the package for your own model, plus the same HA bridge for everyone. See [the common bridge installation](docs/INSTALL.md) and the model guide above. Neither device requires the other. The IPC271 configuration list may be empty when using only the doorbell.

The new repository is the development home for the unified bridge. The [original IPB217 standalone project](https://github.com/MarcoFilius/lsc-ipb217-local) remains a fallback for existing 0.38.3 users. Do not run both the old and unified apps together.

### Features

- Local H.264 video, audio and HA media recordings; live viewing via LAN WebRTC.
- MQTT discovery, independent motion events, battery sensors and settings; the IPB217 additionally supplies button-ring events and locally captured ring snapshots.
- IPC271 staged native configuration, bounded PIR recording duration, battery updates on native timer wakes and independent heartbeat measurements. Timer wakes do not deliberately start video.
- Separate model dashboards and an optional combined dashboard. Built-in HA cards only.
- Additional IPC271 receivers are isolated by the reserved source IP, MQTT device ID and distinct media ports. No wake-on-demand, full two-way speech, emergency continuous recording, or mains-camera support in this release.

### Install the HA app

Add this repository URL to the Home Assistant app store (Settings > Apps > Install app > Repositories):

https://github.com/MarcoFilius/lsc-camera-local

Install **LSC Camera Bridge**, configure the actual LAN/MQTT details and explicitly enable the cameras you have. All camera options are disabled by default until you configure at least one device. The initial app build may need Internet for normal open-source dependencies on HAOS; the cameras themselves should remain on a trusted isolated LAN, with WAN blocked. See [INSTALL.md](docs/INSTALL.md).

If you prefer manual local install, download the bridge release ZIP and copy its HAOS/lsc_camera_bridge folder into the local apps directory. The firmware/SD programs do not live in the HA container.

### Download contents and source

The GitHub release has three independently downloadable ZIPs, the SHA-256 manifest, and source available from the repository. No vendor firmware, original native executables, device-specific SDK commit binaries, dumps, credentials, private backup files, recordings or snapshots are distributed. Project-created small ARM helpers and their source/builders are included, with attribution and compatibility guards. See [binary provenance](docs/BINARY-PROVENANCE.md) and [privacy](docs/PRIVACY.md).

### Limitations and safety

Use on devices you own and control. Verify both exact stock executable fingerprints before using the device's SD payload; stop on mismatch or a refused write. Keep personal device backups outside the repository. Do not erase an installed SD's wake counter/recovery directories. A power interruption during persistent native configuration saves can cause unrecoverable problems. Read each model guide.

This local bridge uses trusted-LAN transport and source-IP checks, not public Internet authentication. Do not expose its camera, RTSP or WebRTC ports externally. No affiliation with LSC/Action, Tuya or Home Assistant. See the [MIT license](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.md).

See [tested status](docs/VALIDATION.md) and [release process](docs/MAINTAINERS.md). Report only sanitized log excerpts and exact firmware fingerprints, never a full SD archive.
