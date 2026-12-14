"""The word for an icon the game draws in a text, as the game itself gives it.

An icon is a code in the text, `\\x16gold_icon!`, by the name of a `texticon` of the gui files; a
texticon carries a picture and no word. So the word comes from the concepts of the game, which do
carry one (counted 13 December 2026 over the 747 icons in the texts of the 271 harvested windows,
1.21.1.1):

- **An icon in a concept link says that concept**: "Average Cost: \\x15TOOLTIP:GAME_CONCEPT,gold_i
  \\x16gold_icon!\\x15! 310" is "Average Cost: Gold 310". The link is the game's own statement of
  what the picture means, the tooltip a sighted player gets on it: 357 of the 747.
- **An icon in no link, before a number, says the concept it is the icon of, where the files say
  so**: the number's unit, "Total Cost: Piety 2410". The concept is the one named as the icon less
  `_icon` and what follows, with an alias `<concept>_i` of its own, as `gold` has `gold_i`, which
  the localisation writes as that very icon. So a faith's own piety icon is Piety, a dynasty's
  prestige Renown. Before a word the icon is a picture beside a label: the message settings draw
  `opinion_icon` before "Popup". Looser rules said wrong words: the localisation gives
  `warning_icon` as the icon of the extreme game rule, and the gold coin is the picture of
  Income as much as of Gold.
- **A state in front of a sentence** is named in `icons.txt`, and has its word in the language
  file (`wording`): the red warning, the ticked and the empty box of a list of requirements.

The rest says nothing, as before: a picture beside words that say what it is, "|aptitude:1!
Pathetic", or one the game names nowhere. And a word the text says right beside the icon is not
said twice: "Piety: \\x16piety_icon! +5" stays "Piety: +5", "Army Gold Maintenance: -20%" too.

Product side: nothing here loads a measuring tool.
"""
import pathlib
import re

from product.disk import concepts, guiparse
from product.engine import widgettree
from product.voice import wording

STATES: list[str] = guiparse.data(pathlib.Path(__file__).with_name('icons.txt'))['states']
ICON = re.compile('\x16([^ !\x15\x16]*)!')
CODE = re.compile('\x15(!|[^ !]* )')
CONCEPT = 'TOOLTIP:GAME_CONCEPT,'
# An icon is named after its concept with `_icon` behind it, and sometimes more: piety_icon_christian.
STEM = re.compile(r'^(.*?)_icon(?:_\w+)?$')
# What an icon in no link is the unit of: a number after it, signed or not, or nothing at all.
UNIT = re.compile(r'^$|^[+\-−]?\d')
WORD = re.compile(r'[^\W\d_]{3,}')


def link_around(raw: str, at: int) -> str | None:
    """The key of the innermost concept link that is open at this place of a text."""
    open_codes: list[str] = []
    for code in CODE.finditer(raw, 0, at):
        if code.group(1) == '!':
            if open_codes:
                open_codes.pop()
        else:
            open_codes.append(code.group(1))
    inner = next((code for code in reversed(open_codes) if code.startswith(CONCEPT)), None)
    return inner[len(CONCEPT):].strip() if inner else None


def concept_name(concept: str | None, words: dict[str, str]) -> str:
    """The name the localisation gives a concept, as a player reads it; '' for none."""
    said = words.get(f'game_concept_{concept}') if concept else None
    return (concepts.plain(said, words) or '') if said else ''


def own_concept(name: str) -> str | None:
    """The concept an icon is the icon of, by the files: named as the icon less `_icon`, with an
    alias `<concept>_i` of its own."""
    aliases = concepts.aliases()
    stem = STEM.match(name)
    key = stem.group(1) if stem else name
    return key if aliases.get(key) == key and aliases.get(f'{key}_i') == key else None


def near(said: str, before: str, after: str) -> bool:
    """Does the text say this word already, among the last three words before the icon or the
    first three after it: "Prowess: \\x16prowess icon" and "Army Gold Maintenance: \\x16gold"."""
    close = {one.lower() for one in WORD.findall(before)[-3:] + WORD.findall(after)[:3]}
    return bool(close & {one.lower() for one in WORD.findall(said)})


def spoken(raw: str, words: dict[str, str]) -> str:
    """A text as it is said: every icon its word (`word`), then the markup taken off."""
    if '\x16' not in raw:
        return widgettree.strip_markup(raw)
    parts: list[str] = []
    at = 0
    for found in ICON.finditer(raw):
        before, after = widgettree.strip_markup(raw[:found.start()]), widgettree.strip_markup(raw[found.end():])
        said = word(found.group(1).split(':')[0], link_around(raw, found.start()), before, after, words)
        parts += [raw[at:found.start()], f' {said} ' if said else '']
        at = found.end()
    parts.append(raw[at:])
    return widgettree.strip_markup(''.join(parts))


def written(sentence: str, words: dict[str, str]) -> str:
    """A sentence of the localisation files as it is said: an icon written `@name!` is the code the
    game draws it as (`spoken`)."""
    return spoken(WRITTEN.sub('\x16\\1!', sentence), words)


WRITTEN = re.compile(r'@([\w:]+)!')


def word(name: str, link: str | None, before: str, after: str, words: dict[str, str]) -> str:
    """The word for one icon between these texts: a state `icons.txt` names, the concept of the
    link around it, or before a number it is the unit of the concept it is the icon of, but not a
    word the text says right beside it, and nothing where the game names the icon nowhere."""
    if name in STATES:
        return wording.say(f'icon_{name}')
    if link:
        said = concept_name(concepts.aliases().get(link), words)
    elif UNIT.match(after):
        said = concept_name(own_concept(name), words)
    else:
        said = ''
    return '' if said and near(said, before, after) else said
