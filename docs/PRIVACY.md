# Privacy and publication gate

Public source is intentionally separated from local, per-device outputs. Wi-Fi SSIDs/passphrases, broker usernames/passwords, actual device IP profiles, SDK encryption keys, native database records and personal recordings must remain private. Capture and recovery directories may contain sensitive device identity and credentials even when the surrounding log is harmless. Do not publish or share full SD archives.

- Do not commit generated SD/enrollment output folders, local app options, credentials, .env files, device dumps, original vendor files, raw databases, keys, logs or captured images/video/audio.
- Use only the exact prepared source archive for the first release. Its manifest covers each expected public file; its dedicated binary list records small project ARM ELFs and a synthetic tone sample. The original vendor executables are identified only by their runtime guard fingerprints.
- Run tools/audit_release.py and tools/build_release.py before publication. Review every added file; the manifest is an explicit release allowlist, not a general-purpose secret scanner. Never just regenerate manifests from a development folder with personal files. Gitignore is only a safeguard against accidental adds, not a security or history guarantee.
- Keep generated IPB217 enrollment stages (including encrypted per-unit helpers) and actual wifi.txt outside the checkout. The IPC271 research source is not a ready-to-copy SD. The device package contains standalone integration only.
- Do not publish personal screenshots, recordings, packet captures, or recovery material in issues. Share sanitized text status lines, exact compatibility hashes and model information.
- The shipped test key, credential labels and test fixtures used in synthetic code are intentionally fictitious. Empty MQTT defaults and example private IPv4 addresses are placeholders. Enter real broker credentials only in the HA app configuration.

The local streaming services rely on trusted LAN policy; they are not public authenticated Internet endpoints. Do not expose them with a port forward. Keep devices and HA on an appropriate isolated network.
