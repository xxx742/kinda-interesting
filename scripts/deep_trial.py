"""Owner-only trial: one paid reading-record call on a clone."""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import candidate_key
import candidate_provider
import reading_record_live as live
import youdianyisi_store as store
from source_locations import revision


def main():
    parser = argparse.ArgumentParser(description='在克隆数据上试跑一次文章读透。')
    parser.add_argument('--data-root', required=True, type=Path)
    parser.add_argument('--article-id', required=True, help='资料库来源标识，格式为 来源系统:文章 ID')
    parser.add_argument('--model', required=True, choices=live.HTTP_MODELS)
    parser.add_argument('--yes', action='store_true', help='确认可发送一次请求并写入克隆数据')
    args = parser.parse_args()
    root = args.data_root.resolve(strict=True)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}:[A-Za-z0-9_-]{1,120}', args.article_id):
        parser.error('请使用完整的资料库文章标识：来源系统:文章 ID。')
    try:
        # Use the same import validator that the library applies before reading.
        from server import validate_item
        item = store.load_item(root, args.article_id)
        if item.get('kind') != 'article':
            raise ValueError('试跑仅接受资料库文章。')
        validate_item({k: v for k, v in item.items() if not k.startswith('_')}, root)
        item['_revision'] = revision(item)
        prompt, *_ = live.prompt_for(root, live.build_input(item))
        print(f'预计输入：{live.ad.estimate(prompt):,} Token。', flush=True)
        if not args.yes:
            print('如确认只调用一次模型，请用相同参数加上 --yes。')
            return 0
        live.check_http_budget(root, live.input_estimate(prompt))
        if args.model == 'deepseek':
            key = candidate_key.read(candidate_key.key_path(root))
            if not key:
                raise ValueError('克隆数据目录尚未配置 DeepSeek Key。')
            os.environ['DEEPSEEK_API_KEY'] = key
        receipt = None

        def invoke_once(prompt, schema, config, run, **kwargs):
            nonlocal receipt
            if receipt is not None:
                raise RuntimeError('试跑只允许一次调用。')
            receipt = run / 'execution.json'
            try:
                return candidate_provider.invoke(prompt, schema, config, run, **kwargs)
            finally:
                if receipt.is_file():
                    print(f'回执：{receipt}')
                    usage = live.read_json(receipt, {}).get('usage') or {}
                    print(f"用量：输入 {usage.get('prompt_tokens', '未知')}，输出 {usage.get('completion_tokens', '未知')} Token。")

        record = live.generate(root, item, item['_revision'], invoke=invoke_once,
                               single_call=True, model_choice_override=args.model)
        print(f"核心判断：{record['thesis']['title']}")
        for section in record['sections']:
            print(f"· {section['heading']}")
    except (OSError, ValueError, RuntimeError) as ex:
        parser.exit(1, f'试跑未完成：{ex}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
