r"""The pairing over the whole harvest as one report: where every text comes from on disk, what the
files leave unexplained, and per window how many widgets land on their own name.

Usage:  python -m tools.ck3.pairingreport

Writes `reports\pairing.json`; it reads the harvest and the gui files, so it runs without the game.
"""
import collections
import glob
import json
import os
import pathlib
import re

from product import paths
from product.disk import gamewords, guibuild, guimap
from product.engine import recorded, widgettree
from product.reading import widgets
from product.reading.pairing import pairs

# The head of a data function call: `[Character.GetName]` names Character, `[GetPlayer]` names
# GetPlayer. Only the head is taken, because that is the object the text is about and the rest is
# the question asked of it.
FUNCTION = re.compile(r'\[([A-Za-z_][A-Za-z_0-9]*)')

# `@warning_icon!` is an icon the game draws in place of the token, so it is in the localization
# and never in the text. Sibling of `gamewords.strip_style`, which does the same for `#weak ... #!`.
ICON = re.compile(r'@\w+!')


def text_source(source: guibuild.Node, localization: dict[str, str]) -> str:
    """What fills this widget: a key, a data function, both, a sentence written in the file
    (`raw_text`), a placeholder the code fills at run time, or a key quoting another, `$OTHER_KEY$`.

    Counting the placeholder as an ordinary key put the agreement between key and screen at 57 per
    cent."""
    key = guibuild.written(source)
    if not key:
        return 'no key on disk'
    if key == guibuild.attribute(source, 'raw_text') and key not in localization:
        return 'data function' if '[' in key else 'sentence in the file'
    if key == gamewords.PLACEHOLDER:
        return 'placeholder, code fills it'
    if '[' in key:
        return 'data function'
    if key not in localization:
        return 'key not in localization'
    value = localization[key]
    if '[' in value:
        return 'data function through key'
    return 'key quoting another key' if '$' in value else 'plain key'


UNEXPLAINED = ('placeholder, code fills it', 'no key on disk', 'no source on disk')

# Digits plus the punctuation a number carries. Everything with a letter left over is a word,
# and a word says what it is; a bare number does not.
NUMBER_NOISE = set('+-.,%()/:kKmM ')


# The folders of the developers' tools: debug menus and watch windows, the node editor of the
# particle and texture editors, and the search of the gui tools.
DEVELOPER_FOLDERS = ('gui/debug/', 'gui/node_editor/', 'gui/particle_editor/', 'gui/applicationutils/')


def developer_window(name: str, path: str) -> bool:
    """Is this window the developers' own tooling, by its gui file in one of `DEVELOPER_FOLDERS` or
    the word debug in its name, so that a leftover text in it needs no origin?"""
    return path.startswith(DEVELOPER_FOLDERS) or 'debug' in name


def bare_number(text: str) -> bool:
    """A text that is only a number, such as `150` with no word beside it, which cannot be read out
    as a sentence."""
    if not any(character.isdigit() for character in text):
        return False
    return not ''.join(character for character in text
                       if not character.isdigit() and character not in NUMBER_NOISE)


def unexplained(count: collections.Counter[str], kind: str, context: tuple[str, ...],
                built: recorded.Harvested, developer: bool, drawn: bool) -> None:
    """The texts the gui files do not predict, counted by whether they inherit a data context, sit
    in a window a player opens, are a bare number, and are drawn.

    Of the 403 bare numbers in player windows 3 were drawn (22 October 2026)."""
    if kind not in UNEXPLAINED:
        return
    count['unexplained'] += 1
    if context:
        count['unexplained with data context'] += 1
    if developer:
        count['unexplained in developer windows'] += 1
        return
    count['unexplained in player windows'] += 1
    count['unexplained in player windows, drawn'] += drawn
    if bare_number(widgettree.strip_markup(built['text'] or '').strip()):
        count['unexplained bare number in player windows'] += 1
        count['unexplained bare number in player windows, drawn'] += drawn


REPORT = os.path.join(paths.PROJECT, 'reports', 'pairing.json')
# The key of the report under which each window keeps [on its own name, named] (`sweep`).
OWN_NAME = 'on their own name, per window'


def sweep() -> tuple[collections.Counter[str], collections.Counter[str], collections.Counter[str],
                     dict[str, list[int]]]:
    """Every harvested window paired as one tally, with per window [on its own name, named], the
    score a patch moves; about twenty seconds for 204 windows.

    Laid against the files of 1.21 the harvest of 1.20 lost 7928 of 77059 (24 November 2026)."""
    table, local, known, root = guimap.tables()
    localization = gamewords.localization()

    count: collections.Counter[str] = collections.Counter()
    functions: collections.Counter[str] = collections.Counter()
    unplaced: collections.Counter[str] = collections.Counter()
    own_name: dict[str, list[int]] = {}
    for record_path in sorted(glob.glob(os.path.join(paths.HARVEST, '*.json'))):
        window = os.path.basename(record_path)[:-5]
        record = json.loads(pathlib.Path(record_path).read_text(encoding='utf-8'))
        if not record.get('opened') or window not in known:
            continue
        count['windows'] += 1
        count['widgets in harvest'] += len(record['tree'])
        developer = developer_window(window, known[window][0])
        seen = 0
        scored = own_name[window] = [0, 0]
        rows_here = pairs(window, table, local, known, root, record)
        by_address = {built['address']: source for source, built, _ in rows_here}
        live = {built['address']: built for built in record['tree']}
        for source, built, context in rows_here:
            seen += 1
            if built['name']:
                count['named live widgets'] += 1
                scored[1] += 1
                if source is not None and guibuild.attribute(source, 'name') == built['name']:
                    count['named live widgets on their own name'] += 1
                    scored[0] += 1
            if not built['text']:
                continue
            drawn = widgets.on_screen(built, live, record['size'])
            count['texts'] += 1
            if source is None:
                # A button carries its caption, and the engine hangs a text box the files do not
                # declare under it to draw it: the paired button answers for that box.
                above = by_address.get(built['parent'])
                if above is not None and guibuild.written(above):
                    count['caption of the widget above'] += 1
                    source = above
                else:
                    count['no source on disk'] += 1
                    unplaced[window] += 1
                    unexplained(count, 'no source on disk', context, built, developer, drawn)
                    continue
            count['paired'] += 1
            if context:
                count['with data context'] += 1
            kind = text_source(source, localization)
            count[kind] += 1
            unexplained(count, kind, context, built, developer, drawn)
            key = guibuild.written(source)
            if kind == 'data function' and key is not None:
                for name in FUNCTION.findall(key):
                    functions[name] += 1
            if kind in ('plain key', 'sentence in the file') and key is not None:
                # The sentence the file promises against what was on screen. White space is layout:
                # a line break in the localization stands in memory as a space (22 October 2026).
                shown = ' '.join(widgettree.strip_markup(built['text'] or '').split())
                sentence = localization[key] if kind == 'plain key' else key
                expected = ' '.join(ICON.sub('', gamewords.strip_style(sentence)).split())
                count[f"{kind} {'agrees' if shown == expected else 'differs'}"] += 1
        if seen != len(record['tree']):
            raise AssertionError(f"{window}: the walk saw {int(seen)} of the {len(record['tree'])} harvested widgets - a share of "
                                 'texts is only worth anything against the whole tree')
    count['data functions together'] = (count['data function']
                                        + count['data function through key'])
    return count, functions, unplaced, own_name


def harvested_at() -> str:
    """When the newest record in the harvest was measured: which harvest a report drawn from it
    describes, written into the report so that `tools.check` can see a report outlive its harvest."""
    moments: list[str] = [record['measured'] for path in glob.glob(os.path.join(paths.HARVEST, '*.json'))
                          if 'measured' in (record := json.loads(pathlib.Path(path).read_text(encoding='utf-8')))]
    return max(moments)


def main() -> None:
    count, functions, unplaced, own_name = sweep()
    report: dict[str, str | int | dict[str, int] | dict[str, list[int]]] = dict(count)
    report['harvest'] = harvested_at()
    report['top functions'] = dict(functions.most_common(20))
    # Which windows the leftover texts sit in, so that the share in the developers' own windows can
    # be recomputed after the next round.
    report['no source on disk, per window'] = dict(unplaced.most_common())
    report[OWN_NAME] = own_name
    pathlib.Path(REPORT).write_text(json.dumps(report, indent=1, sort_keys=True), encoding='utf-8')
    width = max(len(k) for k in count)
    for key in sorted(count):
        print(f'{key!s:<{width}} {int(count[key]):6d}')
    print(f'\nwritten to {os.path.relpath(REPORT, paths.PROJECT)}')


if __name__ == '__main__':
    main()
