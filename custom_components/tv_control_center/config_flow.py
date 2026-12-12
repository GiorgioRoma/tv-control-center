"""Automatic configuration with explicit advanced fallback."""
import ipaddress
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .discovery import resolve, DiscoveryError
DOMAIN='tv_control_center'

def schema(d,manual=False):
    fields={}
    def add(key,validator,default=None):
        value=d.get(key,default)
        fields[vol.Required(key,default=value) if value is not None else vol.Required(key)]=validator
    def number(low,high):
        return selector.NumberSelector(selector.NumberSelectorConfig(min=low,max=high,step=1,mode=selector.NumberSelectorMode.BOX))
    if manual:
        add('tv_ip',str)
        add('nvr_ip',str)
        add('channel',number(1,64),1)
    else:
        add('name',str,'Citofono ingresso')
        add('trigger',selector.EntitySelector())
        add('from_state',str,'off')
        add('to_state',str,'on')
        add('camera',selector.EntitySelector(selector.EntitySelectorConfig(domain='camera')))
        add('tv',selector.EntitySelector(selector.EntitySelectorConfig(domain='media_player')))
        add('duration',number(10,120),30)
        add('enabled',bool,True)
        add('connection_mode',selector.SelectSelector(selector.SelectSelectorConfig(options=[selector.SelectOptionDict(value='auto',label='Automatico'),selector.SelectOptionDict(value='manual',label='Manuale (avanzato)')])),'auto')
    return vol.Schema(fields)

def validate(hass,values,manual=False):
    data=dict(values); errors={}
    if manual:
        for key in ('tv_ip','nvr_ip'):
            try:
                ip=ipaddress.IPv4Address(data[key].strip())
                if ip.is_unspecified or ip.is_multicast or ip.is_loopback or int(ip)==0xffffffff: raise ValueError()
                data[key]=str(ip)
            except (ValueError,AttributeError): errors[key]='invalid_ip'
        data['channel']=int(data['channel'])
        return data,errors
    for key in ('name','from_state','to_state'):
        data[key]=data[key].strip()
        if not data[key]: errors[key]='required_value'
    if data['from_state']==data['to_state']: errors['to_state']='same_state'
    for key,domain in (('trigger',None),('camera','camera'),('tv','media_player')):
        entity=data[key]
        if not isinstance(entity,str) or (domain and not entity.startswith(domain+'.')) or hass.states.get(entity) is None: errors[key]='invalid_entity'
    if data['trigger'] in (data['camera'],data['tv']): errors['trigger']='invalid_trigger'
    data['duration']=int(data['duration'])
    return data,errors

class Steps:
    def existing(self): return {}
    async def basic(self,step,user_input):
        current=self.existing()
        current.setdefault('connection_mode','auto')
        errors={}
        if user_input is not None:
            data,errors=validate(self.hass,user_input)
            if not errors:
                self.pending=data
                self.manual_defaults={}
                if current.get('tv')==data['tv'] and current.get('tv_ip'): self.manual_defaults['tv_ip']=current['tv_ip']
                if current.get('camera')==data['camera']: self.manual_defaults.update({k:current[k] for k in ('nvr_ip','channel') if k in current})
                if data['connection_mode']=='manual': return await self.async_step_advanced()
                try: await resolve(self.hass,data,check=True)
                except DiscoveryError: errors['base']='discovery_failed'
                else: return self.finish(data)
        return self.async_show_form(step_id=step,data_schema=schema(user_input or current),errors=errors)
    async def async_step_advanced(self,user_input=None):
        errors={}
        if user_input is not None:
            data,errors=validate(self.hass,user_input,manual=True)
            if not errors:
                combined={**self.pending,**data}
                try: await resolve(self.hass,combined,check=True)
                except DiscoveryError: errors['base']='manual_unreachable'
                else: return self.finish(combined)
        return self.async_show_form(step_id='advanced',data_schema=schema(user_input or self.manual_defaults,True),errors=errors)
class Flow(Steps,config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1
    async def async_step_user(self,user_input=None): return await self.basic('user',user_input)
    def finish(self,data): return self.async_create_entry(title=data['name'],data=data)
    @staticmethod
    def async_get_options_flow(config_entry): return Options()
class Options(Steps,config_entries.OptionsFlow):
    def existing(self): return {**self.config_entry.data,**self.config_entry.options}
    async def async_step_init(self,user_input=None): return await self.basic('init',user_input)
    def finish(self,data): return self.async_create_entry(title='',data={**self.config_entry.options,**data})
