# Maintainer release workflow

Repository: https://github.com/MarcoFilius/lsc-camera-local (one HA repository, not a device-specific app repo).

1. Create a new empty repository using the name lsc-camera-local. Initially private. Do not initialize with README, license or gitignore; the prepared source archive includes these.
2. Extract the source archive into a new clean folder. The repository root is the inner lsc-camera-local folder containing repository.yaml, lsc_camera_bridge/config.yaml, devices/ and dashboards/. Do not upload the containing ZIP or a nested parent folder as the repo root.
3. In that directory, run python -B tools/audit_release.py. It must pass. If any file is unlisted, stop; don't blindly regenerate the manifest. Use an entirely separate workspace for flashing/SD generation, dumps, credentials, recovery, logs and images.
4. Initialize Git and add only the audited tree:

       git init -b main
       git remote add origin https://github.com/MarcoFilius/lsc-camera-local.git
       git add -A
       git status --short
       git diff --cached --stat
       git commit -m "Initial unified LSC Camera Bridge beta"
       git push -u origin main

   Authenticate with your normal GitHub login; never put a token in a command or URL. Inspect files staged and the GitHub tree while private. No previously used private workspace, .git directory or history should be uploaded.
5. Check local HAOS installation from the bridge ZIP. Make repository public when ready, then add its URL to HA's app-store repositories and verify install/start on a clean HA instance or your own HA after safely stopping the older bridge. Check both models and the separate dashboards. The public beta still needs this end-to-end installation test.
6. Publish GitHub release v0.1.0-beta.1 against main. Title: LSC Camera Bridge - first unified beta. Mark it as a pre-release. Attach three device/bridge ZIP assets and release-SHA256SUMS.txt; GitHub auto-generates the source archives. State that solar factory-reset enrollment is research-only, only one physical solar unit tested, and do not claim new firmware or full remote wake/two-way speech.
7. For future releases, update the bridge app version in lsc_camera_bridge/config.yaml and its changelog; keep the two device trees independent. Review exact changed public files and SHA-256 manifests before rebuilding. Run python -B tools/build_release.py --output ../new-release-assets (new directory outside checkout).
8. Keep the existing lsc-ipb217-local repo, release tags and standalone bridge available for rollback. Apply the separate legacy update only on the matching base or merge it manually; maintain a link to this repo. Do not put a duplicate unified app in the legacy repository.

For the next model, add a separate device tree, bridge handler and dashboard template. Reuse shared services rather than forking the entire app; distinguish firmware fingerprints and privacy boundaries.
