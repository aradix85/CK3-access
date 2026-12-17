"""The records of the harvest: their shape, and what is on disk of them."""
import json
import os
import pathlib
from collections.abc import Mapping
from typing import Literal, TypedDict

from product import paths
from product.engine import recorded
from tools.ck3 import viewbuttons

OUT = paths.HARVEST
MAP = os.path.join(paths.REPORTS, 'windows.json')
OPENERS = os.path.join(paths.REPORTS, 'openers.json')


class Header(TypedDict):
    """What every record of one round shares: when, which build, which game, which derivation."""
    measured: str
    exe: str
    game_date: str | None
    baseline: list[str]
    player: int
    player_name: str | None
    fields: dict[str, int]


class Recognised(TypedDict):
    """One line the recogniser read: its rectangle in the capture, and the text."""
    rect: list[int]
    text: str


class Capture(TypedDict):
    """The window as pixels, and what the recogniser read in it."""
    capture: str
    size: list[int]
    recognised: list[Recognised]


class Beside(TypedDict):
    """What only the measuring tools ask of a widget, kept beside the tree the reader takes: its own
    place and size, its two scales and whether it is scrolled out of view."""
    own_rect: list[float]
    scale: list[float]
    clipped: bool


class Record(Header, Capture):
    """One harvested window as its file in the harvest keeps it, `views` holding every view without a
    window name that a press brought it up along (`reached_views`)."""
    window: str
    opened: Literal[True]
    attempts: int
    file: str | None
    route: str
    views: list[str]
    address: str
    widgets: int
    tree_size: int
    seconds: float
    tree: list[recorded.Harvested]
    beside: dict[str, Beside]
    boxes: int
    confirmed: int
    offscreen: int


class ChainRecord(Record):
    """A window a chain route reached, and what came up with it."""
    opened_with: list[str]


class Refused(TypedDict):
    """A window that did not open, and whether the state came back after it."""
    window: str
    opened: Literal[False]
    state_returned: bool
    reason: str


def player_route(record: Mapping[str, object]) -> bool:
    """Did this record open its window as a player does, by a key, a click, a chain, by hand or by
    itself, and not through `GUI.CreateWidget`?"""
    return bool(record['opened']) and not str(record['route']).startswith('GUI.CreateWidget')


def player_record(name: str) -> bool:
    """Has `name` a record from a player route, and not only one the console made, or a refusal?"""
    path = os.path.join(OUT, name + '.json')
    return os.path.exists(path) and player_route(json.loads(pathlib.Path(path).read_text(encoding='utf-8')))


def records_on_disk() -> dict[str, Record | Refused]:
    """Every record of the harvest, opened or refused, by its window."""
    records: dict[str, Record | Refused] = {}
    for path in pathlib.Path(OUT).glob('*.json'):
        record: Record | Refused = json.loads(path.read_text(encoding='utf-8'))
        records[record['window']] = record
    return records


def measured_buttons() -> list[viewbuttons.Button]:
    """The buttons of the click round, as the openers report keeps them."""
    buttons: list[viewbuttons.Button] = json.loads(pathlib.Path(OPENERS).read_text(encoding='utf-8'))['buttons']
    return buttons


def reached_views(records: dict[str, Record | Refused], buttons: list[viewbuttons.Button]) -> dict[str, list[str]]:
    """View -> the windows a press of it brought up, for every view whose windows all have a
    record from a player route, read from the records and the click round."""
    seen: dict[str, set[str]] = {}
    for window, record in records.items():
        if record['opened']:
            for view in record['views']:
                seen.setdefault(view, set()).add(window)
    for button in buttons:
        opens = button.get('opens')
        if button['via'] == 'onclick' and opens:
            seen.setdefault(button['target'], set()).update(opens)
    return {view: sorted(windows) for view, windows in seen.items()
            if all(window in records and player_route(records[window]) for window in windows)}


def note_view(window: str, view: str) -> None:
    """Write `view` into the record of `window`, which a press of it was seen to bring up; the record
    is otherwise kept as it was."""
    path = pathlib.Path(OUT, window + '.json')
    record: Record = json.loads(path.read_text(encoding='utf-8'))
    if view not in record['views']:
        record['views'].append(view)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
