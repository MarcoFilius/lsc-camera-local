# 0.1.0

First unified beta. Reuses IPB217 v0.38.3 and IPC271 v0.10.0 receivers with isolated per-model/per-camera state. Source-IP multiplexing for additional IPC271s (host validation only). Physical doorbell + one solar concurrent validation complete. New installations explicitly configure their own LAN/MQTT camera list before starting. Do not run legacy apps at the same time. Separate installation data is not automatically migrated.
