# LSC Camera Local

One Home Assistant bridge for supported LSC Smart Connect cameras, with
model-specific dashboards and independent configuration. This is the first
unified beta (HA app 0.1.0). The bridge connects to existing compatible
camera-side local media/event integrations; it does not provision cameras,
ship firmware or provide an initial camera-side installation.

| Model | Status |
| --- | --- |
| [IPB217 doorbell](devices/IPB217/README.md) | Tested with an existing compatible local integration |
| [IPC271 solar camera](devices/IPC271/README.md) | Tested simultaneously with the IPB217 |
| [Additional IPC271 cameras](devices/IPC271/README.md) | Host-tested routing; additional physical units not yet verified |
| [IPC202KS3 (3 MP)](https://github.com/MarcoFilius/LSC-IPC202KS3) | Separate local camera project; not integrated into this bridge yet |
| [IPC202KS3 AV130L (2K dual-band)](https://github.com/MarcoFilius/LSC-IPC202KS3-AV130L) | Separate local camera project; not integrated into this bridge yet |
| Other models | Not supported yet |

- Local H.264 video, audio, WebRTC live viewing, and HA Media recordings.
- MQTT discovery, motion events, battery telemetry and supported camera settings.
- Doorbell ring events and ring snapshots.
- Solar heartbeat, independent PIR recording duration and staged configuration.
- Separate model dashboards and an optional combined dashboard.

Use the same app regardless of which supported model you own. Enable only
the devices you have. See [installation](docs/INSTALL.md), [validation](docs/VALIDATION.md)
and [privacy](docs/PRIVACY.md) before starting. Initial network enrollment
and camera-side firmware intervention are outside this repository's scope.

The [original IPB217 project](https://github.com/MarcoFilius/lsc-ipb217-local)
remains a standalone fallback. Stop the old bridge before starting this one.
Keep device data, credentials and recovery material out of Git.

The app is intended for trusted local networks. No public remote access or
port forwarding is supported. It uses source-IP routing and local MQTT,
not a public authenticated Internet service.

## Install

Add https://github.com/MarcoFilius/lsc-camera-local as a Home Assistant
app-store repository and install **LSC Camera Bridge**. Alternatively,
use the local app directory method in the [installation guide](docs/INSTALL.md).
Configure your own local addresses and MQTT credentials in Home Assistant.

This is a beta. Installation directly from the GitHub repository still
needs end-to-end validation. Full two-way speech, wake-on-demand, emergency
long recording and mains camera integration are not included in this version.

## Maintainers

The [publication guide](docs/MAINTAINERS.md) describes the repository
structure, review and release process.

## License

Project software is released under the [MIT License](LICENSE). See
[third-party notices](THIRD-PARTY-NOTICES.md) for dependency information.
No affiliation with LSC, Action, Tuya or Home Assistant.
