#!/usr/bin/env python3
"""One anonymous GET; stdout only. No Workspace imports or user-state writes."""
import argparse
import datetime
import json
import subprocess
import sys
import urllib.parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--window', choices=['24h', '7d'], default='24h')
    parser.add_argument('--mode', choices=['selected', 'all'], default='selected')
    parser.add_argument('--limit', type=int, choices=range(1, 31), default=10)
    parser.add_argument('--query')
    args = parser.parse_args()
    params = dict(window=args.window, mode=args.mode, limit=args.limit)
    if args.query:
        if not 2 <= len(args.query.strip()) <= 200:
            parser.error('query must contain 2–200 characters')
        params['q'] = args.query.strip()
    url = 'https://aihot.news/api/v1/items?' + urllib.parse.urlencode(params)
    result = subprocess.run(
        ['curl', '--fail', '--silent', '--show-error', '--compressed',
         '--max-time', '25', '--max-filesize', '2097152',
         '--proto', '=https', '-A', 'aihot-api/2.0.0', url],
        capture_output=True, timeout=30, check=True,
    )
    data = json.loads(result.stdout)
    if data.get('schemaVersion') != 1 or not isinstance(data.get('items'), list):
        raise ValueError('Unexpected AIHOT schema; no output promoted')
    for item in data['items']:
        if not all(item.get(k) for k in ['id', 'title', 'links', 'source']):
            raise ValueError('Missing provenance; no output promoted')
    json.dump(dict(retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   request_url=url, evidence_status='AIHOT_AGGREGATE_UNVERIFIED_ORIGINALS',
                   response=data), sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
