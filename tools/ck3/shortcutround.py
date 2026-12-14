"""The key round on the bare screen: which key opens which window, with or without a modifier."""
import functools
import json
import time
from collections.abc import Callable

from product.engine import channel, hotkeys
from tools.ck3 import gamecontrol, windowroutes

# The keys a round presses on a bare screen. The F row, plus every binding in shortcuts.shortcuts
# without a modifier whose name says it can bring something up there: situations 0, character
# finder C, find title V, plagues P, legends L, message settings M, outliner Q, intent N, the action
# list Tab, the encyclopedia F10 and, since 1.21, the build queue on the comma. Left out by name, because they move the clock, the camera or
# the map rather than open anything: pause, the speed keys, zoom, go to capital, map modes, army
# orders, the barbershop and ruler designer keys, the editors, and the mouse buttons. A key bound
# only inside a window does nothing on a bare screen; that is the chain's work.
KEYS = {112: 'F1', 113: 'F2', 114: 'F3', 115: 'F4', 116: 'F5',
        117: 'F6', 118: 'F7', 119: 'F8', 120: 'F9', 121: 'F10',
        48: '0', 67: 'C', 86: 'V', 80: 'P', 76: 'L', 77: 'M', 81: 'Q', 78: 'N', 9: 'TAB',
        188: 'COMMA'}
# The bindings with a modifier that a round presses on a bare screen: every one a widget in hud.gui
# declares that brings something up. open_capital also moves the camera, and opens holding_view
# (measured 21 October 2026, every onclick of a block fires); royal_court is drawn only for a ruler
# with a royal court. Left out by name: the two notification bindings, which change the
# notifications they act on. Every other binding with a modifier lives inside a window or is a map
# mode. The keys come from shortcuts.shortcuts, so a patch that rebinds one is followed. They go in
# through the channel's `combo`, which holds the modifier for the game; a posted key alone carries
# no modifier state (`tools\ck3\modifiers.py`).
MODIFIED = ('ledger_window', 'hud_faith', 'hud_personal_beliefs', 'hud_culture', 'activity_shortcut',
            'government_hud', 'domicile', 'war_view', 'college_of_cardinals', 'open_capital',
            'royal_court')
# The pause `combo` leaves after every step when a combination is posted, so the game takes each
# step in a frame of its own. Assumed, not measured: a paused game on this laptop draws well over
# ten frames a second.
COMBO_PAUSE = 100
# One press of `shortcut_round`: its name, the action, and whether it goes in a second time.
Press = tuple[str, Callable[[], object], bool]


def modified_keys() -> dict[str, tuple[str, list[int], int]]:
    """Binding -> (spelling, modifier keys, key) for every name in `MODIFIED`, as the file binds it."""
    bound = hotkeys.shortcut_file()
    out = {}
    for name in MODIFIED:
        *held, key = bound[name].lower().split('+')
        out[name] = ('+'.join(held + [key.upper()]), [MODIFIERS[m] for m in held], hotkeys.key_of(key))
    return out


# The modifiers `combo` holds, by the name the shortcut file gives them: the left-hand keys.
MODIFIERS = {'shift': 0xA0, 'ctrl': 0xA2, 'alt': 0xA4}


def press(spelling: str) -> None:
    """Presses a key as the map spells it, `F1` or `shift+F1`, a combination through the channel's
    `combo`, which holds the modifier for the game."""
    *held, key = spelling.lower().split('+')
    code = hotkeys.key_of(key)
    if held:
        channel.ask(f"combo {int(COMBO_PAUSE)} {' '.join(str(c) for c in [MODIFIERS[m] for m in held] + [code])}")
    else:
        channel.ask(f'sendkey {int(code)}')


def shortcut_round(game: gamecontrol.Game, presses: list[Press] | None = None) -> dict[str, str]:
    """Which key opens which window, one key a test from the bare screen and every window shut
    again; `presses` are (name, press, twice), else the keys of `KEYS`.

    With a window still open the first key reported no change, which kept four of nine keys
    out (23 August 2026)."""
    out: dict[str, str] = {}
    if presses is None:
        presses = [(name, functools.partial(channel.ask, f'sendkey {int(code)}'), False)
                   for code, name in sorted(KEYS.items())]
    baseline = game.bare()
    print('  bare screen: {}'.format(', '.join(sorted(baseline)) or 'nothing drawn'))
    # Imported here because harvest imports this module.
    from tools.ck3.harvest import require_pause
    for name, press, twice in presses:
        press()
        time.sleep(1.8)
        _, _, now_drawn = game.state()
        added = now_drawn - baseline
        for window in added:
            out[window] = name
        # **Put back means: the same windows drawn and the clock still standing.** Not the same
        # number of widgets - the round of 1 September 2026 stopped after three keys because zoom
        # builds widgets and never takes them down, while it opens no window at all.
        restored = now_drawn
        if added or twice:
            press()
            time.sleep(1.4)
            _, _, restored = game.state()
        for _ in range(3):
            if restored == baseline:
                break
            channel.ask('sendkey 27')
            time.sleep(1.4)
            _, _, restored = game.state()
        if restored != baseline:
            # **This used to take the new state as the baseline and carry on.** That is how
            # the round of 20 September 2026 continued with the search filter window standing
            # open, and a contaminated state makes every measurement after it worthless. The
            # state coming back is the most important stop condition this project has, so it
            # stops rather than adapts.
            raise SystemExit('after {} the state did not come back; still drawn: {}. '
                             'Shut it by hand before starting again'.format(name, ', '.join(sorted(restored - baseline))))
        require_pause(game, f'after {name}')
        print(f"  {name!s:<10} {', '.join(sorted(added)) or 'no change'}")
    return out


def keys_only(pid: int, modified: bool = False) -> None:
    """Only the key round, with `modified` the bindings of `MODIFIED` through `combo`, its findings
    added to the map: a key opens its window, and a key that now opens another is taken from the
    window that held it.

    1.21 moved the function keys F5 to F9, and a map that kept the old ones sent every round to
    the wrong window (21 November 2026)."""
    game = gamecontrol.Game(pid)
    if not modified:
        found = shortcut_round(game)
    else:
        channel.ask('count')
        presses: list[Press] = [
            (spelling, functools.partial(channel.ask, f"combo {int(COMBO_PAUSE)} {' '.join(str(c) for c in held + [code])}"), True)
            for spelling, held, code in modified_keys().values()]
        found = shortcut_round(game, presses)
        print('the game asked meanwhile:', ' | '.join(
            line for line in channel.ask('count').split('\n') if line.startswith(('count', 'asked'))))
    with open(windowroutes.OUT, encoding='utf-8') as file:
        result: windowroutes.WindowMap = json.load(file)
    opened_by: dict[str, set[str]] = {}
    for window, key in found.items():
        opened_by.setdefault(key, set()).add(window)
    changed = []
    for window, row in sorted(result['windows'].items()):
        held = row.get('shortcut')
        if held in opened_by and window not in opened_by[held] and window not in found:
            del row['shortcut']
            changed.append(f'{window} no longer on {held}')
    for window, key in sorted(found.items()):
        if window not in result['windows']:
            changed.append(f'{window} on {key}, which the map does not know yet')
        elif result['windows'][window].get('shortcut') != key:
            changed.append(f"{window} on {key}, was {result['windows'][window].get('shortcut') or 'without a key'}")
            result['windows'][window]['shortcut'] = key
    with open(windowroutes.OUT, 'w', encoding='utf-8') as file:
        json.dump(result, file, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"windows with a key: {len(found)}, changed in the map: {len(changed)}{(' - ' + '; '.join(changed)) if changed else ''}")
