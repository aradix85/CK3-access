"""Phase 1 of the sweep: harvests one window at a time, raw, every widget with every field, a
capture and what the recogniser read back, and puts the state back after each.

Usage:  python -m tools.ck3.harvest <pid> [--click | --chain] [<window or view> ...]

Without a flag it goes by the window map, `--click` by the buttons of the openers report and
`--chain` by the chain routes (`chaingoals.chain_routes`); only a console route needs
-debug_mode. A window already on disk is skipped, so a stopped round continues.
"""
import json
import os
import pathlib
import sys
import time

from product.engine import click
from product.voice import terminal
from tools.ck3 import (
    chainstep,
    gamecontrol,
    harvestrecord,
    roundguard,
    windowopen,
    windowrecord,
    windowroutes,
)


def harvest(game: gamecontrol.Game, name: str, row: windowroutes.Route, baseline: set[str],
            header: harvestrecord.Header) -> tuple[harvestrecord.Record | harvestrecord.Refused, str | None]:
    """One window, from opening to the state coming back, as its record and a reason or None."""
    started = time.time()
    nodes, attempts = windowopen.open_window(game, name, row, baseline)
    if nodes is None:
        # A window that refuses can still have left something standing - a click lands on whatever
        # lies on top of that point, not on the widget it was aimed at, so a miss opens *something*
        # often enough. Putting the state back here is what keeps a miss from contaminating every
        # window after it, and if it cannot be put back that is the round's stop condition.
        came_back = windowopen.close_window(game, row, baseline)
        return ({'window': name, 'opened': False, 'state_returned': came_back,
                 'reason': f"did not open in {int(attempts)} {'try' if attempts == 1 else 'tries'}"},
                'not opened' if came_back else 'state did not come back')
    route = ('shortcut ' + shortcut if (shortcut := row.get('shortcut'))
             else 'click ' + row['button'] if row.get('click') else 'GUI.CreateWidget')
    record = windowrecord.record_window(game, name, nodes, header, route, attempts, row.get('file'), started,
                           [view] if (view := row.get('view')) else [])
    if not windowopen.close_window(game, row, baseline):
        return record, 'state did not come back'
    record['seconds'] = round(time.time() - started, 1)
    return record, None


def main() -> None:
    pid = int(sys.argv[1])
    arguments = sys.argv[2:]
    by_click = '--click' in arguments
    by_chain = '--chain' in arguments
    if by_click and by_chain:
        raise SystemExit('--click and --chain are two rounds; run them one after the other')
    wanted = [a for a in arguments if not a.startswith('--')]
    os.makedirs(harvestrecord.OUT, exist_ok=True)
    windows: dict[str, windowroutes.Route] = json.loads(pathlib.Path(harvestrecord.MAP).read_text(encoding='utf-8'))['windows']
    if by_click:
        windows = windowopen.click_routes(windows)
    names = [] if by_chain else (wanted or sorted(windows))
    unknown = [n for n in names if n not in windows]
    if unknown:
        raise SystemExit('no {} route for: {}'.format('click' if by_click else 'phase 0', ', '.join(unknown)))

    game = gamecontrol.Game(pid)
    click.game_classes = game.window_classes      # a click asks what lies over its button
    roundguard.require_pause(game)
    # Only a round that builds windows through the console touches it, and only with -debug_mode
    # is there a console at all. A round along the player routes - shortcut, click and chain -
    # runs without it, and that is the round that gives windows their data; a click there would
    # land on the console, drawn over the left third of the screen where two buttons sit.
    console_round = any(not windows[n].get('shortcut') and not windows[n].get('click') for n in names)
    if console_round:
        game.command('GUI.ClearWidgets')
    # What the bare screen draws is drawn always, and is never seen to open: on 1.20 the achievement
    # popup and the layer window. `bare` shuts the console, and the console draws the developers'
    # toolbar, `toolbars_window`, for as long as it stands open (measured 21 October 2026 on
    # 1.20.1.2: shut, open, shut). A list here took that toolbar for the bar at the bottom of every
    # game; so a console round compares against the bare screen with the console open.
    baseline = game.bare()
    if console_round:
        game.set_console(True)
        baseline = game.state()[2]
    shared = windowrecord.header(game, baseline)
    player, player_name = shared['player'], shared['player_name']
    print(f"baseline {sorted(baseline) or 'nothing drawn'}, date {shared['game_date']}, player {player_name} ({int(player)}), free memory {roundguard.free_memory():.1f} GB")
    if by_chain:
        chainstep.chain_round(game, pid, windows, wanted, baseline, shared, player, player_name)
        return
    names = [n for n in names if n not in baseline]
    # A window with neither key nor button that the console cannot build either - one declared
    # inside a `types` block - has no route at all, and trying it costs a refusal of ten seconds:
    # on 21 October 2026 thirteen of the first nineteen refusals were such windows, of 78 in the map.
    routeless = [n for n in names if not (windows[n].get('shortcut') or windows[n].get('click')
                                          or windows[n].get('console'))]
    if routeless:
        print(f'{len(routeless)} windows have no route at all and are not tried')
    names = [n for n in names if n not in routeless]

    done = failed = 0
    for number, name in enumerate(names, 1):
        target = os.path.join(harvestrecord.OUT, name + '.json')
        if os.path.exists(target):
            continue
        roundguard.stop_checks(pid, player, player_name, name)
        record, reason = harvest(game, name, windows[name], baseline, shared)
        pathlib.Path(target).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
        if reason == 'state did not come back':
            raise SystemExit(f'stopping after {name}: {reason}')
        done += reason is None
        failed += reason is not None
        said = reason
        if reason is None and record['opened']:
            said = (f"{int(record['widgets'])} widgets, {len(record['recognised'])} recognised lines, "
                    f"{int(record['confirmed'])}/{int(record['boxes'])} text boxes confirmed, "
                    f"{int(record['offscreen'])} off screen, {record['seconds']:.0f}s")
        print(f'{int(number):3d}/{len(names)} {name!s:<34} {said}')
    print(f'harvested {int(done)}, failed to open {int(failed)}, written to {harvestrecord.OUT}')


if __name__ == '__main__':
    terminal.utf8()
    main()
