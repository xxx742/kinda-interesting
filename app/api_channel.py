"""Configuration and local credential for the OpenAI-compatible text route."""
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import candidate_key

PRESETS = {
    'openai': 'https://api.openai.com/v1',
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/openai',
    'other': None,
}
STAGES = ('screening', 'quick', 'focus', 'cards', 'attach', 'deep')
COST = '按服务商计费'


def completion_url(base):
    if (not isinstance(base, str) or not base or len(base) > 2048
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in base)
            or '#' in base or '\\' in base):
        raise ValueError('请输入有效地址，地址不能含片段。')
    try:
        url = urlsplit(base)
        host = url.hostname
        port = url.port
    except ValueError:
        raise ValueError('请输入有效的 API 地址。') from None
    if not host or port == 0 or '%' in url.netloc or url.username is not None or url.password is not None:
        raise ValueError('请输入有效地址，地址不能含账号或密码。')
    if url.scheme != 'https' and not (url.scheme == 'http' and host in ('localhost', '127.0.0.1', '::1')):
        raise ValueError('请使用 HTTPS，本机地址可用 HTTP。')
    return urlunsplit(url._replace(path=url.path.rstrip('/') + '/chat/completions'))


def normalize(payload):
    service, model = payload.get('service'), payload.get('model')
    if not isinstance(service, str) or service not in PRESETS:
        raise ValueError('请选择 API 服务。')
    base = PRESETS[service] or payload.get('base_url')
    if not isinstance(model, str) or not model.strip() or len(model) > 200 or any(ord(c) < 32 for c in model):
        raise ValueError('请填写模型名（最多 200 字）。')
    completion_url(base)
    return {'service': service, 'base_url': base, 'model': model.strip()}


def label(settings):
    model = settings.get('model') or 'API 模型'
    return model + (' · 未验证' if settings.get('service') == 'other' and settings.get('model') else '')


def key(root, agent_test=False):
    path = candidate_key.key_path(root, agent_test=agent_test, filename='api-model.key')
    return candidate_key.read(path)


def key_status(root, agent_test=False):
    try:
        value = key(root, agent_test)
    except (OSError, ValueError):
        value = None
    return {'set': bool(value), 'last4': value[-4:] if value and len(value) > 4 else '••••' if value else ''}


def identity(settings):
    """Distinguish two services with the same model name in receipts and cache keys."""
    import hashlib
    import json
    return hashlib.sha256(json.dumps(
        [settings.get('service'), settings.get('base_url'), settings.get('model')],
        ensure_ascii=False,
    ).encode()).hexdigest()
