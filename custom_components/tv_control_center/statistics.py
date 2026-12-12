"""Persistent per-scenario counters and last-session measurements."""
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat()

def defaults():
    return dict(attempts=0, completed=0, failed=0, stopped=0, skipped=0, last_event=None, last_success=None, buffer_seconds=None, first_segment_seconds=None, playing_seconds=None, session_seconds=None, stop_http=None)

def record(stats, outcome, metrics, elapsed):
    stats[outcome] += 1
    stats.update(metrics)
    stats['session_seconds'] = round(elapsed, 2)
    if outcome == 'completed': stats['last_success'] = now()

def success_rate(stats):
    total=stats['completed']+stats['failed']
    return round(100*stats['completed']/total,1) if total else None
