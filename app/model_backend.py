"""Dispatch local CLI model requests without modifying their provider configs."""
import agy_backend
import codex_backend

CLI_CHOICES = (*codex_backend.DEEP_MODELS, *agy_backend.MODELS)


def config_for(choice, effort=None):
    if choice in agy_backend.MODELS:
        model = agy_backend.MODELS[choice]
        config = {'provider': 'agy-cli', 'model': model, 'effort': model.rsplit('-', 1)[1]}
    else:
        config = codex_backend.deep_config(choice)
    if effort is not None and effort != config['effort']:
        raise ValueError('模型推理强度与所选模型不匹配。')
    return config


def invoke(prompt, schema, config, run, image_parts=None, alias_map=None, data=None):
    backend = {'codex-cli': codex_backend, 'agy-cli': agy_backend}.get(config.get('provider'))
    if backend is None:
        raise ValueError('未知模型渠道。')
    options = {key: value for key, value in {'image_parts': image_parts, 'alias_map': alias_map, 'data': data}.items()
               if value is not None}
    from youdianyisi_store import metered, usage_source
    return metered(data, usage_source(config), prompt, schema, run,
                   lambda: backend.invoke(prompt, schema, config, run, **options), model=config.get('model'))


def deep_capability(root, model):
    if model not in agy_backend.MODELS.values():
        return codex_backend.deep_capability(root, model)
    access = agy_backend.capability(root)
    return {**access, 'can_invoke': access['available'], 'current_inference_verified': False,
            'state': 'UNVERIFIED' if access['available'] else 'UNAVAILABLE',
            'message': access['message'] or '可以发起分析，尚未验证生成。'}
