"""Generate a native Lovelace dashboard using actual registered entity IDs."""
import yaml
from homeassistant.helpers import entity_registry as er

DOMAIN = 'tv_control_center'
GROUPS = (
    ('Controlli', ('enabled','busy','status','start','stop','verify')),
    ('Diagnostica', ('verification','error','buffer_seconds','first_segment_seconds','playing_seconds','session_seconds','stop_http')),
    ('Statistiche', ('attempts','completed','failed','stopped','skipped','success_rate','last_event','last_success')),
)
DOMAINS = {'enabled':'switch','busy':'binary_sensor','start':'button','stop':'button','verify':'button'}

def build_dashboard(scenarios, lookup):
    cards = []
    missing = []
    for entry_id, config in sorted(scenarios.items(), key=lambda item: (item[1]['name'].casefold(), item[0])):
        children = []
        for title, keys in GROUPS:
            entities = []
            for key in keys:
                entity_id = lookup(DOMAINS.get(key,'sensor'), f'{entry_id}_{key}')
                if entity_id:
                    entities.append(entity_id)
                else:
                    missing.append(f'{entry_id}_{key}')
            if entities:
                children.append({'type':'entities','title':title,'show_header_toggle':False,'entities':entities})
        if children:
            cards.append({'type':'vertical-stack','cards':[{'type':'markdown','content':'## '+config['name'].replace('\n',' ')}, *children]})
    if not cards:
        cards.append({'type':'markdown','content':'Nessuno scenario disponibile. Configurare TV Control Center in Dispositivi e servizi.'})
    return {'title':'TV Control Center','views':[{'title':'Scenari','path':'scenari','icon':'mdi:television','type':'masonry','cards':cards}]}, missing

async def generate(hass):
    registry = er.async_get(hass)
    scenarios = {key: value['config'] for key,value in hass.data.get(DOMAIN,{}).items()}
    dashboard, missing = build_dashboard(scenarios, lambda domain, uid: registry.async_get_entity_id(domain, DOMAIN, uid))
    return {'yaml':yaml.safe_dump(dashboard,allow_unicode=True,sort_keys=False), 'scenarios':len(scenarios), 'missing_entities':missing}
