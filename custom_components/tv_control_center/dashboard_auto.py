"""Write a dedicated dashboard YAML atomically; never overwrite user dashboards."""
import os
from pathlib import Path
from .dashboard import generate

async def refresh(hass):
    result = await generate(hass)
    path = Path(hass.config.path('tv_control_center_dashboard.yaml'))
    def write():
        tmp = path.with_suffix('.yaml.tmp')
        tmp.write_text(result['yaml'], encoding='utf-8')
        os.replace(tmp, path)
    await hass.async_add_executor_job(write)
    return result
