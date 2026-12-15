"""Words for a value: a data function of the game as the concept or the words a player hears."""
import re

from product.disk import concepts, gamewords

CHAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
# A quoted argument is the game's own key for something, unless it starts with a type in brackets:
# then it is a number written with its type, '(int32)0', and names nothing.
QUOTED = re.compile(r"'([^'(][^']*)'")
ANY_QUOTED = re.compile(r"'[^']*'")
# A call without arguments inside a chain, `Character.MakeScope().ScriptValue`, is still one chain.
EMPTY_CALL = re.compile(r'\(\s*\)')
# The words of a call that counts: `GetNumberOfValidInteractionsWithFilter`, `GetTabItemsCount`.
COUNTS = re.compile(r'^(number|num)\b|\bcount\b')
# A call on an object that hands something to another call rather than giving the value: the
# object itself, `Character.Self`, or a name that builds a key, `PdxGuiWidget.AccessParent.GetName`.
ARGUMENT = re.compile(r'^(Self|GetName\w*)$')
# Engine helpers that wrap a value without saying anything about it. Skipping them is what turns
# `GetDataModelSize(LedgerWindow.GetWars)` into wars instead of into data model size.
PLUMBING = ('GetDataModelSize', 'Add_int32', 'Subtract_int32', 'Multiply_int32', 'Divide_int32',
            'Select_int32', 'Select_CString', 'Select_float', 'Select_CFixedPoint',
            'FixedPointToInt', 'Concatenate', 'AddTextIf', 'Localize',
            'NotZero', 'IsZero', 'Not', 'And', 'Or')
# A condition says whether and not what: the first argument of a `Select_`, which picks a colour
# or one of two values. The war overview read its losses as "not zero 0" and the men-at-arms view
# a cost as "is valid" (10 December 2026). The capital after it keeps `Issue` and `Canal` out.
CONDITION = re.compile(r'(?:Is|Has|Can|Should|GreaterThan|LessThan|EqualTo|NotEqualTo|ObjectsEqual)(?![a-z])')
# Words in front of a name that say how the game got or shaped the value; the game's own
# spelling, `GetFormatedValue`, included.
VERBS = ('Get', 'Access', 'Calculate', 'Calc', 'Formated', 'Formatted')
GENERIC = ('value', 'text', 'name', 'size', 'count', 'string', 'int')


def words_of(word: str) -> str:
    """A name in the game's spelling as words, a run of capitals kept: GetSoldierCount -> soldier
    count, MAACap -> MAA cap."""
    out: list[str] = []
    piece = ''
    for at, letter in enumerate(word):
        following = word[at + 1] if at + 1 < len(word) else ''
        starts = letter.isupper() and piece and (not piece[-1].isupper() or following.islower())
        if starts:
            out.append(piece)
            piece = ''
        piece += letter
    out.append(piece)
    return ' '.join(part if part.isupper() and len(part) > 1 else part.lower()
                    for part in out if part).strip()


def keys_taken(call: str, head: str) -> list[str]:
    """The quoted keys a call takes inside its own brackets, not those of a call nested in them,
    and not a number written with its type."""
    at = call.find(head + '(')
    if at < 0:
        return []
    inside = re.sub(r"'\([^']*'", '', call[at + len(head) + 1:])
    depth, kept = 0, []
    for letter in inside:
        if letter == '(':
            depth += 1
        elif letter == ')':
            if depth == 0:
                break
            depth -= 1
        elif depth == 0:
            kept.append(letter)
    found: list[str] = QUOTED.findall(''.join(kept))
    return found


def name_of(model: str) -> str:
    """A data function as words for the player, GetOptions -> options: its own words
    (`own_name`), or the kind of object it is called on where those are only a generic name.

    A bare call around an object only formats it: the total unmet need of a trade market said
    "(int32)0", its last quoted argument (12 December 2026, Harold)."""
    own, kind = own_name(model)
    if own is not None:
        return own
    for suffix in ('Item', 'Window', 'View', 'Data'):
        if kind.endswith(suffix) and len(kind) > len(suffix):
            kind = kind[:-len(suffix)]
    return words_of(kind).strip()


def own_name(model: str) -> tuple[str | None, str]:
    """(a data function as words of its own, None where those are only a generic name such as
    value; the kind of object it is called on): the first call on an object, without verbs,
    wrappers, conditions, lookup and format tail, and a key it takes itself instead."""
    call = EMPTY_CALL.sub('', model.strip('[]').split('|')[0].strip())
    found: list[str] = CHAIN.findall(ANY_QUOTED.sub('', call))      # no groups, so whole matches
    chains = [one for one in found
              if one.split('.')[-1] not in PLUMBING and not CONDITION.match(one.split('.')[-1])]
    on_object = [one for one in chains if '.' in one and not ARGUMENT.match(one.split('.')[-1])]
    head = (on_object or chains or [call])[0]
    kind = head.split('.')[0]
    word = head.split('.')[-1]
    for prefix in VERBS:
        word = word.removeprefix(prefix)
    for suffix in ('String', 'Text', 'ByIndex'):
        if word.endswith(suffix) and len(word) > len(suffix):
            word = word[:-len(suffix)]

    spelled = words_of(word)
    taken = keys_taken(call, head)
    if taken and not COUNTS.search(spelled):
        return taken[0].replace('_', ' ').strip(), kind
    if any(part in GENERIC for part in spelled.lower().split()):
        quoted: list[str] = QUOTED.findall(call)    # one group, so its text per match
        if quoted:
            return quoted[-1].replace('_', ' ').strip(), kind
    return (None if spelled.lower() in GENERIC else spelled.strip()), kind


def label_of(model: str) -> str:
    """What names a value or a list: the concept of the game that the words of its data function
    name, in the language of the game, else those words (`name_of`).

    Over the 271 harvested windows 25 of the 135 names of a number have a concept, and 20 of
    the 128 names of a list (13 December 2026)."""
    return concept_of(model) or name_of(model)


def names_itself(model: str) -> bool:
    """Does a concept of the game name this data function by its own words, Prowess for
    `Character.GetProwess`, and not only by the kind of object it is called on, as Skill names
    `SkillItem.GetValue` without saying which skill?"""
    return own_name(model)[0] is not None and concept_of(model) is not None


def concept_of(model: str) -> str | None:
    """The concept of the game that the words of a data function name, in the language of the game,
    or None."""
    said = name_of(model)
    found = concepts.explained(said.replace(' ', '_').lower(), words_table()) if said else None
    return found[0] if found else None


NUMBER = re.compile(r'^[\d+\-.,%/ ]+$')


def words_table() -> dict[str, str]:
    """The localisation, which `gamewords.localization` reads once a run."""
    return gamewords.localization()
