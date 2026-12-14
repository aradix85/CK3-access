r"""The keys: which key the game binds a shortcut to, which shortcut a button carries, and how a
key is said.

Two files and one place in memory. `game\gui\shortcuts.shortcuts` binds a name to a key. A button
holds the name of its shortcut itself, as a string at one place in its object, computed names
included: `tab_2`, `event_option_1` (measured 12 December 2026 on Harold, 1.21.1.1: 2977 of 20983
buttons hold a string there, 160 distinct names, every one a binding of the file). `derive` finds
that place and checks it at every start. And `keys.json` beside this file holds the keys of the
reader; the words a key and a shortcut of the game are said with stand in the language file
(`wording`).

**A button holds its first shortcut only.** One that declares several - `confirm` and
`confirm_2`, Enter and Alt+C - keeps the others nowhere in its object, nor within two pointers of
it; the gui file of a window says them (`units.units`).
"""
import json
import os
import pathlib
import re
from collections.abc import Iterable
from typing import Any

from product import paths
from product.engine import widgettree
from product.voice import wording

# The classes that carry a shortcut: a push button, a check button and a button group.
BUTTONS = ('PushButton', 'CheckButton', 'ButtonGroup')
PLACE: int | None = None


def written() -> dict[str, Any]:
    """`keys.json`: every key of the reader, and the keys of the shortcut file that are no key of
    the keyboard."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'keys.json'), encoding='utf-8') as handle:
        found: dict[str, Any] = json.load(handle)
    return found


WRITTEN = written()
NO_KEY: list[str] = WRITTEN['no key']
# A key the shortcut file writes as a sign, by the name its word has in the language file.
SIGNS = {'+': 'PLUS', '-': 'MINUS', '=': 'EQUALS'}


def shortcut_file() -> dict[str, str]:
    """Binding -> its keys as `game/gui/shortcuts.shortcuts` spells them, empty for a binding
    without keys. Read at every call, so a patch that rebinds a key is followed."""
    text = pathlib.Path(os.path.join(paths.require('GAME'), 'game', 'gui', 'shortcuts.shortcuts')).read_text(encoding='utf-8-sig')
    return dict(re.findall(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([^"]*)"', text, re.MULTILINE))


_BOUND: dict[str, str] | None = None


def bound() -> dict[str, str]:
    """The shortcut file, read once: it does not change while the game runs."""
    global _BOUND
    if _BOUND is None:
        _BOUND = shortcut_file()
    return _BOUND


def use_place(place: int | None) -> None:
    """Publish where a button keeps the name of its shortcut, as the derivation holds it. None on
    a game where it could not be found: then no button says a key, where a wrong place would say
    a wrong one."""
    global PLACE
    PLACE = place


def names_at(buttons: Iterable[int], place: int) -> dict[int, str]:
    """Button -> the string it holds at `place`, for those that hold one."""
    return {address: name for address, name in widgettree.strings(buttons, place).items() if name}


def names_for(addresses: Iterable[int], classes: dict[int, str | None]) -> dict[int, str]:
    """Button -> the name of its shortcut, for the buttons among `addresses` that carry one the
    shortcut file binds; empty while the place is not known."""
    if PLACE is None:
        return {}
    known = bound()
    found = names_at((a for a in addresses if classes.get(a) in BUTTONS), PLACE)
    return {address: name for address, name in found.items() if name in known}


# A key as the hook reports and swallows it: its virtual key, plus one of these for each modifier
# held with it (`dll\input.cpp`).
CTRL, SHIFT, ALT = 0x100, 0x200, 0x400
HELD = {'CTRL': CTRL, 'SHIFT': SHIFT, 'ALT': ALT}
# Keys the shortcut file and `keys.json` spell by name, as virtual keys. A letter, a digit and F1
# to F24 follow from their spelling; these do not.
NAMED_KEYS = {'TAB': 9, 'BACKSPACE': 8, 'RETURN': 13, 'ENTER': 13, 'ESCAPE': 27, 'SPACE': 32, 'HOME': 36,
              'END': 35, 'PAGE_UP': 33, 'PAGE_DOWN': 34, 'LEFT': 37, 'UP': 38, 'RIGHT': 39,
              'DOWN': 40, '-': 0xBD, '=': 0xBB, 'COMMA': 0xBC, 'KP_PLUS': 0x6B, 'KP_MINUS': 0x6D,
              'APPLICATIONS': 0x5D}


def key_of(key: str) -> int:
    """The virtual key for one key as the shortcut file or the map spells it: F1, c, 0, BACKSPACE.
    A spelling it does not know raises KeyError, and the caller says which."""
    key = key.upper()
    if re.fullmatch(r'F\d{1,2}', key):
        return 0x6F + int(key[1:])
    if re.fullmatch(r'[A-Z0-9]', key):
        return ord(key)
    return NAMED_KEYS[key]


def code(written_as: str) -> int:
    """A key with what is held, as the hook reports it: `Ctrl+Down`, `alt+t`. KeyError for a
    spelling it does not know, a mouse button among them."""
    *held, key = written_as.split('+')
    return key_of(key) + sum(HELD[part.upper()] for part in held)


def pressed(name: str) -> int | None:
    """What the hook reports when the key of this shortcut is pressed, or None for a shortcut
    without a key the keyboard has."""
    try:
        return code(bound().get(name, ''))
    except KeyError:
        return None


def spelled(written_as: str) -> str | None:
    """A key as the shortcut file or `keys.json` writes it, as a player reads it: `ctrl+2` is
    Ctrl+2, `RETURN` Enter, `shift+Q` Shift+Q. None for a binding without a key and for a mouse
    button."""
    parts = ['+'] if written_as == '+' else written_as.split('+')
    if not written_as or any(part.lower() in NO_KEY for part in parts):
        return None
    return '+'.join(map(key_word, parts))


def key_word(part: str) -> str:
    """One key, as the language file says it, `key_RETURN`, a digit of the numpad `key_KP_digit`;
    a letter, a digit and F1 to F24 as they are written, and a name the file does not know with
    its first letter a capital. Until 13 December 2026 every name but eight was said that way, so
    the shortcut file's bindings on a numpad digit, `_kp_1`, would have been "Kp_1"."""
    name = SIGNS.get(part, part.upper())
    if wording.has(f'key_{name}'):
        return wording.say(f'key_{name}')
    digit = re.fullmatch(r'KP_(\d)', name)
    if digit:
        return wording.say('key_KP_digit', digit=digit.group(1))
    return name if len(part) == 1 or re.fullmatch(r'F\d+', name) else part.capitalize()


# The keys the reader keeps from the game wherever it is on, as the hook reports them: a shortcut
# on one of them does not reach the game, so it is not said. Enter is the one that matters: it
# clicks the line, so a button that confirms on Enter says Alt+C or nothing.
KEPT = {code(key['key']) for key in WRITTEN['keys'] if not key.get('value') and not key.get('grid')}


def keys(names: Iterable[str]) -> list[str]:
    """The keys a player presses for these shortcuts, each as it is said, `Ctrl+2`: those that
    reach the game, each once."""
    known = bound()
    found: list[str] = []
    for name in names:
        key = spelled(known.get(name, ''))
        if key and pressed(name) not in KEPT and key not in found:
            found.append(key)
    return found


def either(found: list[str]) -> str:
    """Keys for the same thing, as they are said together: `B or Backspace`."""
    return wording.say('keys_or').join(found)


def said(names: Iterable[str]) -> str:
    """The keys a player presses for these shortcuts, as they are said together; empty when none
    of them has a key that reaches the game."""
    return either(keys(names))


def words(name: str) -> str:
    r"""What a shortcut of the game does, by the name the game gives it: `tab_2` is tab 2,
    `close_window` closes the window. The game names its shortcuts nowhere in words
    (`brief\invoer.md`, waar de betekenis vandaan komt), so a name the language file does not
    know is said as it is, with spaces for its underscores."""
    base, number = re.fullmatch(r'(.*?)(?:_(\d+))?', name).groups()     # type: ignore[union-attr]
    if wording.has(f'shortcut_{base}'):
        return wording.say(f'shortcut_{base}', number=number or '').strip()
    return name.replace('_', ' ')
