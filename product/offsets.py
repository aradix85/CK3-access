"""The derived offsets: their shape, the file that keeps them under a key of the exe, and
handing them to the channel and the readers.
"""
import json
import os
from typing import NotRequired, TypedDict

from product import channel, hotkeys, onscreen, paths

STORED = os.path.join(paths.REPORTS, 'fields.json')


class Fields(TypedDict):
    """A derivation, as `fields.json` keeps it: the build it holds for, the seven offsets the channel
    walks with, three counts from the scan and what the scan skipped, the scale, the two visibility
    offsets a state with a window to open adds, and the route to the tooltip root once it is asked
    for."""
    key: str
    parent: int
    children: int
    count: int
    position: int
    size: int
    name: int
    text: int
    objects: int
    unreadable: int
    roots: int
    scale: NotRequired[int]          # a widget's own scale, the scale from above right behind it
    flag: NotRequired[int]
    alpha: NotRequired[int]
    skipped: NotRequired[str]
    gui_global: NotRequired[int]     # from the exe base: a global holding the object with the layer roots
    root_slot: NotRequired[int]      # in that object: the root of the tree, the tooltip root right after
    picture: NotRequired[int]        # a widget's pointer to what it draws (`tools\ck3\switches.py`)
    icon_frame: NotRequired[int]     # behind that pointer: the frame of an icon
    button_frame: NotRequired[int]   # behind that pointer: the frame a button draws now
    checked: NotRequired[int]        # in a check button: 0 or 1
    shortcut: NotRequired[int]       # in a button: the name of its shortcut (`product\hotkeys.py`)


def build_key() -> str:
    """The key of this build of the exe, from its size and time: when the exe changes, a derivation lapses."""
    st = os.stat(paths.require('EXE'))
    return f'{int(st.st_size)}-{int(st.st_mtime)}'


def store(fields: Fields) -> None:
    with open(STORED, 'w') as file:
        json.dump(fields, file, indent=1)


def kept() -> Fields | None:
    """The derivation on disk, of whichever build it was made on."""
    if not os.path.exists(STORED):
        return None
    with open(STORED) as file:
        fields: Fields = json.load(file)
    return fields


def stored() -> Fields | None:
    """The derivation of this build, or None when the one on disk is of another."""
    fields = kept()
    return fields if fields and fields['key'] == build_key() else None


def publish(fields: Fields) -> None:
    """Hand `onscreen` the offsets it reads by."""
    onscreen.use_fields(fields.get('alpha'), fields.get('flag'), fields.get('scale'))
    onscreen.use_switches(fields.get('picture'), fields.get('button_frame'), fields.get('checked'))
    hotkeys.use_place(fields.get('shortcut'))


def configure_channel(fields: Fields) -> None:
    """Hands the derived offsets to the DLL, which walks nothing until then and knows nothing of CK3."""
    channel.ask(f"set {fields['parent']:x} {fields['position']:x} {fields['size']:x} {fields['name']:x} "
                f"{fields['text']:x} {fields['children']:x} {fields['count']:x}")
