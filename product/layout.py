"""Deriving the fields of the tree from the scan, parent, children, count, size, position and
scale, each by a prediction only the right field meets.
"""
import math
import struct

from product import channel, offsets, search, widgettree


def base_size(pid: int, objects: dict[int, int]) -> int:
    """How far a field every widget carries can lie: the size of the smallest widget class with a
    hundred objects lying side by side."""
    per_class: dict[str | None, list[int]] = {}
    for address, name in widgettree.class_map(pid, objects).items():
        per_class.setdefault(name, []).append(address)
    sizes = [size for size, share in (search.object_size(members) for members in per_class.values()
                                      if len(members) >= 100) if share > 0.5]
    if not sizes:
        raise SystemExit('deriving failed: no widget class has a hundred objects lying side by side, '
                         'so the size of a widget object cannot be measured')
    return min(sizes)


def reach(chunks: dict[int, bytes]) -> int:
    """How many bytes of each object were read, which is how far a field is looked for."""
    return len(next(iter(chunks.values())))


def pair(chunk: bytes, offset: int) -> tuple[float, float]:
    first, second = struct.unpack_from('<ff', chunk, offset)
    return first, second


def ending_at_a_root(parent: dict[int, int]) -> int:
    """How many objects have a chain of parents that ends, each looked at once, however deep
    the tree goes; a chain that comes back on itself, or runs into one, ends nowhere."""
    ends: dict[int, bool] = {0: True}
    for address in parent:
        path: list[int] = []
        p = address
        while p not in ends:
            ends[p] = False             # on the way: met again, it is a circle
            path.append(p)
            p = parent.get(p, 0)
        if ends[p]:
            ends.update(dict.fromkeys(path, True))
    return sum(1 for address in parent if ends[address])


def parent_field(chunks: dict[int, bytes], addresses: set[int]) -> int:
    """The parent field: where nearly every chain of parents ends at a root without a cycle,
    which a sibling or neighbour pointer fails."""
    best: tuple[int, int] | None = None
    for offset in range(0, reach(chunks) - 8, 8):
        parent: dict[int, int] = {}
        for address, b in chunks.items():
            value = int.from_bytes(b[offset:offset + 8], 'little')
            parent[address] = value if value in addresses else 0
        if len(set(parent.values()) - {0}) < 2:
            continue
        ends = ending_at_a_root(parent)
        if ends < 0.99 * len(parent):
            continue
        if best is None or ends > best[1]:
            best = (offset, ends)
    if best is None:
        raise SystemExit('deriving failed on field: parent (no field where nearly every '
                         'chain ends at a root)')
    return best[0]


def children_from_parents(chunks: dict[int, bytes], f_parent: int,
                          addresses: set[int]) -> dict[int, set[int]]:
    from_address: dict[int, set[int]] = {}
    for address, b in chunks.items():
        value = int.from_bytes(b[f_parent:f_parent + 8], 'little')
        if value in addresses:
            from_address.setdefault(value, set()).add(address)
    return from_address


def count_field(chunks: dict[int, bytes], children_of: dict[int, set[int]]) -> int:
    """The child count: a 32-bit number equal to the number of children for an overwhelming
    majority of parents, since the interface moves while it is read.

    On 27 July 2026 +0x0FC explained 942 of 943 parents, the runner-up 861."""
    tally: dict[int, int] = {}
    for offset in range(0, reach(chunks) - 4, 4):
        hit = sum(1 for parent, children in children_of.items()
                   if parent in chunks
                   and int.from_bytes(chunks[parent][offset:offset + 4], 'little') == len(children))
        if hit:
            tally[offset] = hit
    best = sorted(tally.items(), key=lambda p: -p[1])
    if not best:
        raise SystemExit('deriving failed on field: child count (not a single candidate)')
    offset, hit = best[0]
    runner_up = best[1][1] if len(best) > 1 else 0
    if hit < 0.95 * len(children_of):
        raise SystemExit(
            f'deriving failed on field: child count (best +0x{offset:03X} explains {int(hit)} of {len(children_of)}, '
            f'runner-up {int(runner_up)})')
    print(f'count: +0x{offset:03X} explains {int(hit)} of {len(children_of)} parents, runner-up {int(runner_up)}')
    return offset


def child_field(chunks: dict[int, bytes], children_of: dict[int, set[int]]) -> int:
    """The child list: a pointer to a block that holds exactly the children naming this object as
    their parent, tried on the twenty largest families that fit one read."""
    samples: int = 20
    probe = [o for o in sorted(children_of, key=lambda k: -len(children_of[k]))
             if o in chunks and len(children_of[o]) * 8 <= channel.READ_MOST][:samples]
    best: tuple[int | None, int] = (None, 0)
    for offset in range(0, reach(chunks) - 8, 8):
        ok = 0
        for parent in probe:
            children = children_of[parent]
            pointer = int.from_bytes(chunks[parent][offset:offset + 8], 'little')
            if pointer < 0x10000:
                continue
            b = channel.read(pointer, len(children) * 8)
            if b is None:
                continue
            block = {int.from_bytes(b[i:i + 8], 'little') for i in range(0, len(b), 8)}
            if block == children:
                ok += 1
        if ok == len(probe):
            return offset
        if ok > best[1]:
            best = (offset, ok)
    if best[0] is not None and best[1] >= max(3, 0.8 * len(probe)):
        return best[0]
    raise SystemExit(f'deriving failed on field: child list (best explained {int(best[1])} of {len(probe)} parents)')


# The predictions a field is found by, and a stored derivation is checked against at every start,
# with one threshold each, so that deriving and rechecking cannot drift apart.
SPREAD = 100        # a position field holds at least this many places across the sample
FAMILIES = 0.9      # and spreads the children of at least this share of the families


def in_proportion(width: float, height: float, window_width: int, window_height: int) -> bool:
    """Does a root of this size span the whole gui space: the same scale on both axes against the
    drawing area, and a scale a game could be set to?"""
    if not (width >= 100.0 and height >= 100.0):
        return False
    scale_x, scale_y = window_width / width, window_height / height
    return abs(scale_x - scale_y) < 0.005 and 0.4 <= scale_x <= 2.5


def position_like(chunks: dict[int, bytes], f_parent: int, offset: int) -> tuple[bool, int, float | None]:
    """(does it hold, distinct places, share of families spread) for a candidate position field."""
    distinct = _spread(chunks, offset)
    families = _siblings_spread(chunks, f_parent, offset) if distinct >= SPREAD else None
    return families is not None and families >= FAMILIES, distinct, families


def size_field(chunks: dict[int, bytes], roots: list[int], window_width: int,
                window_height: int) -> int:
    """The size field: the pair of floats on a root that gives the same scale on both axes against
    the drawing area, since the gui scale between them is not reliably on disk."""
    for offset in range(0, reach(chunks) - 8, 4):
        for root in roots:
            if root not in chunks:
                continue
            if in_proportion(*pair(chunks[root], offset), window_width, window_height):
                return offset
    raise SystemExit('deriving failed on field: size (no root in proportion with the '
                     f'drawing area of {int(window_width)}x{int(window_height)})')


def _spread(chunks: dict[int, bytes], offset: int) -> int:
    values: set[tuple[float, float]] = set()
    for b in chunks.values():
        x, y = pair(b, offset)
        if not math.isnan(x) and not math.isnan(y) and abs(x) < 1e6 and abs(y) < 1e6:
            values.add((round(x, 1), round(y, 1)))
    return len(values)


def _siblings_spread(chunks: dict[int, bytes], f_parent: int, offset: int) -> float | None:
    """The share of families of four or more whose children sit in different places, which a
    field that is almost always (0,0) fails.

    On 24 August 2026 +0x118 spread nearly every family, and +0x32C, chosen before this,
    none."""
    families: int = 40
    children_of: dict[int, list[int]] = {}
    for address, b in chunks.items():
        parent = int.from_bytes(b[f_parent:f_parent + 8], 'little')
        if parent in chunks:
            children_of.setdefault(parent, []).append(address)
    big = [c for c in children_of.values() if len(c) >= 4][:families]
    if not big:
        return None
    spread = 0
    for family in big:
        places = {pair(chunks[a], offset) for a in family}
        if len(places) > 1:
            spread += 1
    return spread / float(len(big))


def pos_field(chunks: dict[int, bytes], f_parent: int, f_size: int) -> int:
    """The position field: of the offsets that fit their parents and spread their siblings, the one
    with the most different values.

    Fitting alone decides on noise: +0x118, +0x120 and +0x414 fit 2352, 2353 and 2350 of 2999
    parent boxes, while +0x414 holds 157 values against 886 (24 August 2026)."""
    rows: list[tuple[int, int, int, int]] = []
    for offset in range(0, reach(chunks) - 8, 4):
        holds, distinct, _ = position_like(chunks, f_parent, offset)
        if not holds:
            continue
        ok = pairs = 0
        for b in chunks.values():
            parent = int.from_bytes(b[f_parent:f_parent + 8], 'little')
            if parent not in chunks:
                continue
            kx, ky = pair(b, offset)
            kb, kh = pair(b, f_size)
            ob, oh = pair(chunks[parent], f_size)
            if any(math.isnan(v) for v in (kx, ky, kb, kh, ob, oh)):
                continue
            pairs += 1
            if -2.0 <= kx and -2.0 <= ky and kx + kb <= ob + 2.0 and ky + kh <= oh + 2.0:
                ok += 1
        if pairs >= 20 and ok >= 0.7 * pairs:
            rows.append((distinct, offset, ok, pairs))
    if not rows:
        raise SystemExit('deriving failed on field: position (nothing both fits its parents and '
                         'spreads its siblings)')
    rows.sort(reverse=True)
    for distinct, offset, ok, pairs in rows[:3]:
        print(f'position candidate +0x{offset:03X}: {int(distinct)} distinct values, fits {int(ok)} of {int(pairs)} parent boxes')
    return rows[0][1]


def _scale_like(pairs: list[tuple[bytes, bytes]], offset: int) -> tuple[int, int]:
    """(pairs where the child's scale from above is its parent's two multiplied, how many of those
    under a parent with a scale of its own) for a candidate offset. A scale is a number a widget
    could be drawn at: a field of zeros or of whole numbers read as floats fails that."""
    held = scaled = 0
    for child, parent in pairs:
        own, above = pair(parent, offset)
        below = pair(child, offset)[1]
        if all(0.01 < value < 100.0 for value in (own, above, below)) and abs(below - own * above) < 1e-4:
            held += 1
            scaled += abs(own - 1.0) > 1e-4
    return held, scaled


def scale_field(chunks: dict[int, bytes], f_parent: int) -> int:
    """The scale field: a widget's own scale and the scale from above side by side, the second
    the product of its parent's two on nearly every widget and on one under a scaled parent.

    On Ghur played, 1.21.0.3, only +0x110 passed over all 87,467 pairs of the tree
    (23 November 2026)."""
    pairs = [(b, chunks[parent]) for b in chunks.values()
             if (parent := int.from_bytes(b[f_parent:f_parent + 8], 'little')) in chunks]
    some = pairs[::max(1, len(pairs) // 2000)]
    found = [offset for offset in range(0, reach(chunks) - 8, 4)
             if _scale_like(some, offset)[0] >= 0.99 * len(some)]
    found = [offset for offset in found
             if (seen := _scale_like(pairs, offset))[0] >= 0.99 * len(pairs) and seen[1]]
    if len(found) != 1:
        raise SystemExit(f'deriving failed on field: scale ({len(found)} places hold a scale from above that is '
                         f"the product of the parent's, among {len(pairs)} widgets and their parents; "
                         'expected exactly one, and a screen on which nothing is scaled shows none)')
    return found[0]


def scale_from_tree(fields: offsets.Fields, nodes: dict[int, int], pid: int) -> int:
    """The scale offset, from every widget of the tree read as far as the smallest one goes: five
    seconds on Ghur played (23 November 2026)."""
    chunks, _ = search.chunks_of(nodes, base_size(pid, nodes))
    return scale_field(chunks, fields['parent'])
