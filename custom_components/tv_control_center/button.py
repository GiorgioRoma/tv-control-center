from homeassistant.components.button import ButtonEntity
from .entity import ScenarioEntity
from . import DOMAIN
async def async_setup_entry(hass,entry,async_add_entities):
    r=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Start(entry,r,'start','Avvia streaming','mdi:play'),Stop(entry,r,'stop','Interrompi streaming','mdi:stop'),Verify(entry,r,'verify','Verifica configurazione','mdi:connection')])
class Start(ScenarioEntity,ButtonEntity):
    async def async_press(self): self.runtime['start']()
class Stop(ScenarioEntity,ButtonEntity):
    async def async_press(self): await self.runtime['stop']()

class Verify(ScenarioEntity,ButtonEntity):
    async def async_press(self): await self.runtime['verify']()
