# TV Control Center

Alpha 2 RC10 (0.2.0-alpha.2.rc10) — experimental Home Assistant integration.

## HACS
Add `GiorgioRoma/tv-control-center` as a custom Integration repository, download main, and restart Home Assistant. Back up before upgrading. Existing scenario entries remain intact.

## RC10
Select the camera and Samsung TV directly. Automatic mode uses the Home Assistant camera stream source and Samsung config entry host, resolves the address again on every playback and checks the camera TCP port during configuration. It does not store stream URLs or credentials in scenario configuration. Manual advanced mode supports explicit IPv4 TV/NVR addresses and Reolink RTSP channel (1–64). Existing scenarios without a connection mode attempt automatic discovery first and fall back to their saved manual configuration. Edit and save the scenario to choose a mode explicitly. TVs may be off during configuration, so TV network reachability is checked by existing DLNA playback requests, not required at setup.

Requires FFmpeg with libx264. Manual mode requires `/config/.tv_control_center_credentials.json` with `username` and `password`, mode 0600. Automatic mode uses the camera integration's stream URL. Never commit credentials. FFmpeg input URL may be visible to privileged local process inspection. One TV and camera per scenario. `tv_control_center.generate_dashboard` produces Lovelace YAML. Local HA branding is included; HACS icon may differ. Alpha: live HA compatibility and playback need testing.
