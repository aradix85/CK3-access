"""How `guimap` expands a window, on gui text written for the test, without the game.

Measured 21 October 2026 on 1.20.1.2, all silent until then: a `local_template` of cooltip.gui that
three windows in other files pull in, the windows declared as a type built twice over, and two
windows whose expansion repeats itself without end.
"""
import pathlib

import pytest

from tools.ck3 import guimap, pairing


def window(tmp_path: pathlib.Path, name: str, files: dict[str, str]) -> guimap.Node:
    rows: list[guimap.Row] = []
    for virtual, text in files.items():
        full = tmp_path / virtual.replace('/', '_')
        full.write_text(text, encoding='utf-8')
        rows.append(('game', virtual, str(full)))
    table, local = guimap.type_table(rows)
    return guimap.window(name, table, local, guimap.windows(rows, table))


def names(node: guimap.Node) -> list[str]:
    own = guimap.attribute(node, 'name')
    return ([own] if own else []) + [name for child in node['children'] for name in names(child)]


def test_type_with_an_equals_sign_is_an_attribute_and_no_template() -> None:
    """The landed titles of 1.21 say `type = title_type_holy_order`, and the map data is read with
    this grammar: until 21 November 2026 it took `=` for the template's name and stopped there."""
    title, template = guimap.parse('d_knights_templar = { type = title_type_holy_order capital = c_jerusalem }\n'
                                   'type row = hbox { name = "r" }')
    assert [(e['key'], e['arg'], e['value']) for e in title['body'] or []] == [
        ('type', None, 'title_type_holy_order'), ('capital', None, 'c_jerusalem')]
    assert (template['key'], template['arg'], template['value']) == ('type', 'row', 'hbox')


def test_a_local_template_is_looked_up_where_it_is_used(tmp_path: pathlib.Path) -> None:
    tree = window(tmp_path, 'w', {
        'gui/shared.gui': 'local_template part { textbox = { name = "from_part" } }\n'
                          'types Shared { type shared_box = container { using = part } }',
        'gui/window.gui': 'window = { name = "w" shared_box = {} }'})
    assert names(tree) == ['w', 'from_part']


def test_a_using_no_table_knows_stops(tmp_path: pathlib.Path) -> None:
    with pytest.raises(guimap.GuiError, match='using = nowhere'):
        window(tmp_path, 'w', {'gui/window.gui': 'window = { name = "w" using = nowhere }'})


def test_a_window_declared_as_a_type_is_built_once(tmp_path: pathlib.Path) -> None:
    tree = window(tmp_path, 'typed', {
        'gui/window.gui': 'types W { type my_window = window { name = "typed" '
                          'textbox = { name = "once" } } }'})
    assert names(tree) == ['typed', 'once']


def test_a_repeat_with_the_same_slots_ends_and_a_nesting_with_its_own_does_not(
        tmp_path: pathlib.Path) -> None:
    types = ('types T { type panel = container { block "content" {} } '
             'type loop = container { name = "loop" block "more" {} } }')
    nested = window(tmp_path, 'nested', {'gui/window.gui': types + (
        ' window = { name = "nested" panel = { name = "outer" blockoverride "content" {'
        ' panel = { name = "inner" blockoverride "content" { textbox = { name = "leaf" } } } } } }')})
    assert names(nested) == ['nested', 'outer', 'inner', 'leaf']
    endless = window(tmp_path, 'endless', {'gui/window.gui': types + (
        ' window = { name = "endless" loop = { blockoverride "more" { loop = {} } } }')})
    assert names(endless) == ['endless', 'loop', 'loop']


def test_a_widget_met_again_inside_itself_is_followed_as_deep_as_the_game_built_it(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The family tree of the dynasty: on disk the item ends at an empty node, in the game it goes
    as many generations down as the dynasty has, and each of them has to find its source. Until
    10 December 2026 the alignment stopped at the empty node: 121 of the 574 named widgets of the
    harvested tree landed on their own name."""
    tree = window(tmp_path, 'w', {'gui/window.gui': (
        'types T { type tree_item = container { name = "item" textbox = { name = "who" } '
        'container = { name = "kids" tree_item = {} } } } window = { name = "w" tree_item = {} }')})
    kids = tree['children'][0]['children'][1]
    again = kids['children'][0]['children'][1]
    assert names(tree) == ['w', 'item', 'who', 'kids', 'item', 'who']
    assert again['children'] == [] and again['repeats'] is kids

    live: list[pairing.Harvested] = []

    def built(kind: str, name: str, parent: str, depth: int, index: int = 0) -> str:
        address = str(len(live) + 1)
        live.append({'address': address, 'parent': parent, 'depth': depth, 'index': index,
                     'class': kind, 'name': name, 'text': None, 'own_rect': [], 'screen_rect': [],
                     'scale': [], 'alpha': 1.0, 'state': 0, 'clipped': False})
        return address

    above = built('Window', 'w', '0', 0)
    for generation in range(4):
        item = built('Container', 'item', above, 2 * generation + 1)
        built('Textbox', 'who', item, 2 * generation + 2)
        above = built('Container', 'kids', item, 2 * generation + 2, 1)
    monkeypatch.setattr(pairing, 'insertion_folders', dict)
    paired = pairing.pairs('w', {}, {}, {}, lambda kind: 'container' if kind == 'tree_item' else kind,
                           {'tree': live}, tree)
    assert len(paired) == len(live) == 13
    assert all(source is not None and guimap.attribute(source, 'name') == widget['name']
               for source, widget, _ in paired)
