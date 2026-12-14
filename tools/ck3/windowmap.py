"""Phase 0 of the sweep: which window opens by which route, written to reports/windows.json.

Usage:  python -m tools.ck3.windowmap <pid> [<count> | <window> <window> ...]
        python -m tools.ck3.windowmap <pid> --keys
        python -m tools.ck3.windowmap <pid> --modified-keys
        python -m tools.ck3.windowmap --window-keys
        python -m tools.ck3.windowmap <pid> --window-keys <window>[=<key | button:name | event:id>] ...

The full round needs -debug_mode for the console, and a count or a list of windows makes it a
trial written beside the map. `--keys` and `--modified-keys` run only the key round on the bare
screen and add the windows it opens to the map. `--window-keys` without a game prints which keys
the windows declare and which only change the view; with one it presses them (`keyround`).
"""
import collections
import json
import os
import sys
import time

from product import paths
from product.derivation import offsets
from product.disk import guimap
from product.voice import terminal
from tools.ck3 import gamecontrol, keyround, shortcutround, windowkeys, windowroutes


def create_round(game: gamecontrol.Game, windows: dict[str, windowroutes.OnDisk], limit: int | None = None) -> dict[str, windowroutes.Route]:
    """Tries every window with GUI.CreateWidget, and clears it again at once.

    Without clearing, the tree grew from 84,000 to 145,000 nodes with 167 windows drawn
    (23 August 2026)."""
    out: dict[str, windowroutes.Route] = {}
    names = sorted(windows)[:limit] if limit else sorted(windows)
    nodes, counts, drawn = game.state(game.set_console(True))
    previous = len(nodes)
    for i, window in enumerate(names, 1):
        path = windows[window]['file']
        started = time.time()
        messages = game.command(f'GUI.CreateWidget {path} {window}', nodes)
        nodes, after_count, after_drawn = game.state()
        added = after_count.get(window, 0) - counts.get(window, 0)
        row: windowroutes.Route = {'file': path,
               'created': added > 0,
               'drawn': window in (after_drawn - drawn),
               # Keep whole messages and do not filter: an empty message on a failure is
               # itself a finding, and it disappears if you sieve on a word.
               'message': ' | '.join(m[-160:] for m in messages)[:400]}
        if added > 0:
            before_cleanup = len(nodes)
            game.command('GUI.ClearWidgets', nodes)
            nodes, counts, drawn = game.state()
            # Compare against the state from just before this window, not against a fixed
            # baseline: the latter made the flag cumulative, so 56 windows reported "not
            # cleaned up" while the real drift was two nodes per window.
            row['cleaned_up'] = len(nodes) <= previous + 40
            row['nodes_added'] = len(nodes) - previous
            if not row['cleaned_up']:
                print(f'  NOTE: {window} left {int(len(nodes) - previous)} nodes behind (was {int(before_cleanup)}, now {len(nodes)})')
        else:
            counts, drawn = after_count, after_drawn
            row['cleaned_up'] = None
            row['nodes_added'] = len(nodes) - previous
        previous = len(nodes)
        row['seconds'] = round(time.time() - started, 1)
        out[window] = row
        print(f"{int(i):3d}/{len(names)} {row['seconds']:5.1f}s {window[:40]!s:<40} created {row['created']!s:<5} drawn {row['drawn']!s:<5} cleaned up {row['cleaned_up']!s:<5} {row['message'][-50:]}")
    return out


def unmapped(pid: int, game: gamecontrol.Game | None = None) -> tuple[list[str], collections.Counter[str], list[str]]:
    """(windows the running game built that the gui files do not declare, the live names, the
    declared names this state did not build).

    On the Nobatia state 31 of 206 window names were unknown before the type-declared shape
    counted (20 September 2026)."""
    game = game or gamecontrol.Game(pid)
    nodes = game.tree()
    live = collections.Counter(node[6] for node in nodes.values()
                               if node[0] in game.window_classes and node[6])
    known = guimap.windows()
    return (sorted(n for n in live if n not in known), live,
            sorted(n for n in known if n not in live))


def main() -> None:
    if sys.argv[1:] == ['--window-keys']:
        windowkeys.window_keys_plan()
        return
    pid = int(sys.argv[1])
    rest = sys.argv[2:]
    if rest[:1] == ['--window-keys']:
        given = [name.partition('=') for name in rest[1:]]
        by_hand = {name: windowroutes.pressed(how) for name, _, how in given if how}
        windowkeys.store_window_keys(pid, keyround.window_keys_round(gamecontrol.Game(pid), [name for name, _, _ in given], by_hand))
        return
    if rest == ['--keys']:
        shortcutround.keys_only(pid)
        return
    if rest == ['--modified-keys']:
        shortcutround.keys_only(pid, modified=True)
        return
    limit = int(rest[0]) if rest and rest[0].isdigit() else None
    chosen = [name for name in rest if not name.isdigit()]
    windows = windowroutes.windows_on_disk()
    with_console = {name: row for name, row in windows.items() if row['console']}
    if chosen:
        # **A trial run names its windows.** Taking the first five of the list takes the five
        # easiest, which is how a round of ten once finished without a complaint while all ten
        # had failed. The hard cases go in by hand.
        missing = [name for name in chosen if name not in with_console]
        if missing:
            raise SystemExit('no console route for: {}'.format(', '.join(missing)))
        with_console = {name: with_console[name] for name in chosen}
    print(f"windows on disk: {len(windows)}, of which {int(sum(1 for r in windows.values() if r['console']))} have a console route; trying {len(with_console)}")

    game = gamecontrol.Game(pid)
    print('shortcuts:')
    shortcuts = shortcutround.shortcut_round(game)
    print(f'windows with a shortcut: {len(shortcuts)}')

    print('GUI.CreateWidget:')
    created = create_round(game, with_console, limit)

    game.set_console(False)
    mapped: dict[str, windowroutes.Route] = {}
    for name, row in windows.items():
        out: windowroutes.Route = {'file': row['file'], 'shape': row['shape'], 'console': row['console'],
                      'shortcut': shortcuts.get(name)}
        if name in created:
            out.update(created[name])
        elif not row['console']:
            # Not a failure and not written down as one: the route does not exist for this shape.
            out['created'] = None
            out['reason'] = ('declared as a {} inside a types block, where GUI.CreateWidget '
                             'does not look'.format(row['shape']))
        mapped[name] = out
    result: windowroutes.WindowMap = {'measured': time.strftime('%Y-%m-%d %H:%M'), 'exe': offsets.build_key(), 'windows': mapped}
    target = os.path.abspath(windowroutes.OUT if not (chosen or limit) else os.path.join(paths.WORK, 'windows_trial.json'))
    if chosen or limit:
        print('a trial run does not overwrite the map; writing the trial beside it')
    with open(target, 'w', encoding='utf-8') as file:
        json.dump(result, file, ensure_ascii=False, indent=1, sort_keys=True)

    ok = sum(1 for v in mapped.values() if v.get('created'))
    drawn = sum(1 for v in mapped.values() if v.get('drawn'))
    no_route = sum(1 for v in mapped.values() if not v['console'])
    print(f'\ncreated {int(ok)}, of those drawn {int(drawn)}, with shortcut {len(shortcuts)}, no console route {int(no_route)}, out of {len(windows)}')
    print(f'written: {target}')


if __name__ == '__main__':
    terminal.utf8()
    main()
