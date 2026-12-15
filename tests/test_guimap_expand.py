"""How `guimap` expands a window, on gui text written for the test, without the game.

Measured 21 October 2026 on 1.20.1.2, all silent until then: a `local_template` of cooltip.gui that
three windows in other files pull in, the windows declared as a type built twice over, and two
windows whose expansion repeats itself without end.
"""
import pathlib

import pytest

from product.disk import guibuild, guifiles, guimap, guiparse
from product.engine import recorded
from product.reading import pairing


def window(tmp_path: pathlib.Path, name: str, files: dict[str, str]) -> guibuild.Node:
    rows: list[guifiles.Row] = []
    for virtual, text in files.items():
        full = tmp_path / virtual.replace('/', '_')
        full.write_text(text, encoding='utf-8')
        rows.append(('game', virtual, str(full)))
    table, local = guifiles.type_table(rows)
    return guimap.window(name, table, local, guimap.windows(rows, table))


def names(node: guibuild.Node) -> list[str]:
    own = guibuild.attribute(node, 'name')
    return ([own] if own else []) + [name for child in node['children'] for name in names(child)]


def test_type_with_an_equals_sign_is_an_attribute_and_no_template() -> None:
    """The landed titles of 1.21 say `type = title_type_holy_order`, and the map data is read with
    this grammar: until 21 November 2026 it took `=` for the template's name and stopped there."""
    title, template = guiparse.parse('d_knights_templar = { type = title_type_holy_order capital = c_jerusalem }\n'
                                   'type row = hbox { name = "r" }')
    assert [(e['key'], e['arg'], e['value']) for e in title['body'] or []] == [
        ('type', None, 'title_type_holy_order'), ('capital', None, 'c_jerusalem')]
    assert (template['key'], template['arg'], template['value']) == ('type', 'row', 'hbox')


def test_template_without_a_body_is_an_attribute() -> None:
    """A script names the template a character is made from: `template = x`, with no body."""
    made, template = guiparse.parse('create_character = { template = peasant_template faith = scope:faith }\n'
                                  'template = row { name = "r" }')
    assert [(e['key'], e['arg'], e['value']) for e in made['body'] or []] == [
        ('template', None, 'peasant_template'), ('faith', None, 'scope:faith')]
    assert (template['key'], template['arg']) == ('template', 'row')


def test_a_local_template_is_looked_up_where_it_is_used(tmp_path: pathlib.Path) -> None:
    tree = window(tmp_path, 'w', {
        'gui/shared.gui': 'local_template part { textbox = { name = "from_part" } }\n'
                          'types Shared { type shared_box = container { using = part } }',
        'gui/window.gui': 'window = { name = "w" shared_box = {} }'})
    assert names(tree) == ['w', 'from_part']


def test_a_button_shows_its_own_text_in_the_widget_of_its_button_text(tmp_path: pathlib.Path) -> None:
    """Over the harvest, with the text there, 1190 of 1190 plain keys matched the screen and the
    drawn texts no file explains in player windows went from 420 to 66 (15 December 2026)."""
    tree = window(tmp_path, 'w', {
        'gui/shared.gui': 'types Shared { type tab = button { buttonText = { textbox = { name = "caption" } } } }',
        'gui/window.gui': 'window = { name = "w" tab = { text = "TAB_KEY" } }'})
    caption = tree['children'][0]['children'][0]['children'][0]
    assert (guibuild.attribute(caption, 'name'), guibuild.written(caption)) == ('caption', 'TAB_KEY')


def test_what_a_template_brings_stands_before_what_the_body_writes(tmp_path: pathlib.Path) -> None:
    """Per body a type's template stands before the type's own children, and those before the
    instance's.

    The herd leaderboard built the template's icon and number before its own label in all eight
    rows (11 December 2026)."""
    tree = window(tmp_path, 'w', {'gui/window.gui': (
        'template army { icon = { name = "soldier" } textbox = { name = "count" } } '
        'types T { type row = hbox { textbox = { name = "typed" } using = army } } '
        'window = { name = "w" hbox = { name = "box" textbox = { name = "label" } using = army } '
        'row = { textbox = { name = "own" } } }')})
    assert names(tree) == ['w', 'box', 'soldier', 'count', 'label', 'soldier', 'count', 'typed', 'own']


def test_a_using_no_table_knows_stops(tmp_path: pathlib.Path) -> None:
    with pytest.raises(guiparse.GuiError, match='using = nowhere'):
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


def test_an_override_inside_the_content_of_a_slot_holds_for_that_content_only(
        tmp_path: pathlib.Path) -> None:
    """An override written beside the grid that fills a slot, as in the marriage window, holds for
    the rows of that grid and stops at the content it is written in, as the event window shows."""
    types = ('types T { type row = container { name = "row" block "box" { textbox = { name = "default_box" } } } '
             'type list = container { block "items" {} row = { name = "own_row" } } }')
    tree = window(tmp_path, 'w', {'gui/window.gui': types + (
        ' window = { name = "w" list = { blockoverride "items" { row = {} '
        'blockoverride "box" { textbox = { name = "filled_box" } } } } }')})
    assert names(tree) == ['w', 'row', 'filled_box', 'own_row', 'default_box']


def test_of_text_and_raw_text_the_last_written_counts(tmp_path: pathlib.Path) -> None:
    tree = window(tmp_path, 'w', {'gui/window.gui': (
        'types T { type label = textbox { text = "DEFAULT_TEXT" } } '
        'window = { name = "w" label = { raw_text = "[View.GetSlots]" } label = {} }')})
    assert [guibuild.written(child) for child in tree['children']] == ['[View.GetSlots]', 'DEFAULT_TEXT']


def test_a_plugged_widget_is_found_by_the_name_its_type_gives_it(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The settings window: one file of bare instances, the name in the type."""
    types, one = tmp_path / 'setting_types.gui', tmp_path / 'settings.gui'
    types.write_text('types S { type setting_title = textbox { name = "title" } '
                     'type setting_bool = widget { name = "bool" } }', encoding='utf-8')
    one.write_text('setting_title = {}\nsetting_bool = {}\n', encoding='utf-8')
    rows: list[guifiles.Row] = [('game', 'gui/settings/setting_types.gui', str(types)),
                              ('game', guimap.SETTING_WIDGETS, str(one))]
    monkeypatch.setattr(guifiles, 'files', lambda: rows)
    table, local = guifiles.type_table(rows)
    assert guimap.plugin_widget(guimap.SETTING_WIDGETS, 'bool', table, local)['type'] == 'setting_bool'
    with pytest.raises(guiparse.GuiError, match='no block named'):
        guimap.plugin_widget(guimap.SETTING_WIDGETS, 'nothing', table, local)


def test_a_widget_met_again_inside_itself_is_followed_as_deep_as_the_game_built_it(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each generation of the dynasty tree finds its source, where on disk the item ends at an empty
    node.

    Stopping at that node, 121 of the 574 named widgets landed on their own name (10 December
    2026)."""
    tree = window(tmp_path, 'w', {'gui/window.gui': (
        'types T { type tree_item = container { name = "item" textbox = { name = "who" } '
        'container = { name = "kids" tree_item = {} } } } window = { name = "w" tree_item = {} }')})
    kids = tree['children'][0]['children'][1]
    again = kids['children'][0]['children'][1]
    assert names(tree) == ['w', 'item', 'who', 'kids', 'item', 'who']
    assert again['children'] == [] and again['repeats'] is kids

    live: list[recorded.Harvested] = []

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
    assert all(source is not None and guibuild.attribute(source, 'name') == widget['name']
               for source, widget, _ in paired)
