"""Read-only scenario checks. Never return credentials or full stream URLs."""
import asyncio
import json
import pathlib
import shutil
import time
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import aiohttp
from .discovery import resolve, reachable
from .dlna import discover, DLNAError
from .ffmpeg_check import capabilities

SERVICE='urn:schemas-upnp-org:service:AVTransport:1'

async def verify(hass, config):
    result={'esito':'errore','controlli':{},'dettagli':{}}
    checks=result['controlli']; details=result['dettagli']
    start=time.monotonic()
    tv=hass.states.get(config['tv'])
    details['stato_tv']=tv.state if tv else 'assente'
    executable=await hass.async_add_executor_job(shutil.which,'ffmpeg')
    checks['ffmpeg']=bool(executable)
    if executable:
        checks['ffmpeg_capabilities']=await hass.async_add_executor_job(capabilities,executable,config.get('audio_enabled',True))
    try:
        resolved=await resolve(hass,config)
    except Exception:
        checks['risoluzione']=False
        details['messaggio']='Impossibile risolvere la connessione. Verificare le entità o usare la modalità manuale.'
        return result
    checks['risoluzione']=True
    details['ip_tv']=resolved['tv_ip']
    if '_stream_source' in resolved:
        url=resolved['_stream_source']
        parsed=urlsplit(url)
        details['modalita']='automatica'
        details['protocollo_video']=parsed.scheme
        port=parsed.port or {'rtsp':554,'rtsps':322,'rtmp':1935,'rtmps':443,'http':80,'https':443}[parsed.scheme]
        # Host only: no URL, query, userinfo or arbitrary path.
        details['host_video']=parsed.hostname
    else:
        details['modalita']='manuale'
        details['host_video']=resolved['nvr_ip']
        details['canale_nvr']=resolved['channel']
        details['protocollo_video']='rtsp'
        port=554
        try:
            def credentials():
                data=json.loads(pathlib.Path(hass.config.path('.tv_control_center_credentials.json')).read_text())
                return bool(data.get('username') and data.get('password'))
            checks['credenziali_manuali']=await hass.async_add_executor_job(credentials)
        except Exception:
            checks['credenziali_manuali']=False
    async def camera():
        t=time.monotonic()
        checks['porta_video']=await reachable(details['host_video'],port)
        details['latenza_tcp_video_ms']=round((time.monotonic()-t)*1000)
    async def television():
        t=time.monotonic()
        try: endpoint=await discover(resolved['tv_ip'],resolved.get('_samsung',False))
        except DLNAError:
            checks['porta_dlna']=False; checks['avtransport']=False
            return
        details['marca_tv']=endpoint.manufacturer or resolved.get('_manufacturer','')
        details['modello_tv']=endpoint.model or resolved.get('_model','')
        details['endpoint_rilevato']=endpoint.discovered
        details['motore']='dlna'
        details['porta_avtransport']=urlsplit(endpoint.url).port or 80
        checks['porta_dlna']=await reachable(resolved['tv_ip'],details['porta_avtransport'])
        details['latenza_tcp_tv_ms']=round((time.monotonic()-t)*1000)
        if not checks['porta_dlna']:
            checks['avtransport']=False
            return
        body=f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:GetTransportInfo xmlns:u="{endpoint.service}"><InstanceID>0</InstanceID></u:GetTransportInfo></s:Body></s:Envelope>'
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as session:
                async with session.post(endpoint.url,data=body,headers={'Content-Type':'text/xml; charset=utf-8','SOAPAction':f'"{endpoint.service}#GetTransportInfo"'},allow_redirects=False) as response:
                    data=await response.content.read(65536)
                    fields={x.tag.split('}')[-1]:x.text for x in ET.fromstring(data).iter()}
                    state=fields.get('CurrentTransportState')
                    checks['avtransport']=response.status==200 and state in ('STOPPED','PLAYING','TRANSITIONING','PAUSED_PLAYBACK','NO_MEDIA_PRESENT','RECORDING','PAUSED_RECORDING')
                    if checks['avtransport']: details['stato_dlna']=state
        except (aiohttp.ClientError,asyncio.TimeoutError,ET.ParseError,ValueError):
            checks['avtransport']=False
    await asyncio.gather(camera(),television())
    details['durata_verifica_ms']=round((time.monotonic()-start)*1000)
    result['esito']='ok' if all(checks.values()) else 'attenzione'
    details['messaggio']='Controlli preliminari completati. La decodifica video e il ripristino TV richiedono un test streaming.' if result['esito']=='ok' else 'Uno o più controlli non riusciti. Se la TV è spenta, ripetere a televisore acceso.'
    return result
