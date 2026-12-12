from homeassistant.components.binary_sensor import BinarySensorEntity
from .entity import ScenarioEntity
from . import DOMAIN
async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Busy(entry,hass.data[DOMAIN][entry.entry_id],'busy','Sessione attiva','mdi:cast-connected')])
class Busy(ScenarioEntity,BinarySensorEntity):
    @property
    def is_on(self):
        task=self.runtime['task']; return task is not None and not task.done()
