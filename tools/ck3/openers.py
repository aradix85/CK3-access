"""Which button opens which window: presses every button whose onclick only opens a view, or whose
shortcut names a window, and writes reports/openers.json.

Nothing on disk binds a view to a window: the nine view names whose window was known appear in
the gui files only as textures, widget names and tooltips (25 August 2026).

Usage:  python -m tools.ck3.openers <pid> [--beside | <button> <button> ...]
        python -m tools.ck3.openers <pid> --chain <window> <target>

With button names or `--beside` it is a trial, written beside the map; `--chain` is one chain
step by hand in a window that is already open. It runs without -debug_mode.
"""
import json
import os
import sys
import time

from product import paths
from product.disk import guimap
from product.engine import click, geometry, widgettree
from product.voice import terminal
from tools.ck3 import buttonpress, chaingoals, gamecontrol, viewbuttons
from tools.ck3.roundguard import free_memory, game_date, require_pause

USAGE = ('usage: python -m tools.ck3.openers <pid> [--beside | <button> <button> ...], '
         'or <pid> --chain <window> <target>')


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(USAGE)
    pid = int(sys.argv[1])
    game = gamecontrol.Game(pid)
    click.game_classes = game.window_classes
    require_pause(game)
    if game.console_open():
        game.set_console(False)

    rows = viewbuttons.buttons_on_disk()
    wanted = [a for a in sys.argv[2:] if not a.startswith('--')]
    trial = bool(wanted) or '--beside' in sys.argv[2:]
    if wanted:
        missing = sorted(set(wanted) - {r['widget'] for r in rows})
        if missing:
            raise SystemExit('not a button on disk that only opens a view: {}'.format(', '.join(missing)))
        rows = [r for r in rows if r['widget'] in wanted]
    target = (os.path.join(paths.WORK, 'openers_trial.json') if trial else viewbuttons.OUT)
    baseline = game.bare()
    nodes = game.tree()
    date = game_date(nodes)
    print(f'{len(rows)} buttons on disk open nothing but a view; fields {game.why}, date {date}, free memory {free_memory():.1f} GB')

    by_name: dict[str, list[int]] = {}
    for address, k in nodes.items():
        if k[6]:
            by_name.setdefault(k[6], []).append(address)
    scales = geometry.scales_for(list(nodes))
    classes = widgettree.class_map(pid, {a: k[0] for a, k in nodes.items()})

    print('\nphase one: what is reachable without opening anything first')
    for number, row in enumerate(rows, 1):
        here = buttonpress.trigger_spots(row, by_name.get(row['widget'], []), nodes)
        if not here:
            row['reason'] = 'not in the tree from a neutral state'
        elif len(here) > 1:
            # A name that several widgets carry is not automatically hopeless: most of those
            # copies sit inside a window that is shut, and one of them is the button on screen.
            # Measured 28 August 2026 over the fourteen ambiguous names: filtering on what is
            # really drawn leaves exactly one for `ledger_window` and `confederation_button`,
            # nothing for eleven others, and for `create_faith` it correctly leaves nothing where
            # alpha alone would have offered a button inside a closed window.
            usable = [a for a in here if click.on_screen(a, nodes, scales, classes) is None]
            if len(usable) == 1:
                buttonpress.try_button(game, row, usable[0], nodes, scales, classes, baseline, date,
                           number, len(rows), 'the screen')
            else:
                row['reason'] = (f'{len(here)} widgets carry this name and {len(usable)} of them are on screen')
        else:
            buttonpress.try_button(game, row, here[0], nodes, scales, classes, baseline, date,
                       number, len(rows), 'the screen')
        if row.get('opens') is None:
            row['opens'] = None

    doors: dict[str, str] = {}
    for row in rows:
        opens = row.get('opens')
        if opens and len(opens) == 1:
            doors.setdefault(opens[0], row['widget'])
    print(f'\nphase two: {len(doors)} windows can be opened first, then looked inside')

    for window, opener in sorted(doors.items()):
        waiting = [r for r in rows if r['reason'] is not None]
        if not waiting:
            break
        here = [a for a in by_name.get(opener, []) if click.on_screen(a, nodes, scales, classes) is None]
        if len(here) != 1:
            continue
        if click.press(here[0], nodes, scales, classes) is not None:
            continue
        time.sleep(buttonpress.SETTLE)
        inside_nodes = game.tree()
        floor = game.state(inside_nodes)[2]
        held = buttonpress.subtree_of(inside_nodes, window)
        inside_scales = geometry.scales_for(list(inside_nodes))
        inside_classes = widgettree.class_map(pid, {a: k[0] for a, k in inside_nodes.items()})
        found = 0
        for number, row in enumerate(waiting, 1):
            spots = buttonpress.trigger_spots(row, [a for a in held
                                        if inside_nodes[a][6] == row['widget']], inside_nodes)
            if len(spots) > 1:
                spots = [a for a in spots
                         if click.on_screen(a, inside_nodes, inside_scales, inside_classes) is None]
            if len(spots) != 1:
                continue
            found += 1
            landed = buttonpress.try_button(game, row, spots[0], inside_nodes, inside_scales, inside_classes,
                                floor, date, number, len(waiting), 'in ' + window,
                                fallback=baseline)
            if landed != 'fell back':
                continue
            # Escape took the parent with it, so open it again and read the tree afresh: the
            # addresses of a window are not the same after it has been closed and reopened.
            if click.press(here[0], nodes, scales, classes) is not None:
                break
            time.sleep(buttonpress.SETTLE)
            inside_nodes = game.tree()
            floor = game.state(inside_nodes)[2]
            held = buttonpress.subtree_of(inside_nodes, window)
            inside_scales = geometry.scales_for(list(inside_nodes))
            inside_classes = widgettree.class_map(pid, {a: k[0] for a, k in inside_nodes.items()})

        print(f'   {window!s:<28} {int(found)} of the {len(waiting)} still waiting were in it')
        if not buttonpress.back_to(game, baseline):
            raise SystemExit(f'{window} would not close again')

    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, 'w', encoding='utf-8') as file:
        json.dump({'measured': time.strftime('%Y-%m-%d %H:%M'), 'game_date': date,
                   'buttons': rows}, file, ensure_ascii=False, indent=1)
    pressed = [r for r in rows if r.get('point')]
    opened = [r for r in pressed if r['opens']]
    agreed = [r for r in opened if any(r['target'] in w or w in r['target'] for w in r['opens'] or ())]
    print(f'\npressed {len(pressed)} of {len(rows)}, of those {len(opened)} opened a window and {len(agreed)} matched the view name')
    print('written to {}{}'.format(target, ' (a trial, beside the map)' if trial else ''))


def chain(pid: int, window: str, target: str) -> None:
    """One chain step by hand: in `window`, already open, finds what brings `target` up, presses the
    first widget a click can reach, and says what opened, putting nothing back."""
    game = gamecontrol.Game(pid)
    click.game_classes = game.window_classes
    _, _, baseline = game.state()
    if window not in baseline:
        raise SystemExit(f'{window} is not open; open it first, this only does the step inside it')
    tables = guimap.tables()
    goal = chaingoals.goal_of(target, tables)
    if goal[0] == 'view':
        print(f'{target} is reached by opening the view {goal[1]}')
    elif goal[0] == 'state':
        print(f'{target} is reached by the button whose down state is {goal[1]}')
    else:
        print('{} is reached by setting {} to {}'.format(target, goal[1], goal[2] if goal[2] is not None else 'anything'))
    spots, pressed, why = buttonpress.press_toward(game, window, goal, tables)
    print(f'{len(spots)} widgets in {window} carry a call that does that')
    for spot in spots[:12]:
        print(f"   {spot['address']:x} {spot['class']!s:<12} {spot['name'] or '-'!s:<18} rect {spot['rect']} {spot['why_not'] or 'clickable and reachable'}")
        for call in spot['also_does'][:2]:
            print(f'        also: {call[:86]}')
    if pressed is None:
        print(why)
        return
    print(f"pressed {pressed['name'] or pressed['class']} at {pressed['address']:x}")
    for _ in range(6):
        time.sleep(buttonpress.SETTLE)
        _, _, drawn = game.state()
        opened = sorted(drawn - baseline)
        if opened:
            break
    print('opened: %s' % (', '.join(opened) or 'nothing'))


if __name__ == '__main__':
    terminal.utf8()
    if len(sys.argv) > 3 and sys.argv[2] == '--chain':
        chain(int(sys.argv[1]), sys.argv[3], sys.argv[4])
    else:
        main()
