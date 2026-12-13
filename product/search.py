"""Finding widgets in memory: the scan, the tree under a root, and the root of the interface."""
import collections
import itertools
from collections.abc import Iterable, Iterator

from product import channel, memory, offsets, vtablemap

# What a search in the DLL left out, per kind: kind -> (regions, bytes).
Skips = dict[str, tuple[int, int]]
SKIP_WORDS = {'own stack': "the channel's own stack", 'uncached': 'memory without a cache'}


def scan(from_address: int, to_address: int) -> tuple[dict[int, int], Skips]:
    """Address -> vtable for every widget-shaped object between two addresses, the whole memory when
    both are 0, and what the scan left out."""
    found: dict[int, int] = {}
    answer = channel.ask(f'scan {from_address:x} {to_address:x}' if to_address else 'scan', timeout=300)
    for line in answer.split('\n'):
        part = line.split('\t')
        if part[0] == 'w':
            found[int(part[1], 16)] = int(part[2], 16)
    return found, skips(answer)


def skips(answer: str) -> Skips:
    """What a scan or find left out, per kind with regions and bytes: the stacks of the DLL's own
    threads, and write-combined or uncached memory."""
    found: Skips = {}
    for line in answer.split('\n'):
        part = line.split('\t')
        if part[0] in SKIP_WORDS:
            found[part[0]] = (int(part[1]), int(part[2]))
    return found


def skipped(*searches: Skips) -> str:
    """What one or more searches left out, summed, as a clause, empty when nothing was, so that "not
    found" never reads as "not there"."""
    total: dict[str, list[int]] = {}
    for one in searches:
        for kind, (regions, size) in one.items():
            tally = total.setdefault(kind, [0, 0])
            tally[0] += regions
            tally[1] += size
    return '; '.join(f"skipped {regions} region{'' if regions == 1 else 's'} of {SKIP_WORDS[kind]}, "
                     + (f'{size >> 10} kB' if size < 2**20 else f'{size >> 20} MB')
                     for kind, (regions, size) in total.items())


def tree(root: int) -> dict[int, int]:
    """Widget -> vtable under `root`, or nothing when the walk met a widget twice and `root` was a
    loose vtable value with a stale child list.

    Such a walk on Harold reached the interface over and over, while the interface itself, 111,222
    widgets, met none twice (7 December 2026)."""
    found: dict[int, int] = {}
    for line in channel.ask(f'tree {root:x}', timeout=60).split('\n'):
        part = line.split('\t')
        if part[0] == 'w':
            found[int(part[1], 16)] = int(part[2], 16)
        elif part[0] == 'missing' and part[2].endswith('no tree'):
            return {}
    return found


def chunks_of(addresses: Iterable[int], size: int) -> tuple[dict[int, bytes], int]:
    """The first `size` bytes of each object, in the order asked, and how many could not be read."""
    wanted = list(dict.fromkeys(addresses))
    read = channel.readmany(wanted, size)
    chunks = {address: read[address] for address in wanted if address in read}
    return chunks, len(wanted) - len(chunks)


def object_size(addresses: Iterable[int]) -> tuple[int, float]:
    """The size of one object of a class, as the commonest distance between neighbours from one
    pool, and the share of neighbours that showed it.

    A fixed read is a bound a patch passes in silence: 1.21 put the text of a text box at
    +0x450, past the 0x420 every object was read to (21 November 2026)."""
    steps = collections.Counter(b - a for a, b in itertools.pairwise(sorted(addresses)))
    if not steps:
        return 0, 0.0
    size, hits = steps.most_common(1)[0]
    return size, hits / steps.total()


def to_root(address: int, f_parent: int, widget_vtables: set[int]) -> tuple[int, dict[int, int]]:
    """Up until the parent carries no widget vtable, as far as the tree is deep, and the tree from
    there; a climb that comes back on itself stops."""
    seen = {address}
    p = address
    while True:
        b = channel.read(p + f_parent, 8)
        upper = int.from_bytes(b, 'little') if b else 0
        head = channel.read(upper, 8) if upper >= 0x10000 else None
        if head is None or int.from_bytes(head, 'little') not in widget_vtables:
            return p, tree(p)
        if upper in seen:
            raise SystemExit('the parent chain comes back on itself; is the parent field still right?')
        seen.add(upper)
        p = upper


def quick_root(fields: offsets.Fields, pid: int) -> tuple[int, dict[int, int]]:
    """The root of the interface: up from seed widgets to their roots, the first tree of 1500
    widgets, else the largest of 500 or more.

    On 29 July 2026 120 seeds came out at 18 endpoints, the interface counting 98,915 widgets
    and the runner-up eleven."""
    samples: int = 40
    ample: int = 1500
    at_least: int = 500
    base = vtablemap.module_base(pid)
    widget_vtables = {base + rva for rva in memory.widget_vtables()}
    found: dict[int, dict[int, int]] = {}
    left_out: list[Skips] = []
    for group, skips_of_piece in seed_batches(pid):
        left_out.append(skips_of_piece)
        for address in group[:samples]:
            if address in found:
                continue
            root, nodes = to_root(address, fields['parent'], widget_vtables)
            found[root] = nodes
            if len(nodes) >= ample:                 # this is the interface, searching further is pointless
                return root, nodes
        if found and max(len(k) for k in found.values()) >= at_least:
            root = max(found, key=lambda w: len(found[w]))
            return root, found[root]
    raise SystemExit(f'no widget tree of {at_least} widgets or more found; is the game still running? '
                     f'The scan {skipped(*left_out) or "skipped nothing"}')


def regions(pid: int) -> list[tuple[int, int]]:
    """The committed private memory regions of the game, asked from outside, so that a scan can be
    aimed up to the first hit."""
    import ctypes
    k32 = memory.kernel32
    handle = k32.OpenProcess(0x0410, False, pid)
    if not handle:
        raise SystemExit(f'cannot open the game process: {int(pid)}')
    items: list[tuple[int, int]] = []
    address = 0x10000
    info = memory.Region()
    while address < 0x7FFFFFFF0000:
        if not k32.VirtualQueryEx(handle, ctypes.c_void_p(address), ctypes.byref(info),
                                  ctypes.sizeof(info)):
            break
        base = info.BaseAddress or address
        size = info.RegionSize
        if (info.State == 0x1000 and info.Type == 0x20000
                and info.Protect & 0x0C4 and not info.Protect & 0x100):
            items.append((base, size))
        address = base + size
    k32.CloseHandle(handle)
    return items


def seed_batches(pid: int) -> Iterator[tuple[list[int], Skips]]:
    """Per piece of memory of about 64 MB the widget addresses found and what the scan of it left
    out, until the caller has a usable one."""
    chunk: int = 0x4000000
    stack: list[tuple[int, int]] = []
    total = 0
    for base, size in regions(pid):
        stack.append((base, size))
        total += size
        if total < chunk:
            continue
        found, left_out = scan(stack[0][0], stack[-1][0] + stack[-1][1])
        yield sorted(found), left_out
        stack, total = [], 0
    if stack:
        found, left_out = scan(stack[0][0], stack[-1][0] + stack[-1][1])
        yield sorted(found), left_out
