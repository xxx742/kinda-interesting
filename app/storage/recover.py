"""Reconcile the existing local mirror with the canonical files."""

import argparse
import sqlite3

from .library import repair


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', default='private-data')
    args = parser.parse_args()
    try:
        counts = repair(args.data)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f'SQLite recovery failed: {exc}\n')
    print(f"Recovered: {counts['import_contents']} changed imports, "
          f"{counts['import_signatures']} signature updates, {counts['research_files']} research files")


if __name__ == '__main__':
    main()
