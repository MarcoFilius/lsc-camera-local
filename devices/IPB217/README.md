# IPB217 — battery doorbell device package

For the confirmed IPB217 reference firmware only (6.9.46, 2026-08-03). This is the v0.38.3 reference SD program paired with unified bridge 0.1.0. It is not firmware. The original standalone project remains available separately.

1. Read [device compatibility](docs/DEVICE.md) and [installation](docs/INSTALL.md).
2. If the device already has working native Wi-Fi on your LAN, do not reset it. If factory-state, follow the proven staged [local enrollment guide](docs/LOCAL_ENROLLMENT.md). All per-unit inputs and outputs must remain private, outside this repo.
3. Generate matching integration SD program files with configure.py (not the enrollment SD).
4. Install and configure **LSC Camera Bridge** from the new unified repository. Only enable the doorbell if this is your only device.
5. Test PIR, ring, snapshot, battery and recording. A standby camera is not always reachable.

Do not copy the whole repository to the SD. The SD contains only generated installation program files and that device's own retained counter/recovery folders. The app, dashboards, tools and source stay on the PC/HA host.
