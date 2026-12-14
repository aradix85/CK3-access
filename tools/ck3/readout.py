"""Prints the lines a harvested window says, or those of the window on top of the running game.

Usage:  python -m tools.ck3.readout [<window> ...]
        python -m tools.ck3.readout <pid> [<window>] --live [--speak]

Without `--live` it reads harvested windows, `ingame_resign_confirmation` when none is named.
With `--live` it reads the window on top unless one is named, and `--speak` also says the
lines through NVDA.
"""
import json
import os
import sys
import time

from product import paths
from product.disk import guimap
from product.engine import recorded
from product.reading import reading, topwindow, units
from product.voice import speech


class Harvest(recorded.Record):
    """A harvested window as this module reads it: its widgets and the drawing area it was taken on."""
    size: list[int]


NO_STATE = ('This recording keeps no state of a switch: '
            'in the game checked, not checked and selected are said here as well.')
NO_KEYS = ('This recording keeps no shortcuts: '
           'in the game a button says its key here as well.')
# What a record made before a day does not carry, by the field it lacks: the state of a switch
# since 11 December 2026, the shortcut of a button since 12 December 2026.
NOT_KEPT = {'frame': NO_STATE, 'shortcut': NO_KEYS}


def not_kept(record: Harvest) -> list[str]:
    """What this record does not carry that the game says, as sentences for whoever listens."""
    return [sentence for field, sentence in NOT_KEPT.items() if not any(field in node for node in record['tree'])]


def read(window: str, tables: guimap.Tables | None = None) -> tuple[list[reading.Line], list[str]]:
    """One harvested window as the lines it says, and what its record does not keep (`not_kept`),
    stopping with a sentence on a window the harvest could not open."""
    with open(os.path.join(paths.HARVEST, window + '.json'), encoding='utf-8') as handle:
        loaded = json.load(handle)
    if not loaded['opened']:
        raise SystemExit(f'{window} was not opened in the harvest, so there is nothing to read')
    record: Harvest = loaded
    width, height = record['size']
    lines = reading.sentences(units.units(window, tables or guimap.tables(), record, (width, height)), window)
    return lines, not_kept(record)


def main() -> None:
    windows = [name for name in sys.argv[1:] if not name.startswith('--')]
    aloud = '--speak' in sys.argv
    if aloud:
        speech.aloud()

    if '--live' in sys.argv:
        pid = int(windows[0])
        name, lines, _, _ = topwindow.live(pid, windows[1] if len(windows) > 1 else None)
        if name is None:
            print('no window is drawn')
            return
        print(f'{name}, {len(lines)} lines')
        for line in lines:
            print(f"    {line['say']!s:<60} {line['explain'] or ''}")
        if aloud:
            for line in lines:
                speech.output(line['say'], speech.QUEUE)
        return

    if not windows:
        windows = ['ingame_resign_confirmation']

    start = time.time()
    tables = guimap.tables()
    print(f'the templates of the gui files, once: {time.time() - start:.1f} s')

    for window in windows:
        start = time.time()
        lines, missing = read(window, tables)
        print(f'\n{window}, {len(lines)} lines, {time.time() - start:.2f} s')
        for sentence in missing:
            print(f'    {sentence}')
        for line in lines:
            print(f"    {line['say']!s:<60} {line['explain'] or ''}")
        if aloud:
            for say in missing + [line['say'] for line in lines]:
                speech.output(say, speech.QUEUE)


if __name__ == '__main__':
    main()
