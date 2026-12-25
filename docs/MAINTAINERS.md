# Maintaining LSC Camera Local

The repository root contains repository.yaml; lsc_camera_bridge/config.yaml is
directly beneath the app folder. Do not nest the repository app under HAOS/.
The manual local-install ZIP, by contrast, places it under HAOS/.

- lsc_camera_bridge/: single HA app, with separate doorbell and solar handlers.
- devices/: model compatibility/readiness documentation.
- dashboards/: individual and combined HA dashboards plus generator.
- tests/: host-only regression.
- tools/: reviewed bridge release builder and audit.
- docs/: installation, validation and privacy.

For review, create a branch, run python -B tests/test_unified.py and verify
the changed source tree with python -B tools/audit_release.py after reviewing
and updating the manifest. No device-side payloads, native executables or
private state belong here. Keep changes in a pull request until reviewed.

Before releasing v0.1.0-beta.1: stop the old bridges, test the local app from
a clean copy, check single-model and combined configurations, verify both
dashboards and recordings, then test installation from the repository after
making it available. Mark the first release as a pre-release.

Build the manual bridge download with:

    python -B tools/build_release.py --output ../bridge-assets

Upload the resulting ZIP and release-SHA256SUMS.txt to the GitHub release
only after reviewing their exact contents. GitHub generates source archives.
Do not upload your development workspace. The original standalone IPB217
repo and release tags remain intact.
