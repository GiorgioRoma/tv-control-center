"""Scenario configuration and editing."""
import ipaddress
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

DOMAIN = 'tv_control_center'

def schema(d):
    fields = {}
    def add(key, validator, default=None):
        value = d.get(key, default)
        marker = vol.Required(key, default=value) if value is not None else vol.Required(key)
        fields[marker] = validator
    add('name', str, 'Citofono ingresso')
    add('trigger', selector.EntitySelector())
    add('from_state', str, 'off')
    add('to_state', str, 'on')
    add('camera', selector.EntitySelector(selector.EntitySelectorConfig(domain='camera')))
    add('tv', selector.EntitySelector(selector.EntitySelectorConfig(domain='media_player')))
    add('tv_ip', str)
    add('nvr_ip', str)
    add('channel', vol.All(vol.Coerce(int), vol.Range(min=1,max=64)), 1)
    add('duration', vol.All(vol.Coerce(int), vol.Range(min=10,max=120)), 30)
    add('enabled', bool, True)
    return vol.Schema(fields)

def validate(hass, values):
    data = dict(values)
    errors = {}
    for key in ('name','from_state','to_state','tv_ip','nvr_ip'):
        data[key] = data[key].strip()
        if not data[key]: errors[key] = 'required_value'
    if data['from_state'] == data['to_state']:
        errors['to_state'] = 'same_state'
    for key in ('tv_ip','nvr_ip'):
        try:
            ip = ipaddress.IPv4Address(data[key])
            if ip.is_unspecified or ip.is_multicast or ip.is_loopback or int(ip)==0xffffffff:
                raise ValueError()
            data[key] = str(ip)
        except ValueError:
            errors[key] = 'invalid_ip'
    for key, domain in (('trigger',None),('camera','camera'),('tv','media_player')):
        entity = data[key]
        if not isinstance(entity,str) or (domain and not entity.startswith(domain+'.')) or hass.states.get(entity) is None:
            errors[key] = 'invalid_entity'
    if data['trigger'] in (data['camera'],data['tv']):
        errors['trigger'] = 'invalid_trigger'
    return data, errors

class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    async def async_step_user(self,user_input=None):
        errors = {}
        if user_input is not None:
            data, errors = validate(self.hass,user_input)
            if not errors:
                return self.async_create_entry(title=data['name'],data=data)
        return self.async_show_form(step_id='user',data_schema=schema(user_input or {}),errors=errors)
    @staticmethod
    def async_get_options_flow(config_entry):
        return Options()

class Options(config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        errors = {}
        current = {**self.config_entry.data,**self.config_entry.options}
        if user_input is not None:
            data, errors = validate(self.hass,user_input)
            if not errors:
                # Preserve entry ID and all unrelated options.
                return self.async_create_entry(title='',data={**self.config_entry.options,**data})
        return self.async_show_form(step_id='init',data_schema=schema(user_input or current),errors=errors)
