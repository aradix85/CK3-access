"""A choice the game draws its red cross on says unavailable, and the items of a grid that fills
row by row are said row by row, without the game.

Measured 16 December 2026 on 1.21.2: the terms of a republic, three to a row, were said column by
column, and a term, a decision or an activity with a cross sounded like one that can be chosen,
since the game leaves its button switched on.
"""
from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import buttons, reading, units, widgets

SCREEN = (1920, 1200)
CONDITION = '[Not( Decision.IsPossibleForPlayer )]'
TEXTURE = 'gfx/interface/icons/symbols/icon_cross.dds'


def _widget(address: str, parent: str, kind: str, rect: list[float], text: str | None = None,
            state: int = 0) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': '', 'text': text,
            'own_rect': rect, 'screen_rect': rect, 'scale': [1, 1], 'alpha': 1.0, 'state': state, 'clipped': False}


def _source(**attrs: str) -> guibuild.Node:
    return {'type': 'icon', 'attrs': list(attrs.items()), 'children': []}


def _crossed(state: int = 0, hangs_in: str = 'layout', **attrs: str) -> set[str]:
    """The crossed buttons of a window with one button, whose cross is itself of the class of a
    button, as `highlight_icon` is."""
    cross = _widget('cross', hangs_in, 'PushButton', [470.0, 105.0, 30.0, 30.0], state=state)
    tree = [_widget('top', '', 'Window', [0.0, 0.0, 1920.0, 1200.0]),
            _widget('button', 'top', 'PushButton', [100.0, 100.0, 400.0, 40.0]),
            _widget('layout', 'button', 'HBoxLayout', [100.0, 100.0, 400.0, 40.0]), cross]
    return buttons.crossed({'tree': tree}, {node['address']: node for node in tree}, {id(cross): _source(**attrs)}, SCREEN)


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
