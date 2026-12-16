"""A choice the game draws its red cross on says unavailable, a requirement behind a tick or a cross
says met or not met, and the items of a grid that fills row by row are said row by row, without the game.

Measured 16 December 2026 on 1.21.2: the terms of a republic, three to a row, were said column by
column, and a term, a decision or an activity with a cross sounded like one that can be chosen,
since the game leaves its button switched on.
"""
from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import reading, ticks, units, widgets

SCREEN = (1920, 1200)
CONDITION = '[Not( Decision.IsPossibleForPlayer )]'
TEXTURE = 'gfx/interface/icons/symbols/icon_cross.dds'


def _widget(address: str, parent: str, kind: str, rect: list[float], text: str | None = None,
            state: int = 0) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': '', 'text': text,
            'own_rect': rect, 'screen_rect': rect, 'scale': [1, 1], 'alpha': 1.0, 'state': state, 'clipped': False}


def _source(*children: guibuild.Node, **attrs: str) -> guibuild.Node:
    return {'type': 'icon', 'attrs': list(attrs.items()), 'children': list(children)}


def _crossed(state: int = 0, hangs_in: str = 'layout', **attrs: str) -> set[str]:
    """The crossed buttons of a window with one button, whose cross is itself of the class of a
    button, as `highlight_icon` is."""
    cross = _widget('cross', hangs_in, 'PushButton', [470.0, 105.0, 30.0, 30.0], state=state)
    tree = [_widget('top', '', 'Window', [0.0, 0.0, 1920.0, 1200.0]),
            _widget('button', 'top', 'PushButton', [100.0, 100.0, 400.0, 40.0]),
            _widget('layout', 'button', 'HBoxLayout', [100.0, 100.0, 400.0, 40.0]), cross]
    return ticks.crossed({'tree': tree}, {node['address']: node for node in tree}, {id(cross): _source(**attrs)}, SCREEN)


def test_a_drawn_cross_on_a_button_bars_that_button() -> None:
    assert _crossed(texture=TEXTURE, visible=CONDITION) == {'button'}
    assert _crossed(texture='gfx/interface/icons/symbols/icon_check.dds', visible=CONDITION) == set()


def test_a_cross_that_is_hidden_or_says_something_else_bars_nothing() -> None:
    assert _crossed(state=onscreen.HIDDEN, texture=TEXTURE, visible=CONDITION) == set()
    assert _crossed(hangs_in='top', texture=TEXTURE, visible=CONDITION) == set()         # on no button
    assert _crossed(texture=TEXTURE) == set()                           # a part of the picture of a save
    assert _crossed(texture=TEXTURE, visible=CONDITION, tooltip='CANNOT_JOIN') == set()     # a line itself


def test_a_crossed_button_is_unavailable_though_the_game_left_it_on() -> None:
    assert widgets.state_word(0, crossed=True) == 'unavailable'
    assert widgets.state_word(0) is None


def test_a_cross_in_a_picture_bars_that_picture() -> None:
    cross = _widget('cross', 'picture', 'Icon', [10.0, 10.0, 25.0, 25.0])
    tree = [_widget('top', '', 'Window', [0.0, 0.0, 1920.0, 1200.0]), _widget('picture', 'top', 'Icon', [0.0, 0.0, 30.0, 30.0]), cross]
    source_of: dict[int, guibuild.Node | None] = {id(cross): _source(texture=TEXTURE, visible=CONDITION)}
    assert ticks.crossed({'tree': tree}, {node['address']: node for node in tree}, source_of, SCREEN) == {'picture'}


def _required(met: bool, *texts: str) -> dict[str, str]:
    """What a row with a tick and a cross, of which one is drawn, says before its texts."""
    place = [0.0, 0.0, 300.0, 30.0]
    row = _widget('row', '', 'HBoxLayout', place)
    tick = _widget('tick', 'row', 'Icon', place, state=0 if met else onscreen.HIDDEN)
    cross = _widget('cross', 'row', 'Icon', place, state=onscreen.HIDDEN if met else 0)
    tree = [row, tick, cross, *(_widget(text, 'row', 'Textbox', place, text=text) for text in texts)]
    on = _source(texture='gfx/interface/icons/symbols/icon_check.dds', visible='[Title.IsValid]')
    off = _source(texture=TEXTURE, visible='[Not( Title.IsValid )]')
    source_of: dict[int, guibuild.Node | None] = {
        id(tick): on, id(cross): off, id(row): _source(on, off, *(_source(text=text) for text in texts))}
    return ticks.requirements({'tree': tree}, {node['address']: node for node in tree}, source_of, SCREEN)


def test_a_requirement_behind_a_tick_or_a_cross_says_whether_it_is_met() -> None:
    assert _required(True, 'You have the approval') == {'You have the approval': 'met:'}
    assert _required(False, 'You have the approval') == {'You have the approval': 'not met:'}
    assert _required(False, 'Will not accept', '-64', '5%') == {}          # the answer to a proposal says it itself


def _unit(text: str, state: str | None) -> units.Unit:
    return {'text': text, 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '', 'state': state,
            'explain': None, 'address': text, 'parent': 'p'}


def test_a_state_shared_in_one_line_is_said_once() -> None:
    wedding = [_unit('Grand Wedding', 'unavailable'), _unit('Gold 150', 'unavailable')]
    assert reading.together(wedding) == 'unavailable, Grand Wedding, Gold 150'
    assert reading.together(wedding, 'unavailable') == 'Grand Wedding, Gold 150'
    assert reading.together([_unit('Feast', None), _unit('Gold 55', 'unavailable')]) == 'Feast, unavailable, Gold 55'


def _order(**attrs: str) -> list[str]:
    """The items of a grid three wide, in the order the game builds them, as they are read."""
    grid = _widget('grid', '', 'FixedGridBox', [0.0, 0.0, 480.0, 180.0])
    items = [_widget(name, 'grid', 'PushButton', [x, y, 160.0, 90.0]) for name, x, y in (
        ('5', 0.0, 0.0), ('20', 0.0, 90.0), ('10', 160.0, 0.0), ('25', 160.0, 90.0), ('15', 320.0, 0.0), ('life', 320.0, 90.0))]
    return [node['address'] for node in widgets.live_order({'grid': items}, grid, {id(grid): _source(**attrs)})[1:]]


def test_a_grid_that_fills_row_by_row_is_read_row_by_row() -> None:
    assert _order(flipdirection='yes', datamodel_wrap='3') == ['5', '10', '15', '20', '25', 'life']
    assert _order(datamodel_wrap='2') == ['5', '20', '10', '25', '15', 'life']
