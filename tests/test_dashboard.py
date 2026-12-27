"""Dashboard generation and atomic replacement regression tests."""
import asyncio
import importlib
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
package=types.ModuleType('tvcc_dashboard_test')
package.__path__=[str(ROOT/'custom_components'/'tv_control_center')]
sys.modules[package.__name__]=package
# Only substitute the registry import if HA is absent locally.
try:
    from homeassistant.helpers import entity_registry
except ModuleNotFoundError:
    helpers=types.ModuleType('homeassistant.helpers')
    ha=types.ModuleType('homeassistant')
    helpers.entity_registry=types.SimpleNamespace()
    with patch.dict(sys.modules, {'homeassistant':ha,'homeassistant.helpers':helpers}):
        dashboard=importlib.import_module('tvcc_dashboard_test.dashboard')
        auto=importlib.import_module('tvcc_dashboard_test.dashboard_auto')
else:
    dashboard=importlib.import_module('tvcc_dashboard_test.dashboard')
    auto=importlib.import_module('tvcc_dashboard_test.dashboard_auto')


class Dashboard(unittest.IsolatedAsyncioTestCase):
    def test_registered_entities_and_markdown(self):
        def lookup(domain, uid):
            return domain+'.'+uid if not uid.endswith('_verify') else None
        result, missing=dashboard.build_dashboard({'entry':{'name':'Ingresso'}},lookup)
        cards=result['views'][0]['cards'][0]['cards']
        markdown=next(c['content'] for c in cards if c.get('title')=='Segnalazioni locali')
        self.assertIn('\n- **',markdown)
        self.assertNotIn('\\n',markdown)
        self.assertIn('entry_verify',missing)
        self.assertIn('button.entry_start',cards[1]['entities'])

    async def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            configuration=directory/'configuration.yaml'
            configuration.write_text('user content')
            hass=types.SimpleNamespace(data={},config=types.SimpleNamespace(path=lambda name:str(directory/name)),
                                       async_add_executor_job=lambda fn:asyncio.create_task(asyncio.to_thread(fn)))
            async def generate(_):
                return {'yaml':'title: TV Control Center\n','scenarios':1,'missing_entities':[]}
            with patch.object(auto,'generate',generate):
                await asyncio.gather(auto.refresh(hass),auto.refresh(hass))
            self.assertEqual((directory/'tv_control_center_dashboard.yaml').read_text(),'title: TV Control Center\n')
            self.assertEqual(configuration.read_text(),'user content')
            self.assertEqual(len(list(directory.iterdir())),2)
