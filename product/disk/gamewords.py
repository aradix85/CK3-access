"""The game's own sentences: the localization of every layer in the language the game shows, and
its style markup.
"""
import functools
import json
import os
import pathlib
import re
from collections.abc import Iterable

from product import paths

# A sentence runs from the first quote to the last one on its line, because it may hold quotes
# of its own (`"#EMP You failed too?!#!" yells ...`); what follows the last quote is a comment.
# Until 10 December 2026 the line had to end at that quote, which dropped every sentence with a
# comment behind it: 12526 lines of 1.21.1.1, 10618 of them in the folders `names` and
# `dynasties`, so `Ning_5BE7: "Níng" # 寧` was no key. No comment in those files holds a quote.
LOCALIZATION = re.compile(r'^\s*([^\s:#][^\s:]*):\s*\d*\s*"(.*)"[^"]*$')
# The game's own setting in pdx_settings.txt: `"language"={ version=0 value="l_english" }`.
LANGUAGE = re.compile(r'"language"\s*=\s*\{[^}]*?value\s*=\s*"l_(\w+)"')


def game_language() -> str:
    """The language the game shows, as `pdx_settings.txt` sets it, else the default of its
    launcher's settings layout, `english` on 1.21.1.1."""
    found = LANGUAGE.search(pathlib.Path(paths.require('SETTINGS')).read_text(encoding='utf-8-sig', errors='replace'))
    if found:
        return found.group(1)
    layout = json.loads(pathlib.Path(paths.require('GAME'), 'launcher', 'settings-layout.json').read_text(encoding='utf-8-sig'))
    default: str = next(setting['default'] for group in layout for setting in group.get('settings', [])
                        if setting.get('name') == 'language')
    return default.removeprefix('l_')


@functools.cache
def localization() -> dict[str, str]:
    """Key -> sentence from the localization files of every layer and the active mods in the game's
    language, a later layer replacing a key, read once a run.

    Reading only the folder `english` of the game left out the keys of the engine, among them the
    bullet 406 lines of the concept descriptions quote (11 December 2026)."""
    language = game_language()
    game = paths.require('GAME')
    folders = [os.path.join(game, layer, 'localization') for layer in ('clausewitz', 'jomini', 'game')]
    folders += [os.path.join(folder, 'localization') for folder in paths.mod_folders()]
    out: dict[str, str] = {}
    for base in folders:
        for root, below, names in os.walk(base):
            below.sort()
            for name in sorted(names):
                if not name.endswith(f'l_{language}.yml'):
                    continue
                with open(os.path.join(root, name), encoding='utf-8-sig',
                                 errors='replace') as file:
                    out.update(keyed(file))
    return out


def keyed(lines: Iterable[str]) -> dict[str, str]:
    """Key -> sentence from the lines of one localisation file, a written backslash n a line break, as
    the reader's own sentences are written too (`wording`)."""
    out: dict[str, str] = {}
    for line in lines:
        found = LOCALIZATION.match(line)
        if found:
            out[found.group(1)] = found.group(2).replace('\\n', '\n')
    return out


STYLE = re.compile(r'#[A-Za-z0-9_;:,]+\s|#!')
PLACEHOLDER = 'DEFAULT_TEXT'


def strip_style(text: str | None) -> str:
    """The style markup as the localization files write it, `#weak ... #!`, taken off; the byte codes
    in a widget are `widgettree.strip_markup`'s."""
    return STYLE.sub('', text or '')
