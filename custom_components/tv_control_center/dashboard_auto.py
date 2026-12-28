"""Write a dedicated dashboard YAML atomically; never overwrite user dashboards."""
import asyncio
import os
import tempfile
from pathlib import Path
from .dashboard import generate
from .dashboard_panel import register_panel, FILENAME

async def refresh(hass):
    lock = hass.data.setdefault("tv_control_center_dashboard_lock", asyncio.Lock())
    async with lock:
        return await _refresh(hass)

async def _refresh(hass):
    result = await generate(hass)
    path = Path(hass.config.path(FILENAME))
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
    job = asyncio.ensure_future(hass.async_add_executor_job(write))
    try:
        await asyncio.shield(job)
    except asyncio.CancelledError:
        await job
        raise
    result["sidebar_status"] = await register_panel(hass)
    return result
