"""Register only our generated YAML panel, without editing user configuration."""
import logging

_LOGGER = logging.getLogger(__name__)
URL_PATH = 'tv-control-center'
FILENAME = 'tv_control_center_dashboard.yaml'
OWNER_KEY = 'tv_control_center_owned_panel'


async def register_panel(hass):
    # These are Home Assistant's Lovelace/frontend APIs. Keep a safe YAML
    # fallback if the frontend is absent or internal APIs change.
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        data = hass.data.get(LOVELACE_DATA)
        if data is None or hass.config.recovery_mode:
            return 'unavailable'
        from homeassistant.components import frontend
        from homeassistant.components.lovelace.dashboard import LovelaceYAML
        dashboards = data.dashboards
        existing = dashboards.get(URL_PATH)
        if existing is not None:
            if existing is hass.data.get(OWNER_KEY):
                await existing.async_load(True)
                return 'registered'
            return 'existing_dashboard'
        if frontend.async_panel_exists(hass, URL_PATH):
            return 'existing_panel'
        config = {
            'filename': FILENAME, 'title': 'TV Control Center',
            'icon': 'mdi:television', 'show_in_sidebar': True,
            'require_admin': True, 'mode': 'yaml',
        }
        panel = LovelaceYAML(hass, URL_PATH, config)
        await panel.async_load(True)
        # Recheck after the await: another component may have registered it.
        if URL_PATH in dashboards or frontend.async_panel_exists(hass, URL_PATH):
            return 'existing_panel'
        dashboards[URL_PATH] = panel
        try:
            frontend.async_register_built_in_panel(
                hass, 'lovelace', frontend_url_path=URL_PATH,
                sidebar_title=config['title'], sidebar_icon=config['icon'],
                require_admin=True, show_in_sidebar=True, config={'mode': 'yaml'},
            )
        except Exception:
            dashboards.pop(URL_PATH, None)
            raise
        hass.data[OWNER_KEY] = panel
        return 'registered'
    except Exception:
        _LOGGER.warning('TV Control Center: automatic dashboard registration unavailable; YAML remains available')
        return 'unavailable'
