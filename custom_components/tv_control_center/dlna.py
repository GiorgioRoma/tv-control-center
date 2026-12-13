"""Discover AVTransport on the selected IPv4 host only."""
import asyncio
from dataclasses import dataclass
from urllib.parse import urlsplit,urljoin
import socket
import xml.etree.ElementTree as ET
import aiohttp

@dataclass(frozen=True)
class Endpoint:
    url: str
    service: str
    manufacturer: str = ''
    model: str = ''
    discovered: bool = True

class DLNAError(RuntimeError):
    pass

def local_url(url,host):
    try:
        p=urlsplit(url)
        return p.scheme=='http' and p.hostname==host and not p.username and not p.password and not p.fragment and 0<(p.port or 80)<65536
    except ValueError:
        return False

def parse_description(data,location,host):
    if not local_url(location,host): return None
    root=ET.fromstring(data)
    for node in root.iter():
        node.tag=node.tag.split('}')[-1]
    base=root.findtext('URLBase') or location
    if not local_url(base,host): return None
    for device in root.iter('device'):
        for service in device.findall('./serviceList/service'):
            kind=service.findtext('serviceType','')
            if kind not in ('urn:schemas-upnp-org:service:AVTransport:1','urn:schemas-upnp-org:service:AVTransport:2'): continue
            control=service.findtext('controlURL')
            if not control: continue
            url=urljoin(base,control)
            if local_url(url,host):
                return Endpoint(url,kind,(device.findtext('manufacturer') or '')[:80],(device.findtext('modelName') or '')[:80])
    return None

async def locations(host):
    loop=asyncio.get_running_loop()
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sock.setblocking(False)
    found=[]
    try:
        request=b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n'
        await loop.sock_sendto(sock,request,('239.255.255.250',1900))
        deadline=loop.time()+1.5
        while loop.time()<deadline and len(found)<4:
            try: data,peer=await asyncio.wait_for(loop.sock_recvfrom(sock,8192),deadline-loop.time())
            except asyncio.TimeoutError: break
            if peer[0]!=host: continue
            for line in data.decode('latin1').splitlines():
                if line.lower().startswith('location:'):
                    url=line.split(':',1)[1].strip()
                    if local_url(url,host) and url not in found: found.append(url)
    except OSError: pass
    finally: sock.close()
    return found

async def discover(host,samsung=False):
    candidates=await locations(host)
    if samsung:
        candidates.insert(0,f'http://{host}:9197/dmr')
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=2)) as session:
        for location in dict.fromkeys(candidates):
            try:
                async with session.get(location,allow_redirects=False) as response:
                    if response.status!=200: continue
                    data=await response.content.read(262145)
                    if len(data)>262144: continue
                    endpoint=parse_description(data,location,host)
                    if endpoint: return endpoint
            except (aiohttp.ClientError,asyncio.TimeoutError,ET.ParseError,ValueError): continue
    if samsung:
        return Endpoint(f'http://{host}:9197/upnp/control/AVTransport1','urn:schemas-upnp-org:service:AVTransport:1','Samsung',discovered=False)
    raise DLNAError('AVTransport discovery failed')
