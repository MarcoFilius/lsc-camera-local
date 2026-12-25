# Validation — unified v0.1.0 beta

Reference physical test (23 Dec 2026): one IPB217 doorbell and one IPC271 solar
camera connected simultaneously to a single HAOS app. Both media streams,
audio, motion events, battery readings and separate saved clips were observed.
The ring snapshot was verified. Independent recording settings worked:
the doorbell requested a 60-second awake window and the solar cam saved a
45.06-second clip. The doorbell recording may be slightly shorter than the
awake window. Native solar timer reports updated telemetry without deliberately
starting video.

Host-only regression: private LAN configuration validation, independent MQTT
identities, per-IP route selection, concurrent AV socket routing, and separate
solar request/heartbeat state. Additional physical solar cameras have not yet
been tested. The public-address examples and first app-store installation
from this repo need a fresh user-side test. Existing film/audio timestamp
warnings can occur; inspect actual recordings as part of acceptance.

This is a bridge-side beta, not a camera enrollment or firmware package.
No vendor-cloud onboarding or factory-reset enrollment is provided here.
No personal log archives or recordings are distributed. Full two-way speech,
emergency long recording, remote wake and mains-camera support remain out of
scope. Battery percent is estimated.
