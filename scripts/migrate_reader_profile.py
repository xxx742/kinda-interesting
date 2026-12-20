"""One-time, idempotent migration to set reader_profile in a new Research Focus version.

Usage:
    python3.13 scripts/migrate_reader_profile.py --profile "Your reading interests" [--data private-data]
"""
import argparse
import datetime
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from paths import DATA_ROOT

import research_focus  # noqa: E402

def migrate(data_dir: Path, reader_profile: str) -> dict:
    data_dir = Path(data_dir)
    current = research_focus.load(data_dir)
    if current is None:
        return {'status': 'SKIPPED', 'reason': 'no_research_focus'}
    if (current.get('reader_profile') or '').strip() == reader_profile.strip():
        return {'status': 'ALREADY_MIGRATED', 'rf_version': current['rf_version']}
    ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup_dir = data_dir / 'backups' / f'research-focus-{ts}'
    src_dir = research_focus.folder(data_dir)
    if src_dir.is_dir():
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src_dir, backup_dir)
    updated = research_focus.save_edit(
        data_dir,
        {'action': 'profile', 'reader_profile': reader_profile},
        agent_test=False,
    )
    return {
        'status': 'MIGRATED',
        'rf_version': updated['rf_version'],
        'parent_version': updated['parent_version'],
        'backup_dir': str(backup_dir),
    }


def main():
    parser = argparse.ArgumentParser(description='Migrate reader_profile into Research Focus.')
    parser.add_argument('--data', default=str(DATA_ROOT), help='Path to private-data directory')
    parser.add_argument('--profile', required=True, help='Reading interests to record')
    args = parser.parse_args()
    result = migrate(Path(args.data), args.profile)
    print(result)


if __name__ == '__main__':
    main()
