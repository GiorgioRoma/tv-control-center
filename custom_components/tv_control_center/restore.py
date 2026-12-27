"""Best-effort DLNA restoration; never persist or log media URI/metadata."""
import asyncio
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit
import aiohttp

async def _fields(soap, action):
    status, body = await soap(action)
    if status != 200:
        return {}
    return {x.tag.split('}')[-1]: x.text for x in ET.fromstring(body).iter()}

async def snapshot_transport(soap):
    try:
        media = await _fields(soap, 'GetMediaInfo')
        transport = await _fields(soap, 'GetTransportInfo')
        uri = media.get('CurrentURI') or ''
        state = transport.get('CurrentTransportState')
        if urlsplit(uri).scheme not in ('http', 'https', 'rtsp') or state not in ('PLAYING', 'PAUSED_PLAYBACK', 'STOPPED'):
            return None
        return uri, media.get('CurrentURIMetaData') or '', state
    except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError):
        return None

async def restore_transport(soap, previous):
    if previous is None:
        return 'unsupported'
    uri, metadata, state = previous
    try:
        status, _ = await soap('SetAVTransportURI', {'CurrentURI': uri, 'CurrentURIMetaData': metadata})
        if status != 200:
            return 'failed'
        if state in ('PLAYING', 'PAUSED_PLAYBACK'):
            status, _ = await soap('Play', {'Speed': 1})
            if status != 200:
                return 'failed'
            if state == 'PAUSED_PLAYBACK':
                status, _ = await soap('Pause')
                if status != 200:
                    return 'failed'
        return 'restored'
    except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError):
        return 'failed'
