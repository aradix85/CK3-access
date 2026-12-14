"""A state only a glow says: what the game draws over the whole of a button while a condition
holds is said by its name, in front of the text of the button.

The rule is the shape and not the name: a widget without text, with a `visible` condition, drawn,
in a button and covering it. Decoration covers a corner, a widget that holds the text is a part of
the button, and the glow of the open tab says selected already.
"""
from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import buttons, reading, units


def _widget(address: str, parent: str, kind: str, rect: list[float], name: str = '', text: str | None = None,
            state: int = 0) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': name, 'text': text,
            'own_rect': rect, 'screen_rect': rect, 'scale': [1, 1], 'alpha': 1.0, 'state': state, 'clipped': False}


def _source(**attrs: str) -> guibuild.Node:
    return {'type': 'icon', 'attrs': list(attrs.items()), 'children': []}


BUTTON = [100.0, 100.0, 400.0, 40.0]


def _marks(*inside: tuple[recorded.Harvested, guibuild.Node], down: str | None = None) -> list[str]:
    button = _widget('button', 'top', 'PushButton', BUTTON)
    text = _widget('text', 'button', 'Textbox', [110.0, 105.0, 200.0, 30.0], text='Scary book')
    tree = [_widget('top', '', 'Window', [0.0, 0.0, 1920.0, 1200.0]), button, text, *(node for node, _ in inside)]
    by_address = {node['address']: node for node in tree}
    source_of: dict[int, guibuild.Node | None] = {id(node): source for node, source in inside}
    source_of[id(button)] = _source(**({'down': down} if down else {}))
    return buttons.marks({'tree': tree}, by_address, source_of, (1920, 1200)).get('button', [])


def test_a_glow_over_the_whole_button_says_its_name() -> None:
    glow = _widget('glow', 'button', 'Icon', BUTTON, name='dangerous_option')
    assert _marks((glow, _source(visible="[EventOption.HasFlag('dangerous')]"))) == ['dangerous option']
    tenet = _widget('glow', 'button', 'Icon', BUTTON, name='core_tenet_glow')
    assert _marks((tenet, _source(visible='[Rite.HasTenet( TenetType.Self )]'))) == ['core tenet']


def test_what_the_game_hides_and_what_covers_a_corner_is_no_mark() -> None:
    condition = "[EventOption.HasFlag('dangerous')]"
    hidden = _widget('glow', 'button', 'Icon', BUTTON, name='dangerous_option', state=onscreen.HIDDEN)
    assert _marks((hidden, _source(visible=condition))) == []
    corner = _widget('crown', 'button', 'Icon', [100.0, 100.0, 40.0, 40.0], name='crown')
    assert _marks((corner, _source(visible='[Character.IsRuler]'))) == []
    unnamed = _widget('glow', 'button', 'Icon', BUTTON)
    assert _marks((unnamed, _source(visible=condition))) == []
    always = _widget('frame', 'button', 'Icon', BUTTON, name='frame')
    assert _marks((always, _source())) == []                    # no condition: it is always there


def test_the_glow_of_the_open_tab_and_a_part_that_holds_text_are_no_mark() -> None:
    selected = '[IsSelectedTaxObligation( TaxSlotObligation.Self )]'
    glow = _widget('glow', 'button', 'Widget', BUTTON, name='selection_glow')
    assert _marks((glow, _source(visible=selected)), down='[IsSelectedTaxObligation( TaxSlotObligation.Self )]') == []
    holder = _widget('holder', 'button', 'Widget', BUTTON, name='content')
    inner = _widget('inner', 'holder', 'Textbox', [110.0, 105.0, 100.0, 20.0], text='Cost: 5')
    assert _marks((holder, _source(visible='[Decision.IsShown]')), (inner, _source())) == []


def test_a_mark_is_said_in_front_of_the_text_and_after_unavailable() -> None:
    unit: units.Unit = {'text': 'Scary book', 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '',
                          'state': 'unavailable', 'explain': None, 'address': 'a', 'parent': 'p',
                          'marks': ['dangerous option'], 'keys': ''}
    assert reading.spoken(unit) == 'unavailable, dangerous option, Scary book'
