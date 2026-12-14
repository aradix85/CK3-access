"""Where a right click on a line goes."""

from product.disk import datatypes, guibuild
from product.engine import recorded
from product.reading import labels, widgets


def right_targets(record: recorded.Record, by_address: dict[str, recorded.Harvested],
                  source_of: dict[int, guibuild.Node | None], area: tuple[int, int],
                  addresses: list[str], words: dict[str, str]) -> dict[str, str]:
    """Widget -> the widget a right click on it goes to: up from it, the first holder with a
    drawn widget whose `onrightclick` is handed an object the line shows, else the only such
    widget in the smallest holder around it.

    Over the 271 harvested windows the handed object changed 75 lines in 6 windows, 63 to
    the portrait of the character they name, and none lost its target (13 December 2026)."""
    under: dict[str, list[str]] = {}
    acts: dict[str, set[str]] = {}
    for node in record['tree']:
        source = source_of.get(id(node))
        calls = [str(value) for key, value in source['attrs'] if key == 'onrightclick' and value] if source else []
        if not calls or not widgets.on_screen(node, by_address, area):
            continue
        acts[node['address']] = {chain.rpartition('.')[0] for call in calls
                                 for chain in labels.CHAIN.findall(call.partition('(')[2]) if '.' in chain}
        walk = node['address']
        while walk in by_address:
            under.setdefault(walk, []).append(node['address'])
            walk = by_address[walk]['parent']
    out: dict[str, str] = {}
    for address in addresses:
        source = source_of.get(id(by_address[address]))
        shown = {chain.rpartition('.')[0] for chain in datatypes.chains(guibuild.written(source) if source else None, words)
                 if '.' in chain}
        nearest: str | None = None
        walk = address
        while walk in by_address:
            if walk in under:
                nearest = nearest or walk
                acting = [one for one in under[walk] if acts[one] & shown]
                if len(acting) == 1:
                    out[address] = acting[0]
                if acting:
                    break
            walk = by_address[walk]['parent']
        if address not in out and nearest is not None and len(under[nearest]) == 1:
            out[address] = under[nearest][0]
    return out
