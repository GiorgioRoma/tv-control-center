import asyncio, tempfile, pathlib, socket, html, urllib.parse, secrets, time
import logging
_LOGGER = logging.getLogger(__name__)
import aiohttp
from aiohttp import web
import xml.etree.ElementTree as ET
from .dlna import discover, DLNAError
from .audio import audio_args
from .restore import snapshot_transport, restore_transport
class StreamError(RuntimeError):
    pass

SERVICE='urn:schemas-upnp-org:service:AVTransport:1'
async def play(d,credentials,metrics=None):
    if metrics is None: metrics={}
    t0=time.monotonic(); tv=d['tv_ip']; duration=d['duration']
    try: endpoint=await discover(tv,d.get('_samsung',False))
    except DLNAError: raise StreamError('AVTransport discovery failed') from None
    service=endpoint.service
    # Validate numeric LAN addresses before constructing URLs.
    socket.inet_aton(tv)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.connect((tv,urllib.parse.urlsplit(endpoint.url).port or 80)); ip=s.getsockname()[0]
    source=d.get('_stream_source')
    if not source:
        nvr=d['nvr_ip']; socket.inet_aton(nvr)
        u=urllib.parse.quote(credentials['username'],safe=''); p=urllib.parse.quote(credentials['password'],safe='')
        source=f'rtsp://{u}:{p}@{nvr}:554/h264Preview_{d["channel"]:02d}_sub'
    input_args=['-rtsp_transport','tcp'] if urllib.parse.urlsplit(source).scheme in ('rtsp','rtsps') else []
    with tempfile.TemporaryDirectory(prefix='tvcc-') as tmp:
        folder=pathlib.Path(tmp); proc=None; runner=None; started=False
        token=secrets.token_urlsafe(24)
        def segments(): return sorted(folder.glob('segment_*.ts'))
        async def stream(request):
            if request.remote!=tv: raise web.HTTPForbidden()
            response=web.StreamResponse(headers={'Content-Type':'video/mpeg','transferMode.dlna.org':'Streaming','Connection':'close'})
            response.force_close(); await response.prepare(request)
            if request.method=='HEAD': return response
            cursor=-1; first=True
            try:
                while proc.returncode is None:
                    files=await asyncio.to_thread(segments)
                    if cursor<0 and files: files=files[-3:]
                    for f in files:
                        num=int(f.stem.split('_')[-1])
                        if num<=cursor: continue
                        if cursor>=0 and num!=cursor+1: return response
                        try: data=await asyncio.to_thread(f.read_bytes)
                        except FileNotFoundError: return response
                        await asyncio.wait_for(response.write(data),10); cursor=num
                        if first:
                            if metrics.get("first_segment_seconds") is None: metrics["first_segment_seconds"]=round(time.monotonic()-t0,2)
                            _LOGGER.info("TVCC first segment sent after %.2fs",time.monotonic()-t0); first=False
                    await asyncio.sleep(.05)
            except (OSError,asyncio.TimeoutError): pass
            return response
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
            previous=None
            async def soap(action,params=None):
                params=params or {}
                args='<InstanceID>0</InstanceID>'+''.join(f'<{k}>{html.escape(str(v))}</{k}>' for k,v in params.items())
                body=f'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:{action} xmlns:u="{service}">{args}</u:{action}></s:Body></s:Envelope>'
                async with session.post(endpoint.url,data=body,allow_redirects=False,headers={'Content-Type':'text/xml; charset="utf-8"','SOAPAction':f'"{service}#{action}"'}) as r:
                    body=await r.content.read(262145)
                    if len(body)>262144: raise ValueError('DLNA response too large')
                    return r.status,body
            try:
                proc=await asyncio.create_subprocess_exec('ffmpeg','-nostdin','-loglevel','error',*input_args,'-i',source,'-map','0:v:0',*audio_args(d.get('audio_enabled',True)),'-c:v','libx264','-threads','2','-preset','ultrafast','-tune','zerolatency','-profile:v','main','-pix_fmt','yuv420p','-r','24','-g','8','-keyint_min','8','-sc_threshold','0','-bf','0','-x264-params','repeat-headers=1:open-gop=0','-f','hls','-hls_time','0.333333','-hls_list_size','24','-hls_delete_threshold','16','-hls_flags','delete_segments+independent_segments+temp_file','-hls_segment_filename',str(folder/'segment_%08d.ts'),str(folder/'live.m3u8'),stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                deadline=time.monotonic()+25
                while len(await asyncio.to_thread(segments))<6:
                    if proc.returncode is not None: raise StreamError('FFmpeg exited before buffer')
                    if time.monotonic()>deadline: raise StreamError('buffer failed')
                    await asyncio.sleep(.1)
                metrics["buffer_seconds"]=round(time.monotonic()-t0,2)
                _LOGGER.info("TVCC buffer ready after %.2fs",time.monotonic()-t0)
                app=web.Application(); app.router.add_get('/'+token+'/live.ts',stream)
                runner=web.AppRunner(app,access_log=None,shutdown_timeout=2); await runner.setup()
                site=web.TCPSite(runner,ip,0); await site.start(); port=runner.addresses[0][1]
                url=f'http://{ip}:{port}/{token}/live.ts'
                didl=f'<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/"><item id="1" parentID="0" restricted="1"><dc:title>TV Control Center</dc:title><upnp:class>object.item.videoItem</upnp:class><res protocolInfo="http-get:*:video/mpeg:*">{url}</res></item></DIDL-Lite>'
                previous=await snapshot_transport(soap)
                started=True  # A timed-out request may still have reached the TV.
                status,_=await soap('SetAVTransportURI',{'CurrentURI':url,'CurrentURIMetaData':didl})
                if status!=200: raise StreamError('Set URI failed')
                _LOGGER.info("TVCC URI accepted after %.2fs",time.monotonic()-t0)
                started=True; deadline=time.monotonic()+30; plays=0; last=0; playing=False
                while time.monotonic()<deadline:
                    status,body=await soap('GetTransportInfo')
                    if status!=200: raise StreamError('TV transport HTTP error')
                    root=ET.fromstring(body)
                    fields={x.tag.split('}')[-1]:x.text for x in root.iter()}; state=fields.get('CurrentTransportState')
                    if fields.get('CurrentTransportStatus')=='ERROR_OCCURRED': raise StreamError('TV playback error')
                    if state=='PLAYING': playing=True; break
                    if state in ('STOPPED','PAUSED_PLAYBACK') and plays<2 and time.monotonic()-last>2:
                        await asyncio.sleep(1)
                        play_status,_=await soap('Play',{'Speed':1})
                        if play_status!=200: raise StreamError('TV transport HTTP error')
                        plays+=1; last=time.monotonic()
                    await asyncio.sleep(.3)
                if not playing: raise StreamError('TV startup timeout')
                metrics["playing_seconds"]=round(time.monotonic()-t0,2)
                _LOGGER.info("TVCC PLAYING after %.2fs; requested duration %ss",time.monotonic()-t0,duration)
                end=time.monotonic()+duration
                last_segment=None; last_progress=time.monotonic(); failures=0
                while time.monotonic()<end:
                    await asyncio.sleep(min(1,max(0,end-time.monotonic())))
                    if proc.returncode is not None: raise StreamError('FFmpeg exited during playback')
                    files=await asyncio.to_thread(segments)
                    newest=files[-1].name if files else None
                    if newest!=last_segment:
                        last_segment=newest; last_progress=time.monotonic()
                    if time.monotonic()-last_progress>8: raise StreamError('Video segment stall')
                    if time.monotonic()>=end: break
                    try:
                        status,body=await soap('GetTransportInfo')
                        if status!=200: raise ValueError('HTTP')
                        fields={x.tag.split('}')[-1]:x.text for x in ET.fromstring(body).iter()}
                        if fields.get('CurrentTransportStatus')=='ERROR_OCCURRED': raise StreamError('TV playback error')
                        if fields.get('CurrentTransportState')!='PLAYING': failures+=1
                        else: failures=0
                    except (aiohttp.ClientError,asyncio.TimeoutError,ET.ParseError,ValueError): failures+=1
                    if failures>=3: raise StreamError('TV playback interrupted or unreachable')
            except FileNotFoundError:
                raise StreamError('FFmpeg executable unavailable') from None
            finally:
                async def cleanup():
                    try:
                        if started:
                            for attempt in range(2):
                                try:
                                    # Never interrupt a source the user selected during our session.
                                    media_status,media_body=await soap('GetMediaInfo')
                                    if media_status==200:
                                        current=ET.fromstring(media_body)
                                        fields={x.tag.split('}')[-1]:x.text for x in current.iter()}
                                        if fields.get('CurrentURI') and fields['CurrentURI']!=url:
                                            metrics['stop_status']='source_changed'
                                            metrics['restore_status']='source_changed'
                                            break
                                    status,_=await soap('Stop')
                                    metrics['stop_http']=status
                                    if status==200:
                                        metrics['stop_status']='stopped'
                                        break
                                except (aiohttp.ClientError,asyncio.TimeoutError,ET.ParseError,ValueError): pass
                                if attempt==0: await asyncio.sleep(.5)
                            if metrics.get('stop_status')=='stopped':
                                metrics['restore_status']=await restore_transport(soap,previous)
                            elif metrics.get('stop_status')!='source_changed':
                                metrics['stop_status']='failed'
                    finally:
                        try:
                            if proc and proc.returncode is None:
                                try: proc.terminate()
                                except ProcessLookupError: pass
                                try: await asyncio.wait_for(proc.wait(),3)
                                except asyncio.TimeoutError:
                                    try: proc.kill()
                                    except ProcessLookupError: pass
                                    await asyncio.wait_for(proc.wait(),3)
                        finally:
                            if runner: await runner.cleanup()
                cleanup_task=asyncio.create_task(cleanup())
                try: await asyncio.shield(cleanup_task)
                except asyncio.CancelledError:
                    await cleanup_task
                    raise
            if metrics.get('restore_status')=='failed':
                raise StreamError('TV restoration failed')
            if started and metrics.get('stop_status')=='failed':
                raise StreamError('TV Stop not confirmed')
