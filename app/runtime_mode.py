"""Explicit local launch mode; neither mode changes the owning data root."""
import os
from urllib.parse import urlencode
def operational():return os.environ.get('PERSONAL_INSIGHT_MAIN')=='1'
def reading_enabled():return operational() or os.environ.get('PERSONAL_INSIGHT_CANDIDATE')=='1'
# Opt-in Deep Reader v2 preview; off unless the launch explicitly enables it.
def deep_v2_enabled():return reading_enabled() and os.environ.get('PERSONAL_INSIGHT_DEEP_V2')=='1'
def focus_brief_enabled():return reading_enabled() and os.environ.get('PERSONAL_INSIGHT_FOCUS_BRIEF')=='1'


def app_origin(port=None):
    if port is None:
        port = os.environ.get('PORT') or os.environ.get('PERSONAL_INSIGHT_PORT') or 4381
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError('Invalid app port')
    return f'http://127.0.0.1:{port}'


def reference_link(item, node, source_revision, node_version):
    return '/?' + urlencode({
        'pi_item': item, 'pi_node': node, 'pi_source_revision': source_revision,
        'pi_node_version': node_version,
    })
