import asyncio, logging, json, pathlib, time
from homeassistant.helpers.storage import Store
from .statistics import defaults, now, record
import voluptuous as vol
from homeassistant.core import callback, SupportsResponse
from .dashboard_auto import refresh
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.dispatcher import async_dispatcher_send
from .streaming import play, StreamError
from .discovery import resolve, DiscoveryError
from .verification import verify
from .multi_tv import targets,target_config,summarize,aggregate_metrics,OFF_STATES,MAX_TVS
from .error_reporting import add_exception, add_verification, report
from homeassistant.const import __version__ as HA_VERSION
DOMAIN='tv_control_center'
PLATFORMS=['sensor','binary_sensor','button','switch']
_LOGGER=logging.getLogger(__name__)
async def async_setup(hass,config):
    hass.data.setdefault(DOMAIN,{})
    async def test(call):
        r=hass.data[DOMAIN].get(call.data['entry_id'])
        if r: r['start']()
    hass.services.async_register(DOMAIN,'test',test,schema=vol.Schema({vol.Required('entry_id'):str}))
    async def verify_service(call):
        from homeassistant.exceptions import HomeAssistantError
        runtime=hass.data[DOMAIN].get(call.data['entry_id'])
        if runtime is None: raise HomeAssistantError('Scenario non trovato')
        return await runtime['verify']()
    hass.services.async_register(DOMAIN,'verify_configuration',verify_service,schema=vol.Schema({vol.Required('entry_id'):str}),supports_response=SupportsResponse.ONLY)
    async def error_report(call):
        from homeassistant.exceptions import HomeAssistantError
        runtime=hass.data[DOMAIN].get(call.data['entry_id'])
        if runtime is None: raise HomeAssistantError('Scenario non trovato')
        try: return report(runtime['errors'],call.data.get('error_id'))
        except ValueError: raise HomeAssistantError('Errore non trovato') from None
    hass.services.async_register(DOMAIN,'export_errors',error_report,schema=vol.Schema({vol.Required('entry_id'):str,vol.Optional('error_id'):str}),supports_response=SupportsResponse.ONLY)
    async def dashboard(call):
        return await refresh(hass)
    hass.services.async_register(DOMAIN,'generate_dashboard',dashboard,schema=vol.Schema({}),supports_response=SupportsResponse.ONLY)
    async def initial(event):
        await refresh(hass)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, initial)
    return True
async def async_setup_entry(hass,entry):
    d={**entry.data,**entry.options}; runtime={'id':entry.entry_id,'task':None,'config':d,'status':'idle','error':None}
    store=Store(hass,1,f'{DOMAIN}.{entry.entry_id}.statistics')
    stats=defaults()
    saved=await store.async_load()
    if isinstance(saved,dict): stats.update({k:v for k,v in saved.items() if k in stats})
    runtime['stats']=stats
    runtime['tv_results']={}
    selected=targets(d)[:MAX_TVS]
    error_store=Store(hass,1,f'{DOMAIN}.{entry.entry_id}.errors')
    errors=await error_store.async_load()
    runtime['errors']=errors if isinstance(errors,dict) else {}
    runtime['error_store']=error_store
    def persist_errors():
        error_store.async_delay_save(lambda:dict(runtime['errors']),1)
    signal=f'{DOMAIN}_{entry.entry_id}'
    @callback
    def notify(): async_dispatcher_send(hass,signal)
    verification_lock=asyncio.Lock()
    async def verify_scenario():
        async with verification_lock:
            runtime['verification']={'esito':'in corso','controlli':{},'dettagli':{}}; notify()
            try:
                async def check(tv):
                    try: return await asyncio.wait_for(verify(hass,target_config(d,tv)),30)
                    except Exception: return {'esito':'errore','controlli':{},'dettagli':{'messaggio':'Verifica non completata'}}
                reports=dict(zip(selected,await asyncio.gather(*(check(tv) for tv in selected))))
                if len(reports)==1: runtime['verification']=next(iter(reports.values()))
                else:
                    runtime['verification']={'esito':'ok' if reports and all(r['esito']=='ok' for r in reports.values()) else 'attenzione','controlli':{},'dettagli':{'numero_tv':len(reports)},'tv':reports}
            except Exception:
                runtime['verification']={'esito':'errore','controlli':{},'dettagli':{'messaggio':'Verifica non completata'}}
            finally: notify()
            try:
                for item in runtime['verification'].get('tv',{'single':runtime['verification']}).values():
                    add_verification(runtime['errors'],item,HA_VERSION,d.get('connection_mode','legacy'))
                persist_errors()
            except Exception: _LOGGER.warning('Error registry update failed')
            notify()
            return runtime['verification']
    runtime['verify']=verify_scenario
    async def run():
        t0=time.monotonic()
        results={tv:{'status':'starting','metrics':{}} for tv in selected}
        runtime['tv_results']=results
        claimed=set()
        async def run_tv(tv):
            item=results[tv]
            metrics=item['metrics']
            try:
                state=hass.states.get(tv)
                if not state or state.state in OFF_STATES:
                    item['status']='skipped'; return
                resolved=await resolve(hass,target_config(d,tv))
                if resolved['tv_ip'] in claimed:
                    raise StreamError('Duplicate TV endpoint')
                claimed.add(resolved['tv_ip'])
                credentials={}
                if '_stream_source' not in resolved:
                    credentials=await hass.async_add_executor_job(lambda:json.loads(pathlib.Path(hass.config.path('.tv_control_center_credentials.json')).read_text()))
                await asyncio.wait_for(play(resolved,credentials,metrics),timeout=float(d['duration'])+90)
                item['status']='completed'
            except asyncio.CancelledError:
                item['status']='stopped'; raise
            except Exception as exc:
                item['status']='error'
                item['error']=str(exc) if isinstance(exc,(StreamError,DiscoveryError)) else type(exc).__name__
                _LOGGER.error('TV Control Center failed: %s',item['error'])
                try:
                    add_exception(runtime['errors'],exc,HA_VERSION,metrics,d.get('connection_mode','legacy')); persist_errors()
                except Exception: _LOGGER.warning('Error registry update failed')
            finally: notify()
        tasks=[asyncio.create_task(run_tv(tv)) for tv in selected]
        try:
            await asyncio.gather(*tasks)
            runtime['status']=summarize(results)
        except asyncio.CancelledError:
            for task in tasks:
                if not task.done(): task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            runtime['status']='stopped'
            raise
        finally:
            runtime['error']=next((item.get('error') for item in results.values() if item.get('error')),None)
            outcome={'error':'failed','partial':'failed','completed':'completed','stopped':'stopped','skipped':'skipped'}[runtime['status']]
            record(stats,outcome,aggregate_metrics(results),time.monotonic()-t0)
            store.async_delay_save(lambda:dict(stats),1)
            notify()
    @callback
    def start():
        if any(x['task'] and not x['task'].done() for x in hass.data[DOMAIN].values()): return
        runtime['tv_results']={tv:{'status':'starting','metrics':{}} for tv in selected}
        stats['attempts']+=1
        stats['last_event']=now()
        runtime['status']='starting'; runtime['error']=None
        task=hass.async_create_task(run()); runtime['task']=task
        task.add_done_callback(lambda _: notify()); notify()
    async def stop():
        task=runtime['task']
        if task and not task.done():
            if runtime.get('stopping'): return
            runtime['stopping']=True
            try:
                task.cancel(); await asyncio.gather(task,return_exceptions=True)
            finally: runtime['stopping']=False
            runtime['status']='stopped'; notify()
    @callback
    def changed(event):
        old=event.data.get('old_state'); new=event.data.get('new_state')
        if d['enabled'] and old and new and old.state==d['from_state'] and new.state==d['to_state']: start()
    runtime.update(start=start,stop=stop,notify=notify,store=store)
    runtime['unsub']=async_track_state_change_event(hass,[d['trigger']],changed)
    hass.data[DOMAIN][entry.entry_id]=runtime
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
    await refresh(hass)
    return True
async def reload_entry(hass,entry): await hass.config_entries.async_reload(entry.entry_id)
async def async_unload_entry(hass,entry):
    if not await hass.config_entries.async_unload_platforms(entry,PLATFORMS): return False
    r=hass.data[DOMAIN].pop(entry.entry_id); r['unsub'](); await r['stop']()
    await r['store'].async_save(dict(r['stats']))
    await r['error_store'].async_save(dict(r['errors']))
    await refresh(hass)
    return True
