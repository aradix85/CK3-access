"""The grammar of the game's files: a gui file, or any file of the game in the same format, as
entries, and the product's own data files in that format as plain values.

Forty-one gui files start with a byte order mark, so every file is read as utf-8-sig.
"""
import pathlib
import re
from collections.abc import Iterator
from typing import Any, TypedDict

# One token: its kind, its text, and the line it starts on.
Token = tuple[str, str, int]


class Entry(TypedDict):
    """One entry of a parsed file, in one of the four shapes `parse` describes."""
    key: str | None
    arg: str | None
    value: str | None
    body: 'list[Entry] | None'


class GuiError(Exception):
    """Raised where a file does not fit the grammar, and swallowed nowhere but in `pairing`, where a
    decision without a gui file of its own counts as a widget the files do not describe."""


TOKEN = re.compile(r'''
      (?P<space>\s+)
    | (?P<comment>\#[^\n]*)
    | (?P<string>"(?:[^"\\]|\\.)*")
    | (?P<punct>[{}=])
    | (?P<word>[^\s{}="\#]+)
''', re.VERBOSE)


def tokens(text: str) -> list[Token]:
    """The file as a flat list of (kind, text, line), comments and whitespace dropped and a `#` inside a
    quoted string kept as text."""
    out: list[Token] = []
    at, line = 0, 1
    while at < len(text):
        found = TOKEN.match(text, at)
        # Every alternative of TOKEN is a named group, so a match always names its kind.
        if not found or found.lastgroup is None:
            raise GuiError(f'line {int(line)}: cannot read character {text[at]!r}')
        body = found.group()
        at = found.end()
        kind = found.lastgroup
        if kind not in ('space', 'comment'):
            out.append((kind, body[1:-1] if kind == 'string' else body, line))
        line += body.count('\n')
    return out


def _entry(key: str | None, arg: str | None = None, value: str | None = None,
           body: list[Entry] | None = None) -> Entry:
    return {'key': key, 'arg': arg, 'value': value, 'body': body}


def parse(text: str) -> list[Entry]:
    """A file as a list of entries, each a key with at most one of a value and a body: an attribute
    `key = value`, a child `key = { ... }`, a template `type NAME = PARENT { }`, a slot
    `block "NAME" { ... }`, and a bare token as an entry without a key."""
    found = tokens(text)
    at, out = _block(found, 0, out=[])
    if at != len(found):
        raise GuiError(f'stray {found[at][1]!r} after the last block')
    return out


def _block(found: list[Token], at: int, out: list[Entry]) -> tuple[int, list[Entry]]:
    """Entries until the matching `}` or the end of the file, and where it stopped."""
    while at < len(found):
        kind, body = found[at][0], found[at][1]
        if body == '}' and kind == 'punct':
            return at + 1, out
        at, entry = _one(found, at)
        out.append(entry)
    return at, out


def _want(found: list[Token], at: int, body: str) -> int:
    if at >= len(found) or found[at][1] != body:
        if at >= len(found):
            raise GuiError(f'expected {body!r} at the end of the file')
        raise GuiError(f'line {int(found[at][2])}: expected {body!r}, found {found[at][1]!r}')
    return at + 1


def _skip_equals(found: list[Token], at: int) -> int:
    """`block "x" {}` and `block = "x" {}` both occur, and both spellings of `blockoverride`, so an
    `=` there is skipped.

    Eleven of the 563 files use the second form (26 August 2026)."""
    return at + 1 if at < len(found) and found[at][1] == '=' and found[at][0] == 'punct' else at


def _body(found: list[Token], at: int) -> tuple[int, list[Entry]]:
    at = _want(found, at, '{')
    return _block(found, at, out=[])


def _one(found: list[Token], at: int) -> tuple[int, Entry]:
    """One entry, starting at `at`."""
    kind, word, line = found[at]
    at += 1
    if kind == 'punct':
        if word == '{':
            # An unnamed block inside a block. No gui file does this, but the game's script files
            # do - a list whose items are themselves blocks - and the same grammar reads both, so
            # refusing here would mean a second parser for the data folders.
            at, body = _block(found, at, out=[])
            return at, _entry(None, body=body)
        raise GuiError(f'line {int(line)}: a stray {word!r}')

    if word in ('block', 'blockoverride'):
        at = _skip_equals(found, at)
        name = found[at][1]
        at, body = _body(found, at + 1)
        return at, _entry(word, arg=name, body=body)

    if word == 'types':
        name = found[at][1]
        at, body = _body(found, at + 1)
        return at, _entry(word, arg=name, body=body)

    # `template = peasant_faction_leader_template` with no body is an attribute: a character
    # created in a script names the template it is made from (common/casus_belli_types, 1.21).
    if word in ('template', 'local_template'):
        at = _skip_equals(found, at)
        name = found[at][1]
        if at + 1 < len(found) and found[at + 1][:2] == ('punct', '{'):
            at, body = _body(found, at + 1)
            return at, _entry(word, arg=name, body=body)
        return at + 1, _entry(word, value=name)

    # `type = title_type_holy_order` is an attribute and no template: the landed titles carry it
    # since 1.21, and the map data is read with this grammar.
    if word in ('type', 'local_type') and found[at][:2] != ('punct', '='):
        name = found[at][1]
        at = _want(found, at + 1, '=')
        parent = found[at][1]
        at += 1
        if at < len(found) and found[at][1] == '{':
            at, body = _body(found, at)
            return at, _entry(word, arg=name, value=parent, body=body)
        return at, _entry(word, arg=name, value=parent)

    if at < len(found) and found[at][1] == '=' and found[at][0] == 'punct':
        at += 1
        if found[at][1] == '{' and found[at][0] == 'punct':
            at, body = _body(found, at)
            return at, _entry(word, body=body)
        return at + 1, _entry(word, value=found[at][1])

    if at < len(found) and found[at][1] == '{' and found[at][0] == 'punct':
        at, body = _body(found, at)
        return at, _entry(word, body=body)

    return at, _entry(None, value=word)


def read(path: str) -> list[Entry]:
    return parse(pathlib.Path(path).read_text(encoding='utf-8-sig', errors='replace'))


def walk(nodes: list[Entry]) -> Iterator[Entry]:
    """Every entry in a parsed file, at any depth."""
    for entry in nodes:
        yield entry
        if entry['body']:
            yield from walk(entry['body'])


NUMBER = re.compile(r'-?\d+(?:\.\d+)?')


def data(path: pathlib.Path) -> Any:
    """One data file of the product as JSON would give it, so that the product reads its tuning with
    the one grammar it needs for the game's files anyway."""
    return _plain(parse(path.read_text(encoding='utf-8-sig')))


def _plain(nodes: list[Entry]) -> Any:
    """A block as a dict of its keys, or as a list where nothing in it has a key; a key that stands
    twice, or a key beside a bare value, is a fault in the file."""
    if all(entry['key'] is None for entry in nodes):
        return [_value(entry) for entry in nodes]
    out: dict[str, Any] = {}
    for entry in nodes:
        key = entry['key']
        if key is None or key in out:
            raise GuiError(f'{key or entry["value"]!r}: a data file holds a key once, and no bare value beside one')
        out[key] = _value(entry)
    return out


def _value(entry: Entry) -> Any:
    """The value of one entry: a block by `_plain`, yes and no as a truth, a number as a number, and
    other text as it stands."""
    word = entry['value']
    if entry['body'] is not None and entry['arg'] is None:
        return _plain(entry['body'])
    if word is None or entry['arg'] is not None:
        raise GuiError(f'{entry["key"]!r}: a template or a block has no place in a data file')
    if word in ('yes', 'no'):
        return word == 'yes'
    if NUMBER.fullmatch(word):
        return float(word) if '.' in word else int(word)
    return word
