"""The dynasty tree says who is whose child, and a member outside the frame is dragged into view.

Measured 16 December 2026 on Harold, 1.21.2: the game draws each member inside the item of their
parent and writes it nowhere, so the reader said bare names; the founder stands under a header with
the name of the dynasty, which is no name of his; and a member outside the frame has no tooltip and
takes no click until the tree is dragged, which moves as far as the drag.
"""
import pytest

from product.disk import guibuild
from product.engine import channel, geometry, onscreen, pan, recorded, widgettree
from product.reading import descent, reading, units


def _node(kind: str, *children: guibuild.Node, **attrs: str) -> guibuild.Node:
    return {'type': kind, 'attrs': list(attrs.items()), 'children': list(children)}


def _widget(address: str, parent: str, state: int = 0) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': 'Container', 'name': '', 'text': None,
            'own_rect': [0, 0, 9, 9], 'screen_rect': [0, 0, 9, 9], 'scale': [1, 1], 'alpha': 1.0, 'state': state, 'clipped': False}


def _tree(list_of: str) -> tuple[guibuild.Node, guibuild.Node]:
    """A window with an item that holds itself again in this list, and that item."""
    again = _node('item')
    item = _node('item', _node('dynamicgridbox', again, datamodel=list_of))
    again['repeats'] = item
    return _node('window', item), item


def _kin(list_of: str, *, hidden: str = '') -> dict[str, descent.Kin]:
    """Godwine with Harold and Tostig under him, and Magnus under Harold."""
    window, item = _tree(list_of)
    tree = [_widget('godwine', 'top'), _widget('harold', 'godwine'), _widget('magnus', 'harold'), _widget('tostig', 'godwine')]
    for node in tree:
        node['state'] = onscreen.HIDDEN if node['address'] == hidden else 0
    return descent.kin(window, {'tree': tree}, {node['address']: node for node in tree}, {id(node): item for node in tree})


def test_a_person_is_the_child_of_the_one_whose_item_holds_theirs() -> None:
    found = _kin('[DynastyTreeItem.GetChildren]')
    assert found['godwine'] == ('DynastyTreeItem', None, 2)
    assert found['harold'] == ('DynastyTreeItem', 'godwine', 1)
    assert found['magnus'] == ('DynastyTreeItem', 'harold', 0)


def test_hidden_children_and_another_list_count_for_nothing() -> None:
    assert _kin('[DynastyTreeItem.GetChildren]', hidden='harold').keys() == {'godwine', 'tostig'}
    assert _kin('[StruggleWindow.GetPhases]') == {}


def test_the_name_says_whose_child_and_how_many_children() -> None:
    unit: units.Unit = {'text': 'Harold', 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '', 'state': None,
                        'explain': None, 'address': 'a', 'parent': 'p', 'child_of': 'Earl Godwine', 'children': 5}
    assert reading.spoken(unit) == 'Harold, child of Earl Godwine, 5 children'
    unit['children'] = 1
    assert reading.spoken(unit) == 'Harold, child of Earl Godwine, 1 child'


def test_a_person_is_one_line_with_the_rest_folded_into_it() -> None:
    def unit(text: str, person: str, **more: object) -> units.Unit:
        found: units.Unit = {'text': text, 'model': 'trees', 'models': ('trees',), 'rows': ('row',), 'fills': None, 'name': '',
                             'state': None, 'explain': None, 'address': text, 'parent': 'p', 'person': person}
        found.update(more)      # type: ignore[typeddict-item]
        return found

    found = [unit('portrait', 'harold'), unit('Harold', 'harold', named=True, states=['dead'], children=1, portrait='opens him'),
             unit('Hide Children', 'harold'), unit('Magnus', 'magnus', named=True, states=[], child_of='Harold')]
    lines = reading.sentences(found, 'dynasty_tree_view')
    assert [line['say'] for line in lines] == ['Harold, dead, 1 child', 'Magnus, child of Harold']
    assert [line['say'] for line in lines[0]['inner']] == ['portrait', 'Hide Children']
    assert lines[0]['address'] == 'opens him'               # Enter opens the person
    assert 'inner' not in lines[1]


def test_a_picture_beside_a_person_says_a_state_and_a_button_does_not() -> None:
    dead = _widget('a', 'p')
    dead['class'], dead['name'] = 'Icon', 'is_dead'
    assert descent.state_of(dead, 'is dead', True) == 'dead'
    dead['name'] = 'relation_icon'
    assert descent.state_of(dead, 'relation icon', True) is None
    dead['class'], dead['name'] = 'PushButton', 'show_hide'
    assert descent.state_of(dead, 'show hide', True) is None
    assert descent.state_of(dead, 'You', False) == 'You'


AREA = (1920, 1200)
FRAME: pan.Box = (0, 0, 1920, 1200)


def test_a_drag_starts_beside_the_buttons_and_stays_on_the_drawing_area() -> None:
    held = pan.stroke(FRAME, [(0, 0, 1920, 700)], (1160, 600), AREA)
    assert held is not None
    start, end = held
    assert start[1] >= 700
    assert (end[0] - start[0], end[1] - start[1]) == (-200, 0)
    far = pan.stroke(FRAME, [], (9000, 600), AREA)
    assert far is not None
    assert far[1][0] == 1                                   # as far left as the drawing area goes
    assert pan.stroke(FRAME, [FRAME], (9000, 600), AREA) is None


def test_a_far_member_is_dragged_into_view_in_more_than_one_stroke(monkeypatch: pytest.MonkeyPatch) -> None:
    top, zoom, tree, member = 1, 2, 3, 4
    at = {'x': 0.0}
    asked: list[str] = []

    def nodes() -> widgettree.Nodes:
        return {top: (0, 0, 0, 1920, 1200, 0, '', ''), zoom: (0, 0, 0, 1920, 1200, top, '', ''),
                tree: (0, at['x'], 0, 5000, 400, zoom, '', ''), member: (0, 4000, 100, 100, 100, tree, '', '')}

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        word, x, _ = command.split()
        if word == 'mousedown':
            at['from'] = float(x)
        elif word == 'drag':
            at['x'] += float(x) - at['from']
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(onscreen, 'drawing_area', lambda: AREA)
    monkeypatch.setattr(onscreen, 'shown', lambda _nodes, held: dict.fromkeys(held, 0))
    monkeypatch.setattr(geometry, 'scale_anchors', dict)
    monkeypatch.setattr(widgettree, 'widgets', lambda _root: {a: n for a, n in nodes().items() if a >= zoom})
    scales = dict.fromkeys((top, zoom, tree, member), (1.0, 1.0))
    classes: dict[int, str | None] = {top: 'Window', zoom: 'ZoomArea', tree: 'Container', member: 'PushButton'}
    moved = pan.into_view(member, nodes(), scales, classes)
    assert not geometry.middle_clipped(moved, member, scales, classes)
    assert len(asked) == 6                                  # two strokes of three
    asked.clear()
    assert pan.into_view(member, moved, scales, classes) is moved
    assert asked == []
