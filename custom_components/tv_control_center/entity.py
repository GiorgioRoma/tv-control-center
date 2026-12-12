from homeassistant.helpers.entity import Entity, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from . import DOMAIN
class ScenarioEntity(Entity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    def __init__(self,entry,runtime,key,name,icon):
        self.entry=entry; self.runtime=runtime
        self._attr_unique_id=f'{entry.entry_id}_{key}'
        self._attr_name=name; self._attr_icon=icon
        self._attr_device_info=DeviceInfo(identifiers={(DOMAIN,entry.entry_id)},name=runtime['config']['name'],manufacturer='Control Center Suite',model='TV Control Center')
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass,f'{DOMAIN}_{self.entry.entry_id}',self.async_write_ha_state))
