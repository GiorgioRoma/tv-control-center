from homeassistant.components.switch import SwitchEntity
from .entity import ScenarioEntity
from . import DOMAIN
async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Enabled(entry,hass.data[DOMAIN][entry.entry_id],'enabled','Attivazione automatica','mdi:toggle-switch')])
class Enabled(ScenarioEntity,SwitchEntity):
    @property
    def is_on(self): return self.runtime['config']['enabled']
    async def set_enabled(self,value):
        self.runtime['config']['enabled']=value
        self.hass.config_entries.async_update_entry(self.entry,options={**self.entry.options,'enabled':value})
        self.runtime['notify']()
    async def async_turn_on(self,**kwargs): await self.set_enabled(True)
    async def async_turn_off(self,**kwargs): await self.set_enabled(False)
