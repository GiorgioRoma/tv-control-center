from homeassistant.components.sensor import SensorEntity
from .entity import ScenarioEntity
from . import DOMAIN
from .statistics import success_rate
from .error_reporting import export,issue_link
async def async_setup_entry(hass,entry,async_add_entities):
    r=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Status(entry,r,'status','Stato scenario','mdi:television'),Error(entry,r,'error','Ultimo errore','mdi:alert-circle-outline'),Verification(entry,r,'verification','Verifica connessione','mdi:lan-check'),ErrorRegistry(entry,r,'error_registry','Registro errori','mdi:bug-outline')]+[Statistic(entry,r,key,name,unit) for key,name,unit in FIELDS])
class Status(ScenarioEntity,SensorEntity):
    @property
    def native_value(self): return self.runtime['status']
    @property
    def extra_state_attributes(self):
        from .multi_tv import targets
        return {'televisori':targets(self.runtime['config']),'esiti_tv':self.runtime.get('tv_results',{})}
class Error(ScenarioEntity,SensorEntity):
    @property
    def native_value(self): return self.runtime['error'] or 'Nessuno'

FIELDS=[('attempts','Tentativi',None),('completed','Sessioni completate',None),('failed','Sessioni fallite',None),('stopped','Sessioni interrotte',None),('skipped','Sessioni saltate',None),('last_event','Ultimo evento accettato',None),('last_success','Ultima sessione completata',None),('buffer_seconds','Preparazione buffer','s'),('first_segment_seconds','Primo segmento inviato','s'),('playing_seconds','Tempo avvio DLNA','s'),('session_seconds','Durata sessione','s'),('stop_http','Esito Stop HTTP',None),('success_rate','Percentuale successo','%')]
class Statistic(ScenarioEntity,SensorEntity):
    def __init__(self,entry,runtime,key,name,unit):
        super().__init__(entry,runtime,key,name,'mdi:chart-line')
        self.key=key
        self._attr_native_unit_of_measurement=unit
    @property
    def native_value(self):
        stats=self.runtime['stats']
        return success_rate(stats) if self.key=='success_rate' else stats.get(self.key)

class Verification(ScenarioEntity,SensorEntity):
    @property
    def native_value(self): return self.runtime.get('verification',{}).get('esito','non eseguita')
    @property
    def extra_state_attributes(self):
        report=self.runtime.get('verification',{})
        return {**report.get('controlli',{}),**report.get('dettagli',{}),'esiti_tv':report.get('tv',{})}

class ErrorRegistry(ScenarioEntity,SensorEntity):
    @property
    def native_value(self): return sum(x['count'] for x in self.runtime['errors'].values())
    @property
    def extra_state_attributes(self):
        rows=export(self.runtime['errors'])
        return {'errori_distinti':len(rows),'ultimi_errori':[{k:r[k] for k in ('id','version','code','count','last_seen')} for r in rows[:10]],'ultimo_errore':rows[0]['code'] if rows else None,'github_issue_url':issue_link(rows[0]) if rows else None}
