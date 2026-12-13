"""The root outside the tree that holds the tooltip of now, reached from a global of the exe."""
from collections.abc import Iterator

from product import channel, memory, offsets, search, textfields, vtablemap

TOOLTIP_ROOT = '_tooltip_root_'     # the engine's own name for the root that holds the tooltip of now


def tooltip_root(pid: int, fields: offsets.Fields, root: int) -> int:
    """The root outside the tree that holds the tooltip being shown, two reads from a global of
    the exe whose route is derived once per build and checked at every call.

    Ten globals of 1.20.1.1 point at the object that lists the layer roots, with the root of
    the tree 0xd0 bytes in (21 October 2026)."""
    base = vtablemap.module_base(pid)
    if 'gui_global' in fields and 'root_slot' in fields:
        found = tooltip_through(base + fields['gui_global'], fields['root_slot'], root, fields['name'])
        if found is not None:
            return found
    fields['gui_global'], fields['root_slot'] = _tooltip_route(pid, root, base, fields['name'])
    offsets.store(fields)
    found = tooltip_through(base + fields['gui_global'], fields['root_slot'], root, fields['name'])
    if found is None:
        raise SystemExit('the route to the tooltip root, just derived, does not lead to it')
    return found


def _named(address: int, f_name: int) -> str | None:
    b = channel.read(address, f_name + 32)
    return None if b is None else textfields.cstring(b, f_name)


def tooltip_through(global_address: int, slot: int, root: int, f_name: int) -> int | None:
    """The tooltip root along a stored route, or None when the route no longer leads there."""
    holder = channel.read(global_address, 8)
    if holder is None:
        return None
    pair = channel.read(int.from_bytes(holder, 'little') + slot, 16)
    if pair is None or int.from_bytes(pair[:8], 'little') != root:
        return None
    candidate = int.from_bytes(pair[8:], 'little')
    return candidate if _named(candidate, f_name) == TOOLTIP_ROOT else None


def _tooltip_route(pid: int, root: int, base: int, f_name: int) -> tuple[int, int]:
    """(global from the exe base, place of the root in the object it holds), derived: the one
    pointer to the root with `_tooltip_root_` behind it, and the lowest global of the object
    most globals point at.

    On 1.20.1.1 the search took 6 to 12 seconds and the whole derivation 24."""
    pattern = root.to_bytes(8, 'little')
    zeros = next(i for i, b in enumerate(pattern) if b)        # a search may not start on a zero byte
    answer = channel.ask(f'find {pattern[zeros:].hex()}', timeout=300)
    pointers = [int(line.split('\t')[1], 16) - zeros for line in answer.split('\n') if line.startswith('t\t')]
    slots = []
    for at in pointers:
        beside = channel.read(at + 8, 8)
        if beside is not None and _named(int.from_bytes(beside, 'little'), f_name) == TOOLTIP_ROOT:
            slots.append(at)
    if len(slots) != 1:
        raise SystemExit(f'{len(slots)} places hold the root of the tree beside a tooltip root, among '
                         f'{len(pointers)} pointers to it; the search {search.skipped(search.skips(answer)) or "skipped nothing"}')
    holders: dict[int, list[int]] = {}
    for start, data in _image_writable(pid, base):
        for at in range(0, len(data) - 7, 8):
            value = int.from_bytes(data[at:at + 8], 'little')
            if slots[0] - 0x1000 <= value <= slots[0]:
                holders.setdefault(value, []).append(start + at)
    if not holders:
        raise SystemExit('no global in the exe points at the object that lists the layer roots, or at '
                         'most 4 kB before the place of the root in it, which is as far as was looked')
    holder = max(holders, key=lambda value: (len(holders[value]), value))
    return min(holders[holder]) - base, slots[0] - holder


def _image_writable(pid: int, base: int) -> Iterator[tuple[int, bytes]]:
    """The writable pages of the exe as the running game holds them: where its globals live."""
    import ctypes
    k32 = memory.kernel32
    handle = k32.OpenProcess(0x0410, False, pid)
    if not handle:
        raise SystemExit(f'cannot open the game process: {int(pid)}')
    info = memory.Region()
    address = base
    try:
        while k32.VirtualQueryEx(handle, ctypes.c_void_p(address), ctypes.byref(info), ctypes.sizeof(info)):
            start = info.BaseAddress or address
            if info.AllocationBase != base:
                return
            if info.State == 0x1000 and info.Protect & 0x0C:        # committed, read-write or write-copy
                buffer = ctypes.create_string_buffer(info.RegionSize)
                got = ctypes.c_size_t()
                if not k32.ReadProcessMemory(handle, ctypes.c_void_p(start), buffer, info.RegionSize,
                                             ctypes.byref(got)):
                    raise SystemExit(f'cannot read the writable page of the exe at {start:x}')
                yield start, buffer.raw[:got.value]
            address = start + info.RegionSize
    finally:
        k32.CloseHandle(handle)
