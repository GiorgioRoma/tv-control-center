"""Write a dedicated dashboard YAML atomically; never overwrite user dashboards."""
import os
import tempfile
from pathlib import Path
from .dashboard import generate

async def refresh(hass):
    result = await generate(hass)
    path = Path(hass.config.path('tv_control_center_dashboard.yaml'))
    def write():
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix=path.name+'.', delete=False) as handle:
                tmp = Path(handle.name)
                handle.write(result['yaml'])
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    await hass.async_add_executor_job(write)
    return result
