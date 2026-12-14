"""The chain round: a window reached by pressing inside another that opens along a player route,
recorded with the state put back.
"""
import json
import os
import pathlib
import time

from product import paths
from product.disk import guimap
from product.engine import channel, click, onscreen, widgettree
from tools.ck3 import (
    buttonpress,
    chaingoals,
    clickmap,
    gamecontrol,
    harvestrecord,
    roundguard,
    windowopen,
    windowrecord,
    windowroutes,
)


def came_up(game: gamecontrol.Game, before: set[str], looks: int) -> tuple[widgettree.Nodes, set[str]]:
    """The tree and the windows drawn beyond `before`, asked once a second until one is there,
    `looks` times at most."""
    for _ in range(looks):
        time.sleep(1.0)
        nodes, _, drawn = game.state()
        if drawn - before:
            break
    return nodes, drawn - before


def chain_press(game: gamecontrol.Game, source: str, goal: chaingoals.Goal, tables: guimap.Tables,
                showing: str | None = None) -> tuple[widgettree.Nodes, set[str], clickmap.Spot | None, str | None]:
    """In `source`, standing open, presses what reaches `goal`, a hidden trigger shown first by its
    tab and a right click tried on every widget in turn until a window comes up; returns the
    tree, what came up, the widget pressed and why nothing was.

    In the character window of Ghur played the eighth right click, on the heir's portrait, was
    the first to open the menu of interactions (29 October 2026)."""
    right = goal.kind == 'right'
    rows = None if right else showing       # a right click is told by what comes up, not by its row
    nodes, _, before = game.state()
    _, reachable, why = buttonpress.reachable_spots(game, source, goal, tables, rows)
    for hidden in [] if reachable else chaingoals.unhiding(source, goal, tables):
        if buttonpress.press_toward(game, source, hidden, tables)[1] is None:
            continue
        # What a press shows can take seconds to become reachable: the rows of the expanded
        # diplomacy in the character window were not 1.4 seconds after its button, and were six
        # seconds after it (measured 7 November 2026 on Harold).
        for _ in range(5):
            time.sleep(1.4)
            nodes, _, before = game.state()
            if source not in before:
                return nodes, set(), None, f'{why}; showing {hidden.name} shut {source}'
            _, reachable, why = buttonpress.reachable_spots(game, source, goal, tables, rows)
            if reachable:
                break
        if reachable:
            break
    if not reachable:
        return nodes, set(), None, why
    tries = reachable if right else reachable[:1]
    for spot, point in tries:
        refused = buttonpress.press_spot(game, goal, spot, point)
        if refused is not None:
            return nodes, set(), None, refused
        nodes, opened = came_up(game, before, 1 if right else 6)
        if right and opened and showing is not None and not window_shows(game, nodes, opened, showing):
            # Somebody else's menu: Escape shuts it alone (measured 29 October 2026, six of six).
            channel.ask('sendkey 27')
            time.sleep(1.2)
            nodes, _, drawn = game.state()
            if drawn != before:
                return nodes, drawn - before, None, f'Escape did not shut {", ".join(sorted(opened))}'
            continue
        if opened or not right:
            return nodes, opened, spot, None
    return nodes, set(), None, 'a right click on each of the {} in {} that carry it brought up {}'.format(
        len(tries), source, 'nothing' if showing is None else f'nothing that shows {showing}')


def window_shows(game: gamecontrol.Game, nodes: widgettree.Nodes, names: set[str], text: str) -> bool:
    """Does one of the drawn windows called `names` show `text` in a widget nothing hides, case
    and markup aside?

    Every menu of interactions holds "This is you" in a hidden widget (29 October 2026, Saru)."""
    wanted = text.lower()
    for name in names:
        candidates = [a for a, k in nodes.items() if k[6] == name and k[0] in game.window_classes]
        if onscreen.shown(nodes, [a for a, _, _ in widgettree.subtree(nodes, onscreen.drawn_one(nodes, candidates, name))
                                  if wanted in widgettree.strip_markup(nodes[a][7] or '').lower()]):
            return True
    return False


def player_chains(names: list[str], direct: set[str],
                  tables: guimap.Tables) -> dict[str, chaingoals.ChainRoute]:
    """Window -> the chain route that opens it, for each of `names` no key or click opens, as
    many steps deep as the files go, a view without a window name counting for the window
    the harvest measured behind it."""
    found: dict[str, chaingoals.ChainRoute] = {}
    while True:
        routes = chaingoals.chain_routes(direct | set(found), tables)
        by_target = {r['target']: r for r in routes if r['target']}
        by_view = {r['view']: r for r in routes if r['view']}
        more: dict[str, chaingoals.ChainRoute] = {}
        for name in names:
            if name in direct or name in found:
                continue
            if name in by_target:
                more[name] = by_target[name]
                continue
            path = os.path.join(harvestrecord.OUT, name + '.json')
            if os.path.exists(path):
                record: harvestrecord.Record | harvestrecord.Refused = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
                seen = [view for view in record['views'] if view in by_view] if record['opened'] else []
                if seen:
                    more[name] = by_view[seen[0]]
        if not more:
            return found
        found.update(more)


def open_along(game: gamecontrol.Game, name: str, direct: dict[str, windowroutes.Route],
               chained: dict[str, chaingoals.ChainRoute], baseline: set[str],
               tables: guimap.Tables) -> tuple[widgettree.Nodes | None, int]:
    """Opens `name` along a player route, its key or click or the chain from a window that opens
    along one, and leaves it standing; a source that fails is shut again."""
    if name in direct:
        return windowopen.open_window(game, name, direct[name], baseline)
    route = chained[name]
    for source in route['sources']:
        nodes, attempts = open_along(game, source, direct, chained, baseline, tables)
        if nodes is not None:
            nodes, opened, _, _ = chain_press(game, source, route['goal'], tables)
            if name in opened:
                return nodes, attempts
        if not windowopen.close_window(game, {'click': True}, baseline):
            raise SystemExit(f'opening {name} from {source}: the state did not come back')
    return None, 0


def chain_step(game: gamecontrol.Game, route: chaingoals.ChainRoute, source: str,
               direct: dict[str, windowroutes.Route], chained: dict[str, chaingoals.ChainRoute],
               windows: dict[str, windowroutes.Route], baseline: set[str],
               header: harvestrecord.Header, tables: guimap.Tables) -> tuple[list[harvestrecord.ChainRecord] | None, str | None]:
    """One chain route from one of its sources: opens the source, presses what reaches the goal,
    records what comes up and puts the state back; returns (records or None, reason)."""
    click.game_classes = game.window_classes
    started = time.time()
    back: windowroutes.Route = {'click': True}         # close on Escape until the baseline is back
    nodes, attempts = open_along(game, source, direct, chained, baseline, tables)
    if nodes is None:
        return None, (f'source {source} did not open'
                      if windowopen.close_window(game, back, baseline) else 'state did not come back')
    nodes, opened, spot, why = chain_press(game, source, route['goal'], tables)
    if spot is None:
        return None, why if windowopen.close_window(game, back, baseline) else 'state did not come back'
    # A view probe records every window the press brought up: `decision_detail` opens its detail
    # together with the decisions list, and which of the two is "the" window of that view is a
    # question neither the game nor the files answer. A window target has to be among them.
    if route['view']:
        names = sorted(opened)
    else:
        target = route['target']
        names = [target] if target in opened else []
    if not names:
        reason = 'pressing {} in {} brought up {}'.format(
            spot['name'] or spot['class'], source, ', '.join(sorted(opened)) or 'nothing')
        return None, reason if windowopen.close_window(game, back, baseline) else 'state did not come back'
    route_text = 'chain {} in {}'.format(spot['name'] or spot['class'], source)
    records: list[harvestrecord.ChainRecord] = []
    for name in names:
        record = windowrecord.record_window(game, name, nodes, header, route_text, attempts,
                               (windows.get(name) or {}).get('file'), started,
                               [route['view']] if route['view'] else [])
        records.append({**record, 'opened_with': [n for n in names if n != name]})
    if not windowopen.close_window(game, back, baseline):
        return records, 'state did not come back'
    for record in records:
        record['seconds'] = round(time.time() - started, 1)
    return records, None


def chain_round(game: gamecontrol.Game, pid: int, windows: dict[str, windowroutes.Route], wanted: list[str],
                baseline: set[str], header: harvestrecord.Header, player: int, player_name: str | None) -> None:
    """Every chain route the files offer from a window this round can open itself, as deep as the
    files go, a window with a player record left alone and a console record set aside."""
    # A shortcut goes before a click: it needs no widget the game may hide. On 21 September 2026
    # the click route of the situation list had become a hidden button while its new key 0 opened it.
    direct = windowopen.click_routes(windows)
    direct.update({n: r for n, r in windows.items() if r.get('shortcut')})
    tables = guimap.tables()
    chained = player_chains(sorted(set(windows) - set(direct)), set(direct), tables)
    # A window a chain opens is a source here and a target too: `chain_routes` leaves out the
    # targets among its sources, so those rows come from `player_chains` itself.
    rows = {r['target'] or r['view']: r for r in chaingoals.chain_routes(set(direct) | set(chained), tables)}
    rows.update({r['target'] or r['view']: r for r in chained.values()})
    # A view a round already reached is left alone too: its windows have their player records.
    reached = harvestrecord.reached_views(harvestrecord.records_on_disk(), harvestrecord.measured_buttons())
    routes = sorted((r for r in rows.values() if r['view'] not in reached),
                    key=lambda r: (r['view'] or '', r['target'] or ''))
    if wanted:
        routes = [r for r in routes if (r['target'] or r['view']) in wanted]
    aside = os.path.join(paths.PROJECT, 'harvest-{}-console-replaced'.format(time.strftime('%Y-%m-%d')))
    done = failed = confirmed_only = 0
    for number, route in enumerate(routes, 1):
        label = route['target'] or f"view {route['view']}"
        if route['target'] and harvestrecord.player_record(route['target']):
            continue
        records: list[harvestrecord.ChainRecord] | None = None
        reasons: list[str] = []
        reason: str | None = None
        for source in route['sources']:
            roundguard.stop_checks(pid, player, player_name, label)
            records, reason = chain_step(game, route, source, direct, chained, windows,
                                         baseline, header, tables)
            if reason == 'state did not come back' or records is not None:
                break
            reasons.append(f'{source}: {reason}')
        if records is None and reason != 'state did not come back':
            reason = '; '.join(reasons)
        said = []
        for record in records or ():
            kept = harvestrecord.player_record(record['window'])
            if kept and route['view']:
                harvestrecord.note_view(record['window'], route['view'])
            if not kept:
                target = os.path.join(harvestrecord.OUT, record['window'] + '.json')
                if os.path.exists(target):
                    os.makedirs(aside, exist_ok=True)
                    os.replace(target, os.path.join(aside, record['window'] + '.json'))
                pathlib.Path(target).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
            done += not kept
            confirmed_only += kept
            said.append('{}, which already has a player record; that one is kept{}'.format(
                            record['window'], ', with the view written into it' if route['view'] else '')
                        if kept else f"{record['window']}: {int(record['widgets'])} widgets, {int(record['confirmed'])}/{int(record['boxes'])} text boxes confirmed, {record['seconds']:.0f}s")
        if reason == 'state did not come back':
            raise SystemExit(f'stopping after {label}: {reason}')
        failed += records is None
        print(f"{int(number):3d}/{len(routes)} {label!s:<34} {reason if records is None else '; '.join(said)}")
    print(f'chain routes tried {int(done + confirmed_only + failed)}: recorded {int(done)}, confirmed a window that already had a record {int(confirmed_only)}, '
          f'not reached {int(failed)}')
