"""The key round inside windows: each opened along a player route, its keys pressed, and what
each did.
"""
import json
import pathlib
import time

from product.disk import guimap
from product.engine import channel, click, hotkeys, memory, onscreen, vtablemap, widgettree
from tools.ck3 import (
    chainstep,
    gamecontrol,
    harvestrecord,
    roundguard,
    shortcutround,
    windowkeys,
    windowopen,
    windowroutes,
)


def shown_texts(game: gamecontrol.Game, name: str, text_classes: set[int]) -> tuple[str, ...] | None:
    """The texts of window `name` drawn now, read on text classes only, in draw order; None if it
    is not drawn."""
    nodes = game.tree()
    candidates = [a for a, k in nodes.items() if k[6] == name and k[0] in game.window_classes]
    drawn = list(onscreen.shown(nodes, candidates))
    if not drawn:
        return None
    if len(drawn) > 1:
        raise SystemExit(f'{len(drawn)} drawn windows are called {name}; which one to read is not decided')
    texts = [a for a, _, _ in widgettree.subtree(nodes, drawn[0])
             if nodes[a][0] in text_classes and nodes[a][7]]
    visible = onscreen.shown(nodes, texts)
    return tuple(widgettree.strip_markup(nodes[a][7]) for a in texts if a in visible)


def text_classes_of(pid: int) -> set[int]:
    """Where the text classes have their vtables in this run: the only widgets whose text is read."""
    base = vtablemap.module_base(pid)
    return {base + v for name in widgettree.TEXT_CLASSES for v in memory.vtables_by_name(name)}


def key_effect(game: gamecontrol.Game, name: str, text_classes: set[int], standing: set[str], before: tuple[str, ...],
               keys: str, toggles: bool) -> tuple[str, tuple[str, ...] | None, set[str]]:
    """What a key just pressed in `name` did against what stood once it was open, as (what, its
    texts now or None once shut, what is drawn now), a toggle that changed the text pressed once
    more to see whether it comes back."""
    time.sleep(1.4)
    _, _, drawn = game.state()
    after = shown_texts(game, name, text_classes)
    opened = sorted(drawn - standing)
    gone = sorted(standing - drawn - {name})
    parts = ((['shut the window'] if after is None else []) + (['shut ' + ', '.join(gone)] if gone else [])
             + (['opened ' + ', '.join(opened)] if opened else []))
    if parts:
        return ', '.join(parts), after, drawn
    if after is None or after == before:
        return 'nothing', after, drawn
    what = f'changed the text: {len(after)} lines, was {len(before)}'
    if toggles:
        shortcutround.press(keys)
        time.sleep(1.4)
        what += '; again: back' if shown_texts(game, name, text_classes) == before else '; again: not back'
    return what, after, drawn


def keys_in_place(game: gamecontrol.Game, name: str) -> str | list[tuple[str, str, str]]:
    """Presses every key of `name` where it stands, for a window that cannot be opened again, and
    says per key what happened, or one sentence when `name` is not drawn."""
    bound = {n: k for n, k in hotkeys.shortcut_file().items() if k.strip()}
    text_classes = text_classes_of(game.pid)
    _, _, standing = game.state()
    before = shown_texts(game, name, text_classes)
    if before is None:
        return f'{name} was not drawn when its keys were to be pressed'
    results: list[tuple[str, str, str]] = []
    for binding, keys, toggles in windowkeys.shutting_last(windowkeys.presses_for(windowkeys.window_bindings({name}).get(name, []), bound)):
        if before is None:
            results.append((binding, keys, 'not pressed: an earlier key shut the window'))
            continue
        try:
            shortcutround.press(keys)
        except KeyError:
            results.append((binding, keys, 'no key code for this spelling'))
            continue
        what, _, drawn = key_effect(game, name, text_classes, standing, before, keys, toggles)
        results.append((binding, keys, what))
        print(f'  {name[:24]!s:<24} {keys!s:<14} {binding[:24]!s:<24} {what}')
        for _ in range(3):
            if not drawn - standing:
                break
            channel.ask('sendkey 27')
            time.sleep(1.2)
            _, _, drawn = game.state()
        if drawn - standing:
            raise SystemExit(f"after {keys} in {name}, {', '.join(sorted(drawn - standing))} stayed open")
        before = shown_texts(game, name, text_classes)
    return results


def window_keys_round(game: gamecontrol.Game, names: list[str],
                      by_hand: dict[str, windowroutes.Route]) -> dict[str, str | list[tuple[str, str, str]]]:
    """Opens each window along its player route, presses every key in it that only changes
    the view, and says per key what happened, the state put back after every key and
    every window.

    A window built by `GUI.CreateWidget` takes none of its own keys: five such windows did
    nothing on any key (22 October 2026, Ghur played)."""
    from tools.ck3 import hand  # it imports this module
    click.game_classes = game.window_classes      # a click asks what lies over its button
    with open(windowroutes.OUT, encoding='utf-8') as file:
        on_disk: dict[str, windowroutes.Route] = json.load(file)['windows']
    windows = {**windowopen.click_routes(on_disk), **{n: r for n, r in on_disk.items() if r.get('shortcut')},
               **by_hand}
    tables = guimap.tables()
    # The hand route a record keeps goes before a chain from the files: it is the one that opened the
    # window. The chain to the hostage exchange waits on a state no button declares as `down`, and
    # failed where the hand route opened it (measured 9 November 2026 on Harold).
    hands: dict[str, tuple[str, str, list[hand.Step]]] = {}
    for name in set(names) - set(windows):
        path = pathlib.Path(harvestrecord.OUT, name + '.json')
        if path.exists():
            record: harvestrecord.Record | harvestrecord.Refused = json.loads(path.read_text(encoding='utf-8'))
            walked = hand.route_of(record['route'], name) if record['opened'] else None
            if walked and walked[2]:
                hands[name] = walked
            elif walked:
                windows[name] = windowroutes.pressed(walked[1])
    chains = chainstep.player_chains([n for n in names if n not in windows and n not in hands], set(windows), tables)
    back: windowroutes.Route = {'click': True}       # shut on Escape until the bare screen is back
    bound = {n: k for n, k in hotkeys.shortcut_file().items() if k.strip()}
    plan = windowkeys.window_bindings()
    text_classes = text_classes_of(game.pid)
    baseline = game.bare()

    def drawn_texts(name: str) -> tuple[str, ...]:
        """The texts of a window that stands open: just opened, or still there after a key."""
        texts = shown_texts(game, name, text_classes)
        if texts is None:
            raise SystemExit(f'{name} stands open and is not drawn')
        return texts

    def to_bare(why: str) -> None:
        if not windowopen.close_window(game, back, baseline):
            raise SystemExit(f'{why}, and the bare screen did not come back; shut it by hand')

    def open_along(name: str) -> bool:
        """Open `name` along its player route; True once it is drawn, else the bare screen back."""
        if name in hands:
            source, how, steps = hands[name]
            if (windowopen.open_window(game, source, windowroutes.pressed(how), baseline)[0] is not None
                    and hand.walk(game, source, steps, f'hand: {how}', tables, lambda *_: None) is None):
                return True
        elif chainstep.open_along(game, name, windows, chains, baseline, tables)[0] is not None:
            return True
        to_bare(f'{name} did not open')
        return False

    out: dict[str, str | list[tuple[str, str, str]]] = {}
    for name in names:
        if name not in windows and name not in chains and name not in hands:
            out[name] = 'no player route the round can walk'
            print(f'{name}: no player route the round can walk')
            continue
        if not open_along(name):
            out[name] = 'did not open'
            print(f'{name}: did not open')
            continue
        time.sleep(1.0)
        _, _, standing = game.state()
        before = drawn_texts(name)
        results: list[tuple[str, str, str]] = []
        presses = windowkeys.presses_for(plan.get(name, []), bound)
        steps = windowkeys.steps_for(presses)
        shut_tab: str | None = None
        for number, ((binding, keys, toggles), on_tab) in enumerate(steps, 1):
            label = f'{binding} on {on_tab}' if on_tab else binding
            if any(label == earlier for earlier, _, _ in results):
                label += ' again'
            if on_tab is not None and on_tab == shut_tab:
                results.append((label, keys, 'not pressed: its tab shut the window'))
                continue
            try:
                shortcutround.press(keys)
            except KeyError:
                results.append((label, keys, 'no key code for this spelling'))
                continue
            what, after, drawn = key_effect(game, name, text_classes, standing, before, keys, toggles)
            if windowkeys.TAB.search(binding) and not windowkeys.SUB_TAB.search(binding):
                shut_tab = binding if after is None else None
            results.append((label, keys, what))
            print(f'  {name[:24]!s:<24} {keys!s:<14} {label[:24]!s:<24} {what}')
            for _ in range(3):
                if not drawn - standing:
                    break
                channel.ask('sendkey 27')
                time.sleep(1.2)
                _, _, drawn = game.state()
            if drawn - standing:
                raise SystemExit(f"after {keys} in {name}, {', '.join(sorted(drawn - standing))} stayed open")
            if drawn != standing:
                to_bare(f'after {keys} in {name}')
                if number == len(steps):
                    # Nothing is left to press. The army window opens on the button that raises
                    # the armies, which is gone once they are raised (measured 7 November 2026).
                    break
                if not open_along(name):
                    raise SystemExit(f'{name} did not open again after {keys}')
                time.sleep(1.0)
                if on_tab is not None:
                    # The sub-tabs after this one belong on its tab, whichever the window opens on.
                    shortcutround.press(next(k for b, k, _ in presses if b == on_tab))
                    time.sleep(1.4)
                if game.state()[2] != standing:
                    raise SystemExit(f'after {keys} in {name} the state did not come back')
            before = drawn_texts(name)
        out[name] = results
        if not windowopen.close_window(game, windows.get(name, back), baseline):
            raise SystemExit(f'after {name} the state did not come back; shut it by hand')
        roundguard.require_pause(game, f'after {name}')
    return out
