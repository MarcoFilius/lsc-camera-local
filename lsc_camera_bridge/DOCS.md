# Unified HA installation

Read the model guide first: [IPB217](https://github.com/MarcoFilius/lsc-camera-local/tree/main/devices/IPB217) or [IPC271](https://github.com/MarcoFilius/lsc-camera-local/tree/main/devices/IPC271). Only use matching firmware; existing working local SD installations can be reused if their address profile has not changed.

## 1. Prepare the LAN and broker

Reserve a separate usable private IPv4 address for HAOS and each camera, on a private /24 network. The examples below are illustrative and must be replaced with actual addresses. Camera WAN should be blocked while DHCP, LAN Wi-Fi and access to HA remain allowed. Reserve storage for recordings. Configure a valid MQTT user privately in your broker and connect HA's MQTT integration; do not enable anonymous broker access.

## 2. Install one app

Add https://github.com/MarcoFilius/lsc-camera-local in the app store repository dialog (Settings > Apps > Install app > Repositories; UI names differ by HA version). Install **LSC Camera Bridge**. Alternatively, install the complete local app folder in the bridge release archive. Do not run old IPB217 or IPC271 bridges simultaneously: the same camera-facing ports and legacy MQTT device/client IDs are preserved.

Before replacing a legacy app, let both cameras sleep, confirm no queued or granted save remains, privately back up the old add-ons/configuration, stop them and disable their auto-start. Do not uninstall them until the beta is validated. A repository-installed app has its own persistent app data even if the upstream slug text matches an old local app. Settings, queued jobs, cached telemetry and wake observation state are not automatically migrated. Native persisted settings are reported on fresh wake. Existing recording directories remain in HA Media.

## 3. Settings

All devices start disabled until explicitly configured. In the app configuration, fill in listen_ip, lan_cidr, mqtt_host, mqtt_port, mqtt_username/password, discovery_prefix and the exact HA web origin (scheme + host + optional port; no final slash). Keep MQTT credentials out of Git and SD files.

Example for HA at 192.168.50.10, doorbell at .20 and solar at .21:

    listen_ip: 192.168.50.10
    lan_cidr: 192.168.50.0/24
    ha_frontend_origin: http://192.168.50.10:8123
    mqtt_host: 192.168.50.10
    mqtt_port: 1883
    discovery_prefix: homeassistant
    doorbell_enabled: true
    doorbell_ip: 192.168.50.20
    doorbell_rtsp_port: 28554
    doorbell_webrtc_port: 28889
    doorbell_ice_port: 28189
    ipc271_cameras:
      - id: primary
        ip: 192.168.50.21
        rtsp_port: 28555
        webrtc_port: 28890
        ice_port: 28190

Also enter the actual broker credentials through the app UI and leave the recording defaults unless you need to change them. Replace the example network addresses in the SD generator command as well.

Doorbell only: set ipc271_cameras: [] and enable the doorbell. Solar only: doorbell_enabled: false, add one camera entry. For the original IPC271 registry use id: primary. For additional solar units use unique stable IDs, addresses and distinct RTSP/WebRTC/ICE ports. Never reuse an ID for a different unit (native request history is device-specific). A second physical IPC271 is not yet verified.

| Protocol | IPB217 | IPC271 primary |
| --- | ---: | ---: |
| Incoming camera TCP AV | 8556 | 8557 (shared per IP) |
| Incoming camera HTTP TCP | 8560 | 8561 (shared per IP) |
| RTSP TCP | 28554 | 28555 |
| WebRTC HTTP TCP | 28889 | 28890 |
| WebRTC ICE UDP | 28189 | 28190 |

Speaker test sends UDP to the camera port 8557. The doorbell viewer's control API is loopback-only on port 29997. No public port-forwarding. App has host networking and media access; it does not need privileged host access. Restrict LAN access with network policy.

## 4. Start and test

Start the bridge and wait for listener startup and MQTT discovery. Install the correctly personalized *integration* SD (not enrollment SD) with power off, preserve any existing private directories/counters and power on. Verify ordinary wake first, sleep, then PIR, then ringing on the IPB217. Check local feeds, audio, battery, separate saved clips and ring snapshot. Leave the IPC271 undisturbed for natural heartbeat; it should update telemetry without deliberately extending wake or starting recording.

Verify the passive paths before using native configuration saves. The IPC271 accepts explicit staged changes only on a fresh PIR wake; its private request attempt markers must not be reset. A new bridge allocates a persisted high request number to reduce collision with legacy IDs; if an attempt is refused, stop and inspect logs rather than retrying. Doorbell awake window includes startup, so the recorded clip can be somewhat shorter. IPC271 records a target duration with a bounded additional native awake margin and validated trimming.

For rollback, stop the new app completely before restarting the original app(s). Old app data stays with the old app; native configuration changes that successfully persisted are not undone by rolling back.

## 5. Dashboards

Choose an example from dashboards/ or run the standard-library Python generator using your actual HA host and configured WebRTC ports:

    python dashboards/make_dashboards.py --host 192.168.50.10 --doorbell 28889 --solar primary:28890 --output my-cameras.yaml

Omit the other device for a standalone dashboard, or repeat --solar ID:PORT for more tabs. Create a new HA dashboard and paste the YAML into its Raw configuration editor; HA does not auto-install these views. Native HA cards only, no HACS.

Fresh discovery uses stable default entity IDs. Already registered MQTT entities retain previous IDs even when the friendly name changes; if you see Entity not found, do not delete devices or rename all entities. Use a temporary Markdown card with the following content to obtain your exact entity IDs and names:

    {% for e in integration_entities('mqtt') | sort %}
    {% if device_attr(e, 'model') in ['IPB217','IPC271'] %}
    - {{ e }} | {{ state_attr(e, 'friendly_name') }}
    {% endif %}
    {% endfor %}

Replace the mismatched IDs in the YAML or pass a JSON mapping file (template ID -> actual ID) with --entity-map to make_dashboards.py. Remove the temporary card afterwards. The maintainer's existing HA registry used older IPC271 entity IDs and needed this mapping. Do not publish a real registry or generated personal dashboard.

If the HA browser uses HTTPS, it may block the plain HTTP WebRTC iframe. Use the local LAN HTTP interface or an appropriately secured same-origin deployment; don't bypass browser security or expose the feed. A sleeping camera has no live stream. Completed video is in HA Media under lsc_doorbell or lsc_ipc271 (additional solar ID suffixes as configured). Ring snapshots are saved locally. Repeated WebRTC no-stream messages while asleep may occur; they do not themselves indicate a recording failure.
