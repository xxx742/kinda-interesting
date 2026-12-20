"""Compare the live E2 SQLite and canonical JSON views without writing data."""
import argparse
import sqlite3
from pathlib import Path

import reading_record_live
import source_favorites
import source_retraction
import youdianyisi_cards
import youdianyisi_net2
import youdianyisi_service
import youdianyisi_store
from .library import checked
from .research import CARD_HISTORY, RECORD_HISTORY, documents, using


def history(root, pattern):
    paths = documents(root, pattern)
    return {p.name: youdianyisi_store.read_json(p) for p in (sorted(root.glob(pattern)) if paths is None else paths)}


def snapshot(root):
    net = youdianyisi_net2.net2_view(root)
    del net['meta']['generated_at']  # Request clock; all persisted timestamps still compare.
    raw_cards = {path.name: youdianyisi_store.read_json(path) for path in youdianyisi_cards.card_files(root)}
    keys = {card['key'] for card in raw_cards.values() if card}
    return {'net2': net,
            'raw_cards': raw_cards,
            'cards': {key: youdianyisi_service.card_public(youdianyisi_cards.cards_for(root, key)) for key in sorted(keys)},
            'card_history': history(root, CARD_HISTORY),
            'reading_history': history(root, RECORD_HISTORY),
            'favorites': source_favorites.load(root),
            'retractions': source_retraction._records(root),
            'reading_records': {p.name: reading_record_live.read_json(p, None) for p in reading_record_live.record_files(root)}}


def compare(root):
    with checked(root) as (db, reason, _):
        if db is None:
            raise RuntimeError(f'sqlite unavailable ({reason}); rebuild the database before comparing')
        original = snapshot(root)
        with using(root, db):
            mirrored = snapshot(root)
    differences = ['net2'] if original['net2'] != mirrored['net2'] else []
    counts = {}
    for field in ('raw_cards', 'cards', 'card_history', 'favorites', 'retractions', 'reading_records', 'reading_history'):
        keys = original[field].keys() | mirrored[field].keys()
        counts[field] = len(keys)
        differences.extend(f'{field}:{key}' for key in sorted(keys)
                           if key not in original[field] or key not in mirrored[field]
                           or original[field][key] != mirrored[field][key])
    return counts, differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', default='private-data')
    args = parser.parse_args()
    try:
        counts, differences = compare(Path(args.data).resolve())
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(2, f'Shadow compare blocked: {exc}\n')
    print(f"net2 | {counts['raw_cards']} stored cards / {counts['cards']} sources | "
          f"{counts['favorites']} favorites | {counts['retractions']} retractions | "
          f"{counts['reading_records']} reading records | {counts['card_history']} archived cards / "
          f"{counts['reading_history']} archived reading records | {len(differences)} differences")
    for difference in differences:
        print(difference)
    return bool(differences)


if __name__ == '__main__':
    raise SystemExit(main())
