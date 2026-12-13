"""Deriving the window flag and alpha by opening and closing a window, and which classes are
windows.
"""
import struct
import time

from product import (
    channel,
    memory,
    offsets,
    onscreen,
    search,
    speech,
    vtablemap,
    widgettree,
    wording,
)


def window_classes_of(pid: int) -> set[int]:
    """Where the vtables of every class with Window in its name are loaded in this run."""
    module = vtablemap.module_base(pid)
    return {module + v for v in memory.vtables_by_name('Window')}


# The key that opens the subject (F1), the window it opens, and one that stays shut meanwhile.
KEY, SUBJECT, CONTROL = 112, 'character_window', 'council_window'


def _window_objects(pid: int, root: int) -> tuple[dict[str, int], int]:
    """Name -> the first window object of that name in the tree, and the size of a window object."""
    window_classes = window_classes_of(pid)
    named: dict[str, int] = {}
    every: list[int] = []
    for a, k in widgettree.widgets(root).items():
        if k[0] in window_classes:
            every.append(a)
            if k[6]:
                named.setdefault(k[6], a)
    return named, search.object_size(every)[0]


def visibility_fields(fields: offsets.Fields, named: dict[str, int], player: bool, size: int) -> offsets.Fields:
    """The window flag and alpha in the `size` bytes of a window object, derived by opening
    and closing a window with F1, pressed by the player when asked aloud with `player`,
    and taking what moves on it and not on a window that stays shut.

    On 24 August 2026 F1 moved six words of `character_window`, and only the flag at
    +0x0D0 and alpha at +0x108 went to 0x00 and 1.0 and back."""
    subject, control = SUBJECT, CONTROL
    waits = 120 if player else 20           # half seconds: a minute for a person, ten for a post

    def snapshot() -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for name in (subject, control):
            chunk = channel.read(named[name], size)
            if chunk is None:
                raise SystemExit(f'deriving visibility failed: the {name} object can no longer be read')
            out[name] = chunk
        return out

    def toggle(before: dict[str, bytes], what: str, asked: str) -> dict[str, bytes]:
        if player:
            speech.output(wording.say(asked))
        else:
            channel.ask(f'sendkey {KEY}')
        for _ in range(waits):
            time.sleep(0.5)
            after = snapshot()
            if any(after[subject][o] != before[subject][o] and after[control][o] == before[control][o]
                   for o in range(size)):
                return after
        raise SystemExit(f'deriving visibility failed: nothing moved on {subject} in {waits // 2} seconds '
                         f'after F1, the key taken for {what} it')

    start = snapshot()
    opened = toggle(start, 'opening', 'press_f1_open')
    closed = toggle(opened, 'closing', 'press_f1_close')

    def moved(a: bytes, b: bytes, offset: int, size: int) -> bool:
        return a[offset:offset + size] != b[offset:offset + size]

    def alone_in_its_word(before: bytes, after: bytes, offset: int) -> bool:
        """A flag is a byte-sized field, so its word moves in that one byte alone.

        Without this four bytes inside the parked positions at +0x118 and +0x120 passed as
        flags (24 August 2026)."""
        word = offset & ~3
        changed = [o for o in range(word, word + 4) if before[o] != after[o]]
        return changed == [offset]

    flag = [o for o in range(size)
            if start[subject][o] == closed[subject][o] != opened[subject][o] == 0
            and alone_in_its_word(start[subject], opened[subject], o)
            and not moved(start[control], opened[control], o, 1)]
    alpha = [o for o in range(0, size - 4, 4)
             if struct.unpack_from('<f', opened[subject], o)[0] == 1.0
             and struct.unpack_from('<f', start[subject], o)[0] == 0.0
             and start[subject][o:o + 4] == closed[subject][o:o + 4]
             and not moved(start[control], opened[control], o, 4)]
    if len(flag) != 1 or len(alpha) != 1:
        raise SystemExit(f"deriving visibility failed: {len(flag)} candidates for the flag {[f'0x{o:03X}' for o in flag[:6]]} and {len(alpha)} for "
                         f"alpha {[f'0x{o:03X}' for o in alpha[:6]]}; expected exactly one of each")
    if not start[subject][flag[0]] & onscreen.HIDDEN:
        raise SystemExit(f'deriving visibility failed: {subject}, shut, carries 0x{start[subject][flag[0]]:02X} '
                         f'at +0x{flag[0]:03X}, without the 0x{onscreen.HIDDEN:02X} that hides a widget: the bits '
                         'of the state byte changed meaning')
    print(f'flag: +0x{flag[0]:03X}, alpha: +0x{alpha[0]:03X} ({subject} toggled, {control} did not move)')
    out = fields.copy()
    out['flag'], out['alpha'] = flag[0], alpha[0]
    return out


def with_visibility(pid: int, fields: offsets.Fields, root: int, player: bool) -> tuple[offsets.Fields, str]:
    """Adds the two visibility offsets where this game state has the windows to derive them
    with, and says so where it has none, as on the main menu."""
    named, size = _window_objects(pid, root)
    if SUBJECT not in named or CONTROL not in named:
        return fields, f'; visibility not derived: no {SUBJECT} in this tree, as on the main menu'
    return visibility_fields(fields, named, player, size), ''
