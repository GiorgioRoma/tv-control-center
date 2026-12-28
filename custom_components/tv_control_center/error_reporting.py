"""Bounded local error registry. No outbound network calls."""
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode

VERSION='0.2.0-alpha.2.rc16'
# Stable source build identifier (not a self-referential Git commit).
BUILD='tvcc-rc16-stabilization'
REPOSITORY='https://github.com/GiorgioRoma/tv-control-center'
MAX_GROUPS=100
CODES={
 'TV endpoint busy':('TV_ENDPOINT_BUSY','configuration'),
 'Duplicate TV endpoint':('DUPLICATE_TV_ENDPOINT','configuration'),
 'AVTransport discovery failed':('DLNA_DISCOVERY_FAILED','dlna'),
 'FFmpeg executable unavailable':('FFMPEG_MISSING','streaming'),
 'FFmpeg exited before buffer':('FFMPEG_EXITED','streaming'),
 'TV restoration failed':('TV_RESTORE_FAILED','dlna'),
 'buffer failed':('FFMPEG_BUFFER_TIMEOUT','streaming'),
 'Set URI failed':('DLNA_SET_URI_FAILED','dlna'),
 'TV transport HTTP error':('DLNA_HTTP_ERROR','dlna'),
 'TV playback error':('TV_PLAYBACK_ERROR','dlna'),
 'TV startup timeout':('TV_STARTUP_TIMEOUT','dlna'),
 'FFmpeg exited during playback':('FFMPEG_EXITED','streaming'),
 'Video segment stall':('VIDEO_SEGMENT_STALL','streaming'),
 'TV playback interrupted or unreachable':('TV_PLAYBACK_INTERRUPTED','dlna'),
 'TV Stop not confirmed':('TV_STOP_FAILED','dlna'),
 'Automatic connection unavailable':('AUTO_DISCOVERY_FAILED','discovery'),
 'TV address unavailable':('TV_ADDRESS_UNAVAILABLE','discovery'),
 'NVR RTSP port unreachable':('NVR_UNREACHABLE','network'),
}
TYPES={'TimeoutError':'TIMEOUT','FileNotFoundError':'FILE_MISSING','JSONDecodeError':'INVALID_JSON','KeyError':'MISSING_SETTING','ClientConnectorError':'CONNECTION_FAILED','ConnectionRefusedError':'CONNECTION_FAILED'}
SAFE_METRICS=('buffer_seconds','first_segment_seconds','playing_seconds','stop_http')
CHECKS=('ffmpeg','ffmpeg_capabilities','risoluzione','porta_video','porta_dlna','avtransport','credenziali_manuali')

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def safe_version(value):
    return value if isinstance(value,str) and re.fullmatch(r'[0-9][0-9A-Za-z.\-+]{0,63}',value) else 'unknown'

def classify(exc):
    # Only exact known messages are mapped. Never store arbitrary exception text.
    if type(exc).__name__ in ('StreamError','DiscoveryError'):
        return CODES.get(str(exc),('INTEGRATION_ERROR','internal'))
    return TYPES.get(type(exc).__name__,'UNEXPECTED_ERROR'),'internal'

def safe_frames(exc):
    allowed={'encoder.py','dashboard_panel.py','restore.py','audio.py','multi_tv.py','dlna.py','streaming.py','discovery.py','verification.py','__init__.py','config_flow.py','error_reporting.py'}
    frames=[]
    tb=exc.__traceback__
    while tb:
        code=tb.tb_frame.f_code
        path=code.co_filename.replace('\\','/')
        filename=path.rsplit('/',1)[-1]
        if '/tv_control_center/' in path and filename in allowed:
            frames.append({'file':filename,'line':tb.tb_lineno})
        tb=tb.tb_next
    return frames[-8:]

def numeric_metrics(metrics):
    return {k:v for k,v in (metrics or {}).items() if k in SAFE_METRICS and type(v) in (int,float) and 0<=v<=100000}

def add(groups,code,category,ha_version,metrics=None,frames=None,mode='legacy'):
    version=VERSION
    key=hashlib.sha256(f'{version}:{code}'.encode()).hexdigest()[:16]
    now=stamp()
    item=groups.get(key)
    if item is None:
        item={'id':key,'integration':'tv_control_center','version':version,'build':BUILD,'ha_version':safe_version(ha_version),'code':code,'category':category,'count':0,'first_seen':now}
        groups[key]=item
    item.update(count=item['count']+1,last_seen=now,ha_version=safe_version(ha_version),metrics=numeric_metrics(metrics),frames=frames or [],connection_mode=mode if mode in ('auto','manual','legacy') else 'unknown')
    while len(groups)>MAX_GROUPS:
        del groups[min(groups,key=lambda k:groups[k]['last_seen'])]
    return item

def add_exception(groups,exc,ha_version,metrics=None,mode='legacy'):
    code,category=classify(exc)
    return add(groups,code,category,ha_version,metrics,safe_frames(exc),mode)

def add_verification(groups,report,ha_version,mode):
    checks=report.get('controlli',{})
    failures=[key for key in CHECKS if checks.get(key) is False]
    # An offline TV may simply be off; only record actual failed checks.
    if report.get('esito')=='errore' and not failures:
        failures=['internal']
    for key in failures:
        add(groups,'CHECK_'+key.upper(),'verification',ha_version,mode=mode)

def export(groups):
    return sorted(groups.values(),key=lambda x:x['last_seen'],reverse=True)

def issue_link(item):
    title=f"[{item['version']}] {item['code']}"
    body='## Diagnostica anonimizzata\n\n'+json.dumps(item,ensure_ascii=True,indent=2)+'\n\n## Descrizione e riproduzione\n\nDescrivere il problema senza dati personali.'
    return REPOSITORY+'/issues/new?'+urlencode({'title':title,'body':body})

def report(groups,error_id=None):
    rows=export(groups)
    selected=groups.get(error_id) if error_id else (rows[0] if rows else None)
    if error_id and selected is None: raise ValueError('Errore non trovato')
    return {'version':VERSION,'build':BUILD,'errors':rows,'json':json.dumps(rows,ensure_ascii=True,indent=2),'txt':'\n'.join(f"{r['version']} | {r['code']} | {r['count']} | {r['first_seen']} | {r['last_seen']}" for r in rows),'issue_url':issue_link(selected) if selected else None}
