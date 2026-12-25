# Privacy and publication gate

Only the reviewed HA bridge, dashboards, documentation, tests, release tooling
and a synthetic test-tone asset belong in this repository. No vendor firmware
executables, root-access helpers, firmware research, private flash dumps,
device-specific recovery files, actual Wi-Fi/MQTT credentials, device identity
or personal recordings are distributed.

Keep per-install configuration, camera-side artifacts, integration state,
database records, dumps, logs and images outside the Git checkout. Enter actual
credentials in HA's configuration interface only. Use illustrative addresses
in public examples; do not commit generated personal dashboards.

The .gitignore policy is a safeguard, not a way to remove tracked secrets or
erase history. The SHA-256 manifest freezes reviewed content; it is not a
general-purpose secret scanner. Review new files and staged changes manually,
and audit the exact archive before publishing.

The bridge is intended for trusted local LAN access. It does not provide
Internet-facing authentication. Use network isolation and do not forward
its ports. Share only sanitized diagnostic excerpts in issue reports.
