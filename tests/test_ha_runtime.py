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
