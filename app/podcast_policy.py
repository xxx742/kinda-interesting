"""Shared automatic intake gate. Historical imports remain untouched and searchable."""
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
DAYS=21

def window(now=None):
    today=(now or datetime.now(timezone.utc)).astimezone().date()
    return today-timedelta(days=DAYS-1),today

def _instant(value):
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        return parsed if parsed.tzinfo else None
    except (ValueError,TypeError,AttributeError):return None

def effective_at(source):
    """The instant the publication windows use: max(published_at, imported_at). An item the user imported by hand counts as new
    on the day it was imported; everything else keeps its own publication time. Returns the original ISO string (or None)."""
    source=source or {}
    published,imported=source.get('published_at'),source.get('imported_at')
    a,b=_instant(published),_instant(imported)
    if b is None:return published
    return imported if a is None or b>a else published

def eligibility(value,now=None):
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        if parsed.tzinfo is None:raise ValueError()
    except (ValueError,TypeError,AttributeError):return 'DATE_REQUIRED'
    day=parsed.astimezone().date();start,end=window(now)
    return 'ACTIVE' if start<=day<=end else 'FUTURE' if day>end else 'ARCHIVE'

def automatic(item,now=None):
    return item.get('kind')!='episode' or eligibility(effective_at(item['source']),now)=='ACTIVE'

def project(item,now=None):
    if item.get('kind')=='episode':
        state=eligibility(effective_at(item['source']),now)
        item['_intake']={'state':state,'automatic':state=='ACTIVE','timezone':local_timezone_name(),'days':DAYS,'stage':'TRANSCRIPT_AVAILABLE' if item.get('_transcript_status',{}).get('valid') else 'METADATA_ONLY','manual_allowed':True}
    return item


def local_timezone_name():
    configured = os.environ.get('TZ')
    if configured:
        return configured.removeprefix(':')
    zone_path = str(Path('/etc/localtime').resolve())
    if '/zoneinfo/' in zone_path:
        return zone_path.split('/zoneinfo/', 1)[1]
    return datetime.now().astimezone().tzname()
