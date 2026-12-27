"""Automatic configuration with explicit advanced fallback."""
import asyncio
import ipaddress
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .discovery import resolve, DiscoveryError
from .multi_tv import targets, target_config, MAX_TVS
DOMAIN='tv_control_center'

def schema(d,manual=False):
    fields={}
    def add(key,validator,default=None):
        value=d.get(key,default)
        fields[vol.Required(key,default=value) if value is not None else vol.Required(key)]=validator
    def number(low,high):
        return selector.NumberSelector(selector.NumberSelectorConfig(min=low,max=high,step=1,mode=selector.NumberSelectorMode.BOX))
    if manual:
        add('tv_ips',str)
        add('nvr_ip',str)
        add('channel',number(1,64),1)
    else:
        add('name',str,'Citofono ingresso')
        add('trigger',selector.EntitySelector())
        add('from_state',str,'off')
        add('to_state',str,'on')
        add('camera',selector.EntitySelector(selector.EntitySelectorConfig(domain='camera')))
        add('tvs',selector.EntitySelector(selector.EntitySelectorConfig(domain='media_player',multiple=True)))
        add('duration',number(10,120),30)
        add('audio_enabled',bool,True)
        add('enabled',bool,True)
        add('connection_mode',selector.SelectSelector(selector.SelectSelectorConfig(options=[selector.SelectOptionDict(value='auto',label='Automatico'),selector.SelectOptionDict(value='manual',label='Manuale (avanzato)')])),'auto')
    return vol.Schema(fields)

def validate(hass,values,manual=False):
    data=dict(values); errors={}
    if manual:
        for key in ('nvr_ip',):
            try:
                ip=ipaddress.IPv4Address(data[key].strip())
                if ip.is_unspecified or ip.is_multicast or ip.is_loopback or int(ip)==0xffffffff: raise ValueError()
                data[key]=str(ip)
            except (ValueError,AttributeError): errors[key]='invalid_ip'
        try:
            channel=int(data['channel'])
            if not 1<=channel<=64 or channel!=float(data['channel']): raise ValueError()
            data['channel']=channel
        except (TypeError,ValueError,OverflowError): errors['channel']='invalid_number'
        return data,errors
    for key in ('name','from_state','to_state'):
        data[key]=data[key].strip()
        if not data[key]: errors[key]='required_value'
    if data['from_state']==data['to_state']: errors['to_state']='same_state'
    for key,domain in (('trigger',None),('camera','camera')):
        entity=data[key]
        if not isinstance(entity,str) or (domain and not entity.startswith(domain+'.')) or hass.states.get(entity) is None: errors[key]='invalid_entity'
    selected=targets(data)
    if not 1<=len(selected)<=MAX_TVS or any(hass.states.get(tv) is None for tv in selected): errors['tvs']='invalid_tvs'
    data['tvs']=selected
    if selected: data['tv']=selected[0]
    if data['trigger'] in [data['camera'],*selected]: errors['trigger']='invalid_trigger'
    try:
        duration=int(data['duration'])
        if not 10<=duration<=120 or duration!=float(data['duration']): raise ValueError()
        data['duration']=duration
    except (TypeError,ValueError,OverflowError): errors['duration']='invalid_number'
    return data,errors

class Steps:
    def existing(self): return {}
    async def basic(self,step,user_input):
        current=self.existing()
        current.setdefault('connection_mode','auto')
        current['tvs']=targets(current) or None
        errors={}
        if user_input is not None:
            data,errors=validate(self.hass,user_input)
            if not errors:
                self.pending=data
                self.manual_defaults={}
                old_addresses=current.get('tv_addresses') or {}
                old_addresses=dict(old_addresses)
                if current.get('tv') and current.get('tv_ip'): old_addresses.setdefault(current['tv'],current['tv_ip'])
                if all(tv in old_addresses for tv in data['tvs']): self.manual_defaults['tv_ips']=', '.join(old_addresses[tv] for tv in data['tvs'])
                if current.get('camera')==data['camera']: self.manual_defaults.update({k:current[k] for k in ('nvr_ip','channel') if k in current})
                if data['connection_mode']=='manual': return await self.async_step_advanced()
                try:
                    resolved=await asyncio.gather(*(resolve(self.hass,target_config(data,tv),check=True) for tv in data['tvs']),return_exceptions=True)
                    if any(isinstance(r,BaseException) for r in resolved) or len({r['tv_ip'] for r in resolved})!=len(resolved): raise DiscoveryError('Automatic connection unavailable')
                except DiscoveryError: errors['base']='discovery_failed'
                else: return self.finish(data)
        return self.async_show_form(step_id=step,data_schema=schema(user_input or current),errors=errors)
    async def async_step_advanced(self,user_input=None):
        errors={}
        if user_input is not None:
            data,errors=validate(self.hass,user_input,manual=True)
            try:
                addresses=[ipaddress.IPv4Address(x.strip()) for x in data.pop('tv_ips').split(',')]
                if len(addresses)!=len(self.pending['tvs']) or len(set(addresses))!=len(addresses) or any(x.is_unspecified or x.is_loopback or x.is_multicast or int(x)==0xffffffff for x in addresses): raise ValueError()
            except (ValueError,AttributeError): errors['tv_ips']='invalid_tv_ips'
            if not errors:
                combined={**self.pending,**data,'tv_addresses':dict(zip(self.pending['tvs'],map(str,addresses))),'tv_ip':str(addresses[0])}
                try: await resolve(self.hass,target_config(combined,combined['tv']),check=True)
                except DiscoveryError: errors['base']='manual_unreachable'
                else: return self.finish(combined)
        return self.async_show_form(step_id='advanced',data_schema=schema(user_input or self.manual_defaults,True),errors=errors,description_placeholders={'tv_order':', '.join(self.pending['tvs'])})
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
