# TV Control Center

Experimental Home Assistant integration (Alpha 2 RC8).

## HACS
Add this repository as a custom repository, category Integration, download and restart Home Assistant. Existing scenarios retain their entry IDs. Back up before upgrading.

Requires FFmpeg with libx264 and a compatible Samsung DLNA TV and Reolink NVR. Existing installations retain `/config/.tv_control_center_credentials.json`. For new installations create that file privately with JSON keys `username` and `password`, permissions 0600. Never commit credentials.

Configure one camera and TV per scenario. The dashboard generation action `tv_control_center.generate_dashboard` returns YAML for manual Lovelace setup; HACS does not run the Mac installer.

Alpha software: playback startup and restoration require real-device testing. Integration icon in the HA integration list requires separate branding support.
