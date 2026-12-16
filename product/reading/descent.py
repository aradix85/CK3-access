"""Who descends from whom: the dynasty tree, a list of children whose items hold that list again,
where the game draws each person under their parent and no text says so.
"""
from collections.abc import Container
from typing import NamedTuple

from product.disk import guibuild
from product.engine import onscreen, recorded

CHILDREN = '.GetChildren]'      # the data function of such a list ends so


class Kin(NamedTuple):
    item: str               # the game's name for an item, `DynastyTreeItem`, which its name is asked of
    parent: str | None      # the item this person's item stands in, or None at the top of the tree
    children: int           # how many children the window shows under them


def _people(node: guibuild.Node, found: dict[int, str], item: str | None = None) -> dict[int, str]:
    """The widgets on disk that hold themselves again in a list of children, by identity, each with
    the game's name for the item that has the children."""
    model = guibuild.attribute(node, 'datamodel')
    if model:
        item = model.strip('[ ').split('.')[0] if model.endswith(CHILDREN) else None
    if item and 'repeats' in node:
        found[id(node['repeats'])] = item
    for child in node['children']:
        _people(child, found, item)
    return found


def kin(tree: guibuild.Node, record: recorded.Record, by_address: dict[str, recorded.Harvested],
        source_of: dict[int, guibuild.Node | None]) -> dict[str, Kin]:
    """Per person drawn in such a tree, by the address of their item, whose child they are and how
    many children are drawn under them."""
    people = _people(tree, {})
    if not people:
        return {}
    drawn = {node['address']: people[id(source_of.get(id(node)))] for node in record['tree']
             if id(source_of.get(id(node))) in people and onscreen.shown_in_record(node, by_address)}
    above = {address: person_of(by_address[address]['parent'], drawn, by_address) for address in drawn}
    return {address: Kin(drawn[address], parent, sum(1 for one in above.values() if one == address)) for address, parent in above.items()}


def person_of(address: str, people: Container[str], by_address: dict[str, recorded.Harvested]) -> str | None:
    """The item of the person this widget belongs to, the nearest at or above it, or None."""
    while address in by_address:
        if address in people:
            return address
        address = by_address[address]['parent']
    return None
