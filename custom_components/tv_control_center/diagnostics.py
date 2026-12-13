"""Home Assistant downloadable diagnostics; strict allowlist, no network addresses."""
from . import DOMAIN
from .error_reporting import VERSION,export
from .multi_tv import targets

async def async_get_config_entry_diagnostics(hass,config_entry):
    runtime=hass.data.get(DOMAIN,{}).get(config_entry.entry_id,{})
    report=runtime.get('verification') or {}
    config={**config_entry.data,**config_entry.options}
    return {'version':VERSION,'errors':export(runtime.get('errors',{})),'scenario':{'audio_enabled':config.get('audio_enabled',True),'numero_tv':len(targets(config)),'duration':config.get('duration'),'enabled':config.get('enabled'),'connection_mode':config.get('connection_mode','legacy')},'verification':{'esito':report.get('esito'),'controlli':report.get('controlli',{}),'dettagli':{k:v for k,v in report.get('dettagli',{}).items() if k in ('modalita','protocollo_video','latenza_tcp_video_ms','latenza_tcp_tv_ms','durata_verifica_ms','stato_dlna')}},'tv_results':[{'status':x.get('status'),'metrics':{k:v for k,v in x.get('metrics',{}).items() if k in ('buffer_seconds','first_segment_seconds','playing_seconds','stop_http') and type(v) in (int,float)}} for x in runtime.get('tv_results',{}).values()],'statistics':{k:v for k,v in runtime.get('stats',{}).items() if k in ('attempts','completed','failed','stopped','skipped','buffer_seconds','first_segment_seconds','playing_seconds','session_seconds','stop_http')}}
