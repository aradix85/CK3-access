r"""After a patch: the harvest of the last version beside that of this one, a sentence per window.

Usage:  python -m tools.ck3.compare <folder of the old harvest>
        python -m tools.ck3.compare <folder of the old harvest> --set-aside <window> ...
        python -m tools.ck3.compare <folder of the old harvest> --put-back <window> ...
        python -m tools.ck3.compare <folder of the old harvest> --again <pid> [<window> ...]

A patch changes windows, and which ones only the game can say: laid against the files of 1.21,
the harvest of 1.20 pointed at fifteen windows by their texts and at more by their structure, with
no score per window from before to hold it against (24 November 2026). So a window is opened
again along the route its old record keeps, and the two records are laid side by side.

**What is compared is the names**, the distinct names of the widgets in the window. A name comes
from a gui file, so it is the same on every state and every date; a text is not, and neither is
how many rows a list has. A window the patch left alone carries the names it carried.

`--set-aside` moves the old record of each window named, with its capture, out of the harvest into
the folder, where it is the baseline: the rounds of `harvest` skip a window that has a record, and
`hand` puts one it replaces into a folder of its own date. A record already in the folder is never
written over.

`--again` does the round for the state that is loaded: every record of an older build whose player
is the one being played now, or every window named, also one with a record of this build, is set
aside and its window opened again along the route the record names - a key, a click or a chain through `harvest`, a hand route through `hand`, its source on
the key the map names now. A route that opens nothing is said with its reason and the window gets
the record it had back (`put_back`), so the comparison says `waiting` for it: a state that lacks
what the window asks is no route the patch broke. What the clock brought up, what stood open
already and a step taken with the real mouse cannot be walked again; those are listed and left in
place. `--put-back` moves the old record of each window named back by hand.

Without either, every record of the folder that came from a player route is compared with the
record the harvest holds now, and the outcome goes to `reports\compare.json`. A window the map no
longer knows is `gone`: 1.21 renamed the succession law window.
"""
import contextlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping

from product import paths
from product.derivation import offsets
from product.disk import guimap
from product.engine import click
from product.model import records
from product.voice import terminal
from tools.ck3 import gamecontrol, hand, harvestrecord

REPORT = os.path.join(paths.REPORTS, 'compare.json')
SHOWN = 6           # names a sentence spells out before it only counts


def names(record: Mapping[str, object]) -> set[str]:
    """Every distinct name a widget of this window carries."""
    tree: list[dict[str, object]] = record['tree']  # type: ignore[assignment]
    return {str(widget['name']) for widget in tree if widget['name']}


def _listed(found: set[str]) -> str:
    first = sorted(found)[:SHOWN]
    return ', '.join(first) + (f' and {len(found) - SHOWN} more' if len(found) > SHOWN else '')


def verdict(old: Mapping[str, object], new: Mapping[str, object] | None) -> tuple[str, str]:
    """(kind, sentence) for one window: `waiting` while no record of another build stands beside
    the old one, `lost` when its route no longer opens it, `same` or `changed` by its names."""
    if new is None or new.get('exe') == old['exe']:
        return 'waiting', 'not opened again on this build yet'
    if not new['opened']:
        return 'lost', f"the route no longer opens it: {new['reason']}"
    route = '' if new['route'] == old['route'] else f"; opened by {new['route']}, was {old['route']}"
    was, now = names(old), names(new)
    if was == now:
        return 'same', f'the same {len(now)} names' + route
    parts = []
    if now - was:
        parts.append(f'{len(now - was)} names new ({_listed(now - was)})')
    if was - now:
        parts.append(f'{len(was - now)} gone ({_listed(was - now)})')
    return 'changed', f"{', '.join(parts)}, {len(was & now)} kept" + route


def set_aside(folder: str, windows: list[str]) -> None:
    """Move the record and the capture of each window from the harvest into `folder`."""
    os.makedirs(folder, exist_ok=True)
    for window in windows:
        for suffix in ('.json', '.jpg'):
            source = os.path.join(harvestrecord.OUT, window + suffix)
            target = os.path.join(folder, window + suffix)
            if os.path.exists(target):
                raise SystemExit(f'{target} exists already: a baseline is never written over')
            if os.path.exists(source):
                shutil.move(source, target)
            elif suffix == '.json':
                raise SystemExit(f'the harvest holds no record of {window}')
        print(f'{window}: set aside')


def put_back(folder: str, windows: list[str]) -> None:
    """Move the record and the capture of each window from `folder` back into the harvest.

    **A window keeps the record it has until a newer one replaces it** (her decision, 4 December
    2026): a record is a capture for listening and for checking, not upkeep a patch demands, so
    one whose route opened nothing on the state at hand goes back. Until that day such a window
    stood as still to do, 26 of them after the round of 1.21, each recorded on 1.20 along a
    player's route. It goes over the refusal a round left, never over a record that opened."""
    for window in windows:
        target = os.path.join(harvestrecord.OUT, window + '.json')
        if os.path.exists(target) and json.loads(pathlib.Path(target).read_text(encoding='utf-8'))['opened']:
            raise SystemExit(f'the harvest holds a record of {window} that opened: it is not written over')
        for suffix in ('.json', '.jpg'):
            source = os.path.join(folder, window + suffix)
            if os.path.exists(source):
                os.replace(source, os.path.join(harvestrecord.OUT, window + suffix))
            elif suffix == '.json':
                raise SystemExit(f'{folder} holds no record of {window}')
        print(f'{window}: put back')


def compared(folder: str) -> dict[str, tuple[str, str]]:
    """Window -> (kind, sentence), for every record of `folder` that came from a player route."""
    now = harvestrecord.records_on_disk()
    mapped = json.loads(pathlib.Path(harvestrecord.MAP).read_text(encoding='utf-8'))['windows']
    out = {}
    for path in sorted(pathlib.Path(folder).glob('*.json')):
        old = json.loads(path.read_text(encoding='utf-8'))
        if not harvestrecord.player_route(old):
            continue
        # A window the map of this build does not know has no route to try: the patch took it away.
        out[str(old['window'])] = (verdict(old, now.get(old['window'])) if old['window'] in mapped else
                                   ('gone', 'the game no longer has a window of this name'))
    return out


def commands(old: Mapping[str, object], mapped: Mapping[str, Mapping[str, object]]) -> list[str] | None:
    """The arguments that open this record's window again along its own route, after
    `python -m tools.ck3.<first> <pid>`; None for a route no tool can walk again.

    **A hand route opens its source on the key the map names now**, not the one in the record: 1.21
    moved the court to F6 and the decisions to F9, and a route of 1.20 says F5 and F8."""
    window, route = str(old['window']), str(old['route'])
    kind = route.split(' ')[0]
    if kind == 'shortcut':
        # A window whose key the patch took away has only its button left, as the activity list
        # of 1.21; without a key `harvest` would build it through the console, with no data in it.
        return ['harvest', window] if mapped.get(window, {}).get('shortcut') else ['harvest', '--click', window]
    if kind == 'click':
        return ['harvest', '--click', window]
    if kind == 'chain':
        # The chain round is asked for a view where the record came up along one: the files name
        # the view a button opens, and which window stands behind it only a round sees.
        views: list[str] = old.get('views') or []  # type: ignore[assignment]
        return ['harvest', '--chain', *(views or [window])]
    walked = hand.route_of(route, window)
    if walked is None:
        return None
    source, how, steps = walked
    key_now = mapped.get(source, {}).get('shortcut')
    if key_now and not how.startswith(('button:', 'event:')):
        how = str(key_now)
    return ['hand', source, how, *(f'{step}={target}' if target else step for step, target in steps)]


def again(folder: str, pid: int, wanted: list[str]) -> None:
    """Set aside and open again every record of an older build that the player loaded now made.

    Two passes, so that a round that stopped goes on where it was: first every such record still in
    the harvest goes aside, then every record of this player in the folder whose window has no
    record yet is opened again. A window that was refused is tried again only when it is named.
    **Everything is loaded once per kind of route**: one round of `harvest` for the keys, one for
    the clicks, the hand routes in this process, and one round for the chains, which go last
    because one whose source this state cannot open costs minutes. Started once per window the
    round spent a minute of every eighty seconds loading (24 November 2026)."""
    mapped = json.loads(pathlib.Path(harvestrecord.MAP).read_text(encoding='utf-8'))['windows']
    player = records.player(pid)[1]
    build = offsets.build_key()
    left = []
    for window, old in sorted(harvestrecord.records_on_disk().items()):
        if not harvestrecord.player_route(old) or old['player_name'] != player:  # type: ignore[typeddict-item]
            continue
        # A record of this build is opened again only when its window is named: that is how a
        # record is renewed once the harvest writes a field it did not, as the state of a switch
        # since 11 December 2026.
        if window not in wanted and (wanted or old['exe'] == build):  # type: ignore[typeddict-item]
            continue
        if window in mapped and commands(old, mapped) is None:
            left.append(f"{window}: {old['route']}")  # type: ignore[typeddict-item]
        else:
            set_aside(folder, [window])
    todo: list[tuple[list[str], str]] = []
    for path in sorted(pathlib.Path(folder).glob('*.json')):
        old = json.loads(path.read_text(encoding='utf-8'))
        window = str(old['window'])
        if not harvestrecord.player_route(old) or old['player_name'] != player or window not in mapped:
            continue
        if wanted and window not in wanted:
            continue
        target = os.path.join(harvestrecord.OUT, window + '.json')
        if os.path.exists(target):
            if window not in wanted or json.loads(pathlib.Path(target).read_text(encoding='utf-8'))['opened']:
                continue
            os.remove(target)
        arguments = commands(old, mapped)
        if arguments is not None:
            todo.append((arguments, window))
    said: list[str] = []
    for flag in ('', '--click'):
        names = [window for arguments, window in todo if arguments[0] == 'harvest' and arguments[1:-1] == [flag][:bool(flag)]]
        if names:
            said += _round(['harvest', *[flag][:bool(flag)], *names], pid)
    by_hand = [(arguments, window) for arguments, window in todo if arguments[0] == 'hand']
    if by_hand:
        game = gamecontrol.Game(pid)
        click.game_classes = game.window_classes
        tables = guimap.tables()
        for arguments, window in by_hand:
            if os.path.exists(os.path.join(harvestrecord.OUT, window + '.json')):
                continue                    # an earlier route of this round brought it up already
            steps = [(step, target) for step, _, target in (part.partition('=') for part in arguments[3:])]
            heard = io.StringIO()
            try:
                with contextlib.redirect_stdout(heard):
                    hand.along(pid, game, mapped, tables, arguments[1], arguments[2], steps)
            except SystemExit as why:
                heard.write(f'\nstopped: {why}')
            lines = [line.strip() for line in heard.getvalue().splitlines() if line.strip()]
            print(f"{window}: {lines[-1] if lines else 'it said nothing'}", flush=True)
            said.append(f"{window}: {' / '.join(lines[-2:])}")
            if any('did not come back' in line for line in lines):
                raise SystemExit(f'stopping after {window}: the state did not come back')
    chains = [name for arguments, _ in todo if arguments[:2] == ['harvest', '--chain'] for name in arguments[2:]]
    said += chain_rounds(chains, lambda asked: _round(['harvest', '--chain', *asked], pid))
    # A window whose route brought up no record keeps the one it had, with the reason said here:
    # the line of its own route, the refusal a round of `harvest` wrote, or a round that stopped.
    kept = []
    for arguments, window in todo:
        target = os.path.join(harvestrecord.OUT, window + '.json')
        now = json.loads(pathlib.Path(target).read_text(encoding='utf-8')) if os.path.exists(target) else None
        if now and now['opened']:
            continue
        # A hand route's own line starts with its window; another route's line can name it on the way.
        about = ([line for line in said if line.startswith(f'{window}: ')]
                 or [line for line in said if any(mentions(line, name) for name in (window, *arguments[2:]))])
        kept.append(f"{window}: {about[-1] if about else now['reason'] if now else 'the round stopped before it'}")
        with contextlib.redirect_stdout(io.StringIO()):
            put_back(folder, [window])
    print(f'\ndid not open again and keep the record they had, {len(kept)}:')
    for line in kept:
        print('  ' + line)
    print(f'\nnot walked again, {len(left)}:')
    for line in left:
        print('  ' + line)


def mentions(line: str, name: str) -> bool:
    """Does this line of a round name this window or view, and not one whose name ends in it?

    `accolade_view` got the reason of `create_accolade_view`, which had opened (26 November 2026)."""
    return re.search(rf'(?<!\w){re.escape(name)}(?!\w)', line) is not None


def chain_rounds(chains: list[str], one_round: Callable[[list[str]], list[str]]) -> list[str]:
    """Every line the chain rounds said: what a round did not mention is asked again, while that
    list shrinks.

    A chain two steps deep finds its source by the view in that source's record, and the source's
    record went aside with the rest, so a round has no route for it until a round before wrote the
    source anew: on Ghur the three filters of the tax windows were never tried (24 November 2026).
    """
    said: list[str] = []
    while chains:
        heard = one_round(chains)
        said += heard
        silent = [name for name in chains if not any(mentions(line, name) for line in heard)]
        if len(silent) == len(chains):
            break
        chains = silent
    return said


def _round(arguments: list[str], pid: int) -> list[str]:
    """One round of a tool in a process of its own, every window of its kind in it: its lines are
    passed on as they come, and handed back."""
    said = []
    with subprocess.Popen([sys.executable, '-u', '-m', f'tools.ck3.{arguments[0]}', str(pid), *arguments[1:]],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                          errors='replace', cwd=paths.PROJECT) as running:
        for line in running.stdout or []:
            if line.strip() and 'RapidOCR' not in line:
                print(line.rstrip(), flush=True)
                said.append(line.strip())
    return said


def main() -> None:
    terminal.utf8()
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    folder = os.path.abspath(sys.argv[1])
    if sys.argv[2:3] == ['--set-aside']:
        set_aside(folder, sys.argv[3:])
        return
    if sys.argv[2:3] == ['--put-back']:
        put_back(folder, sys.argv[3:])
        return
    if sys.argv[2:3] == ['--again']:
        again(folder, int(sys.argv[3]), sys.argv[4:])
        return
    found = compared(folder)
    counts: dict[str, int] = {}
    for window, (kind, sentence) in found.items():
        counts[kind] = counts.get(kind, 0) + 1
        if kind != 'waiting':
            print(f'{window}: {sentence}')
    report = {'baseline': os.path.basename(folder), 'counts': counts,
              'windows': {window: {'kind': kind, 'says': sentence} for window, (kind, sentence) in found.items()}}
    pathlib.Path(REPORT).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"\n{len(found)} windows in the baseline: " + ', '.join(f'{count} {kind}' for kind, count in sorted(counts.items())))
    print(f'written to {os.path.relpath(REPORT, paths.PROJECT)}')


if __name__ == '__main__':
    main()
