"""Where a widget keeps its name and a text box its text, and how a string of the game is read."""
import pathlib

from product import channel, guimap, layout, search, widgettree

GUI_NAMES = 0.6     # of at least twenty names, this share stands literally in the gui files


def gui_names(names: set[str], gui: str) -> int:
    """How many of these names stand in the gui files, or 0 when that is not most of at least
    twenty."""
    hit = sum(1 for n in names if n in gui)
    return hit if len(names) >= 20 and hit >= GUI_NAMES * len(names) else 0


def cstring(chunk: bytes, offset: int) -> str | None:
    """A string in the 32-byte layout of MSVC, in the object itself at a capacity of 15 and behind
    its pointer otherwise, or None for what is no string of the game's."""
    block = chunk[offset:offset + 32]
    length = int.from_bytes(block[16:24], 'little')
    capacity = int.from_bytes(block[24:32], 'little')
    if capacity < 15 or capacity > 0x100000 or length > capacity or length == 0 or length > 65536:
        return None
    if capacity == 15:
        if block[length] != 0 or any(c < 32 or c > 126 for c in block[:length]):
            return None
        return block[:length].decode('utf-8', 'replace')
    pointer = int.from_bytes(block[0:8], 'little')
    if pointer < 0x10000:
        return None
    b = channel.read(pointer, length)
    return None if b is None else b.decode('utf-8', 'replace')


def gui_text() -> str:
    """Every gui file the engine loads, as one text: what the name prediction looks names up in."""
    return ''.join(pathlib.Path(full).read_text(encoding='utf-8-sig', errors='replace')
                   for _, _, full in guimap.files())


def localization_text() -> str:
    """Every sentence the localization gives, as one text: what the text prediction looks in."""
    return '\n'.join(guimap.localization().values())


def name_field(chunks: dict[int, bytes], gui: str) -> int:
    """The name field: where most names stand literally in the gui files of the game."""
    best: tuple[int | None, int] = (None, 0)
    for offset in range(0, layout.reach(chunks) - 32, 8):
        hit = gui_names({t for t in (cstring(b, offset) for b in chunks.values()) if t}, gui)
        if hit > best[1]:
            best = (offset, hit)
    if best[0] is None:
        raise SystemExit('deriving failed on field: name')
    return best[0]


def text_field(text_boxes: list[int], translation: str, f_name: int) -> int:
    """The text field: where most texts of the text boxes, read to the measured size of a text
    box, stand in the localization.

    On 1.21.0.3 a text box is 0x4D0 bytes with its text at +0x450 (21 November 2026)."""
    size, _ = search.object_size(text_boxes)
    if not size:
        raise SystemExit('deriving failed on field: text (fewer than two text boxes to measure the size of one)')
    blocks = channel.readmany(text_boxes, size)
    best: tuple[int | None, int] = (None, 0)
    for offset in range(0, size - 32, 8):
        if offset == f_name:
            continue
        texts = {widgettree.strip_markup(t) for t in (cstring(b, offset) for b in blocks.values()) if t}
        texts = {t for t in texts if t}
        if len(texts) < 5:
            continue
        hit = sum(1 for t in texts if t in translation)
        if hit > best[1] and hit >= 0.5 * len(texts):
            best = (offset, hit)
    if best[0] is None:
        raise SystemExit(f'deriving failed on field: text (no candidate in the 0x{size:X} bytes of a text box)')
    return best[0]


def text_boxes_of(nodes: dict[int, int], pid: int) -> list[int]:
    return [a for a, k in widgettree.class_map(pid, nodes).items() if k == 'Textbox']
