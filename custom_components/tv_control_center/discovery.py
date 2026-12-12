"""Resolve live endpoints without persisting camera URLs."""
import asyncio
import socket
import ipaddress
from urllib.parse import urlsplit
from homeassistant.components.camera import async_get_stream_source
from homeassistant.helpers import entity_registry as er

class DiscoveryError(RuntimeError):
    pass

async def address(host):
    try:
        if not host: raise ValueError()
        info=await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host,None,family=socket.AF_INET,type=socket.SOCK_STREAM),3)
        ip=ipaddress.IPv4Address(info[0][4][0])
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or int(ip)==0xffffffff: raise ValueError()
        return str(ip)
    except (OSError,ValueError,TypeError,IndexError,asyncio.TimeoutError):
        raise DiscoveryError('TV address unavailable') from None

async def reachable(host,port):
    try:
        _,writer=await asyncio.wait_for(asyncio.open_connection(host,port),2)
        writer.close()
        await asyncio.wait_for(writer.wait_closed(),2)
        return True
    except (OSError,asyncio.TimeoutError):
        return False

async def resolve(hass,config,check=False):
    result=dict(config)
    mode=config.get('connection_mode','legacy')
    if mode!='manual':
        try:
            entity=er.async_get(hass).async_get(config['tv'])
            if not entity or entity.platform!='samsungtv' or not entity.config_entry_id: raise DiscoveryError('Samsung TV configuration unavailable')
            entry=hass.config_entries.async_get_entry(entity.config_entry_id)
            if not entry or entry.domain!='samsungtv': raise DiscoveryError('Samsung TV configuration unavailable')
            result['tv_ip']=await address(entry.options.get('host') or entry.data.get('host'))
            source=await asyncio.wait_for(async_get_stream_source(hass,config['camera']),10)
            parsed=urlsplit(source or '')
            ports={'rtsp':554,'rtsps':322,'rtmp':1935,'rtmps':443,'http':80,'https':443}
            if parsed.scheme not in ports or not parsed.hostname: raise ValueError()
            if check and not await reachable(parsed.hostname,parsed.port or ports[parsed.scheme]): raise DiscoveryError('Camera stream port unreachable')
            result['_stream_source']=source
            return result
        except Exception:
            if mode!='legacy' or not all(config.get(k) for k in ('tv_ip','nvr_ip','channel')):
                raise DiscoveryError('Automatic connection unavailable') from None
    result['tv_ip']=await address(config['tv_ip'])
    if check and not await reachable(config['nvr_ip'],554): raise DiscoveryError('NVR RTSP port unreachable')
    return result
