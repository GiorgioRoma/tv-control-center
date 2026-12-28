# TV Control Center

Alpha 2 RC16 (0.2.0-alpha.2.rc16) — experimental Home Assistant integration.

## HACS
Add `GiorgioRoma/tv-control-center` as a custom Integration repository, download main, and restart Home Assistant. Back up before upgrading. Existing scenario entries remain intact.

## RC13
Select the camera and Samsung TV directly. Automatic mode uses the Home Assistant camera stream source and Samsung config entry host, resolves the address again on every playback and checks the camera TCP port during configuration. It does not store stream URLs or credentials in scenario configuration. Manual advanced mode supports explicit IPv4 TV/NVR addresses and Reolink RTSP channel (1–64). Existing scenarios without a connection mode attempt automatic discovery first and fall back to their saved manual configuration. Edit and save the scenario to choose a mode explicitly. TVs may be off during configuration, so TV network reachability is checked by existing DLNA playback requests, not required at setup.

Requires FFmpeg with libx264. Manual mode requires `/config/.tv_control_center_credentials.json` with `username` and `password`, mode 0600. Automatic mode uses the camera integration's stream URL. Never commit credentials. FFmpeg input URL may be visible to privileged local process inspection. One camera and up to three TVs per scenario. `tv_control_center.generate_dashboard` produces Lovelace YAML. Local HA branding is included; HACS icon may differ. Alpha: live HA compatibility and playback need testing.

## Connection diagnostics
Use the scenario button Verifica configurazione or the response action `tv_control_center.verify_configuration`. Read-only checks cover FFmpeg presence, endpoint resolution, TCP connectivity and Samsung-compatible AVTransport GetTransportInfo. No playback command is sent. The verification sensor shows the detected host and timings locally. Downloadable HA diagnostics omit network addresses, identifiers and credentials. TCP connectivity is not proof of video decoding. Automatic TV discovery uses available host/IP fields in the selected media player configuration; other DLNA devices are experimental. Real-device tests are required.

## Local error reporting (ER1–ER7)
Errors are grouped by exact integration version and stable error code, with a maximum of 100 distinct groups per scenario. Unknown exception text, URLs, credentials, device names, network addresses and frame locals are never recorded by the registry. Only known internal file names and line numbers are retained. The registry persists in HA storage. Download HA diagnostics for JSON, or call `tv_control_center.export_errors` with `entry_id` and optional `error_id` for JSON, TXT and a prefilled GitHub issue link. The generated dashboard lists recent groups and links the latest error. No cloud gateway, telemetry, token or automatic issue submission. The user must review and submit using GitHub. Source build ID plus version identify the release; the corresponding commit is documented in Git history. Earlier errors are not reconstructed. HA runtime tests remain required.

## RC13 multi-brand foundation
SSDP MediaRenderer discovery and dynamic AVTransport v1/v2 control URL resolution, restricted to the selected TV IPv4 address. Samsung retains its legacy endpoint fallback. The verification sensor reports detected manufacturer/model and transport details locally. A reachable AVTransport service does not guarantee MPEG-TS decoding or restoration. No LG/Android/Cast native driver yet. Real device tests required. No cloud service.

## RC14: multiple TVs
Select up to three TVs in a scenario. Existing single-TV entries retain their IDs and work without editing. Each active TV has its own FFmpeg/DLNA session and independent result; a failure does not cancel other TVs. Off/unavailable/unknown/standby TVs are skipped. Duplicate resolved IPs are rejected. Manual mode accepts comma-separated TV IPv4 addresses in the displayed order and a common NVR/channel. Scenario statistics count one event; partial failure counts as failed and timing metrics report the maximum across TVs. Stop cancels all sessions. The existing global no-overlap guard remains. Automatic verification reports each TV separately. Hardware load increases with the number of TVs; shared encoding is not implemented. Test on real TVs before production use.

## RC15: camera audio
Audio is enabled by default, including existing scenarios. Toggle Audio telecamera in scenario options to restore the previous video-only behavior. FFmpeg optionally maps the first audio track, encodes AAC-LC stereo at 48 kHz / 96 kbps and multiplexes audio with H.264 in MPEG-TS. A source without audio remains video-only. The same setting applies to all TVs in the scenario. Camera microphone and source audio must be enabled. Actual TV decoder compatibility and A/V sync require device testing. No two-way audio or microphone capture from the TV. Multi-camera selection is deferred to a future release.


## RC16: stabilization

- Dashboard YAML is generated with real registered entity IDs and correctly formatted error Markdown. Updates are serialized and written atomically. The integration owns only `tv_control_center_dashboard.yaml`; it never rewrites users’ Lovelace configuration. It registers an administrator-only sidebar panel automatically when Lovelace is available, without replacing an existing panel. If automatic registration is unavailable, merge this dashboard entry into your existing `lovelace: dashboards:` configuration and restart Home Assistant:

  ```yaml
  lovelace:
    dashboards:
      tv-control-center:
        mode: yaml
        title: TV Control Center
        icon: mdi:television
        show_in_sidebar: true
        require_admin: true
        filename: tv_control_center_dashboard.yaml
  ```

- Separate scenarios can run simultaneously on distinct resolved TV addresses. An address already reserved by another session is rejected with a stable diagnostic code; reservations are released only after session cleanup. TVs that use the identical stream URL and audio setting now share one reference-counted FFmpeg encoder. Each TV retains its independent HTTP/DLNA session, playback duration, cancellation and restoration. Different stream URLs or audio settings use separate workers. Encoder failure affects all its viewers; stopping one viewer does not stop the others. Size your HA host accordingly.
- A supported AVTransport URL and transport state are captured before changing playback. After cleanup, restoration of playing, paused or stopped DLNA media is best-effort, without recording the previous URL or metadata. HDMI, tuner, apps, exact playback position and proprietary source restoration are not guaranteed. If the reported media URI changes during the session, cleanup avoids stopping or restoring over that source.
- Diagnostic checks include FFmpeg H.264 and (if enabled) AAC encoders. Errors are classified using stable codes rather than raw exception text. Manual duration/channel inputs are range checked.
- The release workflow requires runtime tests against the minimum HA version declared in HACS, Hassfest and HACS integration validation. The HACS Brands check is excluded because this is a custom repository, not a registered HA Brands integration. Real TVs are still required to validate A/V decoding, synchronization and source restoration; automated tests do not establish device compatibility.
