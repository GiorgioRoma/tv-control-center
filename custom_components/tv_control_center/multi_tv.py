"""Compatibility and result aggregation for multi-TV scenarios."""
MAX_TVS=3
OFF_STATES=('off','unavailable','unknown','standby')

def targets(config):
    values=config.get('tvs') or [config.get('tv')]
    if isinstance(values,str): values=[values]
    return list(dict.fromkeys(v for v in values if isinstance(v,str) and v.startswith('media_player.')))

def target_config(config,tv):
    result={**config,'tv':tv}
    addresses=config.get('tv_addresses') or {}
    if tv in addresses:
        result['tv_ip']=addresses[tv]
    elif tv!=config.get('tv'):
        result.pop('tv_ip',None)
    return result

def summarize(results):
    states=[r['status'] for r in results.values()]
    if 'stopped' in states: return 'stopped'
    if 'error' in states: return 'partial' if 'completed' in states else 'error'
    return 'completed' if 'completed' in states else 'skipped'

def aggregate_metrics(results):
    metrics={}
    for key in ('buffer_seconds','first_segment_seconds','playing_seconds'):
        values=[r.get('metrics',{}).get(key) for r in results.values()]
        values=[v for v in values if isinstance(v,(int,float))]
        metrics[key]=max(values) if values else None
    codes=[r.get('metrics',{}).get('stop_http') for r in results.values()]
    codes=[v for v in codes if isinstance(v,int)]
    metrics['stop_http']=next((v for v in codes if v!=200),200 if codes else None)
    return metrics


class EndpointClaims:
    """Loop-local, nonblocking reservation shared by all scenarios."""
    def __init__(self):
        self._active = set()

    def acquire(self, endpoint):
        if endpoint in self._active:
            return False
        self._active.add(endpoint)
        return True

    def release(self, endpoint):
        self._active.discard(endpoint)
