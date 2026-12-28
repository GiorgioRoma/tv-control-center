"""Lifecycle smoke test using the real Home Assistant runtime (CI)."""
import asyncio
import importlib.util
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

HAS_HA=importlib.util.find_spec('homeassistant') is not None


@unittest.skipUnless(HAS_HA,'Home Assistant runtime not installed')
class HomeAssistantRuntime(unittest.IsolatedAsyncioTestCase):
    async def test_setup_services_and_dashboard(self):
        from homeassistant.core import HomeAssistant
        from custom_components.tv_control_center import DOMAIN, async_setup
        with tempfile.TemporaryDirectory() as tmp:
            hass=HomeAssistant(tmp)
            with patch('custom_components.tv_control_center.refresh',new_callable=AsyncMock) as refresh:
                refresh.return_value={'yaml':'title: test','scenarios':0,'missing_entities':[]}
                self.assertTrue(await async_setup(hass,{}))
                for service in ('test','generate_dashboard','verify_configuration','export_errors'):
                    self.assertTrue(hass.services.has_service(DOMAIN,service))
                response=await hass.services.async_call(DOMAIN,'generate_dashboard',{},blocking=True,return_response=True)
                self.assertEqual(response['scenarios'],0)
                await hass.async_stop(force=True)

    async def test_generated_lovelace_panel_collision_and_refresh(self):
        from pathlib import Path
        from types import SimpleNamespace
        from homeassistant.core import HomeAssistant
        from homeassistant.components import frontend
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        from custom_components.tv_control_center.dashboard_panel import register_panel, URL_PATH, FILENAME
        with tempfile.TemporaryDirectory() as tmp:
            hass=HomeAssistant(tmp)
            Path(tmp,FILENAME).write_text('title: TV Control Center\nviews: []\n')
            dashboards={}
            hass.data[LOVELACE_DATA]=SimpleNamespace(dashboards=dashboards)
            existing=object()
            dashboards[URL_PATH]=existing
            self.assertEqual(await register_panel(hass),'existing_dashboard')
            self.assertIs(dashboards[URL_PATH],existing)
            del dashboards[URL_PATH]
            with patch.object(frontend,'async_panel_exists',return_value=False), patch.object(frontend,'async_register_built_in_panel') as register:
                self.assertEqual(await register_panel(hass),'registered')
                own=dashboards[URL_PATH]
                self.assertTrue(register.call_args.kwargs['require_admin'])
                self.assertEqual(await register_panel(hass),'registered')
                self.assertIs(dashboards[URL_PATH],own)
                self.assertEqual(register.call_count,1)
                self.assertEqual((await own.async_load(True))['title'],'TV Control Center')
            await hass.async_stop(force=True)
