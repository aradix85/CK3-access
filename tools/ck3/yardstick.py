r"""Writes what the reading rule says over every harvested window to one file, and compares two such files.

Usage:
    python -m tools.ck3.yardstick write <file>
    python -m tools.ck3.yardstick compare <old file> <new file>

A refactor writes the file before its change and after it, and the two must be the same line for
line; the C++ reader is held to the same file later (`BRIEF.md`, TE DOEN, de code ordenen).

**What a window writes.** A line `window <name>`, then one row per thing the reader takes from
the record, in the reader's order: `kept` for each sentence on what the record does not keep
(`readout.not_kept`), then `stop` or `line` for each line it says, `stop` where a jump lands
(`reading.stops`), with every field of the line as JSON. A record the harvest could not open has no
window and writes nothing. The shortcuts the help names are left out: no record keeps them
(measured 13 December 2026, 0 over the 271 windows).
"""
import difflib
import glob
import json
import os
import pathlib
import sys

from product import paths
from product.disk import guimap
from product.reading import reading, units
from product.voice import terminal
from tools.ck3 import readout


def rows(record: readout.Harvest, window: str, tables: guimap.Tables) -> list[str]:
    """The rows one harvested window writes, in the reader's order."""
    area = (record['size'][0], record['size'][1])
    lines = reading.sentences(units.units(window, tables, record, area), window)
    stops = set(reading.stops(lines, record))
    out = [f'kept {sentence}' for sentence in readout.not_kept(record)]
    return out + [('stop ' if index in stops else 'line ') + json.dumps(line, sort_keys=True, ensure_ascii=False)
                  for index, line in enumerate(lines)]


def write(path: str) -> int:
    """Write the rows of every opened record of the harvest to `path`, and return how many windows."""
    tables = guimap.tables()
    count = 0
    with open(path, 'w', encoding='utf-8', newline='\n') as out:
        for name in sorted(glob.glob(os.path.join(paths.HARVEST, '*.json'))):
            record = json.loads(pathlib.Path(name).read_text(encoding='utf-8'))
            if not record['opened']:
                continue
            window = os.path.basename(name)[:-len('.json')]
            out.write(f'window {window}\n')
            out.writelines(row + '\n' for row in rows(record, window, tables))
            count += 1
    return count


def windows(path: str) -> dict[str, list[str]]:
    """The rows of a written file, by window."""
    found: dict[str, list[str]] = {}
    rows_of: list[str] = []
    for row in pathlib.Path(path).read_text(encoding='utf-8').splitlines():
        if row.startswith('window '):
            rows_of = found[row[len('window '):]] = []
        else:
            rows_of.append(row)
    return found


def compare(old: str, new: str) -> int:
    """Print every window and row the two files differ in, then the totals; return how many windows differ."""
    before, after = windows(old), windows(new)
    differ = 0
    changed = 0
    for window in sorted(before.keys() | after.keys()):
        if window not in after or window not in before:
            print(f'{window}: only in {old if window in before else new}')
            differ += 1
            continue
        diff = [row for row in difflib.unified_diff(before[window], after[window], lineterm='', n=0)
                if row[:1] in '+-' and not row.startswith(('---', '+++'))]
        if diff:
            print(f'{window}:')
            for row in diff:
                print(f'    {row}')
            differ += 1
            changed += len(diff)
    total = len(before.keys() | after.keys())
    print(f'{total - differ} of the {total} windows are the same; {changed} rows differ in {differ} windows.')
    return differ


def main() -> None:
    terminal.utf8()
    if sys.argv[1:2] == ['write'] and len(sys.argv) == 3:
        print(f'{write(sys.argv[2])} windows written to {sys.argv[2]}')
    elif sys.argv[1:2] == ['compare'] and len(sys.argv) == 4:
        sys.exit(1 if compare(sys.argv[2], sys.argv[3]) else 0)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
