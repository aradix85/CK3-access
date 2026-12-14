"""The keys of the reader from `keys.json`, by their code as the hook reports them, and what
each does from the language file.
"""
from typing import TypedDict

from product import hotkeys, wording


class Key(TypedDict, total=False):
    """One key of the reader as `keys.json` writes it."""
    key: str            # as a player reads it: Ctrl+Down
    action: str         # the method of the reader it calls
    step: int | list[int]   # the argument of that method, where it takes one: for walk, cells east and north
    always: bool        # claimed while the reader is off
    value: bool         # claimed only on a line that carries a value to step
    grid: bool          # claimed only while the map grid is open


# **Every key of the reader stands in `keys.json`**: the reader claims from it and Ctrl+F1 reads
# it out, with what it does from the language file (`does`), so no key is written down twice (her
# demand of 11 December 2026). Why each of them is free: `brief\invoer.md`, wat er gebonden is.
KEYS: list[Key] = hotkeys.WRITTEN['keys']
# A key as the DLL reports and swallows it is its code plus what is held (`hotkeys.code`), so a
# claimed key is claimed bare: ctrl+up is another key than up and stays with the game.
BOUND: dict[int, Key] = {hotkeys.code(key['key']): key for key in KEYS}


def codes_of(action: str, step: int | None = None) -> tuple[int, ...]:
    """The key codes bound to one action of the reader, in the order of the file."""
    return tuple(code for code, key in BOUND.items()
                 if key['action'] == action and key.get('step') == step)


UP, DOWN = codes_of('move', -1)[0], codes_of('move', 1)[0]
JUMP_UP, JUMP_DOWN = codes_of('jump', -1)[0], codes_of('jump', 1)[0]
LEFT, RIGHT = codes_of('adjust', -1)[0], codes_of('adjust', 1)[0]
EXPLAIN, BACK, TOGGLE, HELP, WHERE = (codes_of(action)[0] for action in ('explain', 'back', 'toggle', 'help', 'where'))
# Enter with a modifier is a click with that modifier: the player holds the key for real, and a
# click posted meanwhile counts as one with it (measured 10 December 2026, `brief\invoer.md`).
PRESS = codes_of('press')
ENTER = PRESS[0]
CONTEXT = codes_of('context')       # Shift+F10 and the Applications key, the right click of Windows
# Shift, ctrl and alt themselves, either side. None of the 927 bindings of the game is a modifier
# alone (read in its shortcut file, 11 December 2026), and ctrl is what silences NVDA.
MODIFIER_KEYS = (16, 17, 18)


def does(key: Key) -> str:
    """What a key of the reader does, in a sentence of the language file: its key there is the
    key as `keys.json` writes it, in small letters with _ for +, `does_ctrl_f1`."""
    return wording.say('does_' + key['key'].lower().replace('+', '_'))
