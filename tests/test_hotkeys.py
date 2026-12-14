"""A button says its own key: the name of the shortcut it holds, the key the game's file binds
that name to, and how that key is said.

The place of the name in a button is derived against the shortcut file and never written down;
a key the reader keeps from the game is not said, because pressing it does not reach the button.
"""
import pytest

from product.derivation import checking
from product.disk import guibuild
from product.engine import channel, hotkeys, onscreen, recorded, widgettree
from product.reading import buttons, reading, units, widgets

BOUND = {'confirm': 'RETURN', 'confirm_2': 'alt+c', 'go_back': 'B', 'go_back_2': 'BACKSPACE', 'go_back_3': 'mb4',
         'tab_2': 'ctrl+2', 'tab_14': '', 'increase_speed': 'KP_PLUS', 'increase_speed_3': '+',
         'map_mode_players': 'ctrl+shift+P', 'build_queue': 'comma', 'character_window': 'F1', 'pause': 'SPACE'}


@pytest.fixture(autouse=True)
def bound(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hotkeys, '_BOUND', BOUND)


def test_a_key_is_said_as_a_player_reads_it() -> None:
    assert [hotkeys.spelled(BOUND[name]) for name in ('tab_2', 'go_back', 'go_back_2', 'increase_speed',
                                                   'increase_speed_3', 'map_mode_players', 'build_queue',
                                                   'character_window', 'pause')] == [
        'Ctrl+2', 'B', 'Backspace', 'Numpad Plus', 'Plus', 'Ctrl+Shift+P', 'Comma', 'F1', 'Space']
    # every name the shortcut file writes for a key of the numpad, and Delete, as a player reads it
    assert [hotkeys.spelled(key) for key in ('kp_7', 'ctrl+kp_0', 'kp_multiply', 'kp_divide', 'ctrl+del', 'insert')] == [
        'Numpad 7', 'Ctrl+Numpad 0', 'Numpad Times', 'Numpad Divide', 'Ctrl+Delete', 'Insert']


def test_a_binding_without_a_key_and_a_mouse_button_are_no_key() -> None:
    assert hotkeys.spelled('') is None and hotkeys.spelled('mb4') is None
    assert hotkeys.said(['tab_14', 'go_back_3', 'not_a_binding']) == ''


def test_a_key_the_reader_keeps_is_not_said() -> None:
    """Enter clicks the line the reader stands on, so a button that confirms on Enter says the
    other key it has, or nothing."""
    assert hotkeys.said(['confirm']) == ''
    assert hotkeys.said(['confirm', 'confirm_2']) == 'Alt+C'
    assert hotkeys.said(['go_back', 'go_back_2', 'go_back_3']) == 'B or Backspace'


def test_a_shortcut_is_worded_by_its_name() -> None:
    assert hotkeys.words('close_window') == 'closes the window' and hotkeys.words('tab_2') == 'tab 2'
    assert hotkeys.words('map_mode_players') == 'map mode players' and hotkeys.words('speed_1') == 'speed 1'


def test_only_a_name_the_file_binds_is_a_shortcut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(widgettree, 'strings', lambda buttons, _place: {
        a: {1: 'tab_2', 2: '', 3: 'button_back', 4: 'pause'}[a] for a in buttons})
    classes: dict[int, str | None] = {1: 'PushButton', 2: 'PushButton', 3: 'CheckButton', 4: 'Icon'}
    monkeypatch.setattr(hotkeys, 'PLACE', None)
    assert hotkeys.names_for(classes, classes) == {}       # the place is not known: nothing is said
    monkeypatch.setattr(hotkeys, 'PLACE', 64)
    assert hotkeys.names_for(classes, classes) == {1: 'tab_2'}


def _button(names: dict[int, str]) -> bytes:
    """An object of 96 bytes with a short string at each of the offsets named."""
    chunk = bytearray(96)
    for offset, name in names.items():
        text = name.encode()
        chunk[offset:offset + len(text)] = text
        chunk[offset + 16:offset + 24] = len(text).to_bytes(8, 'little')
        chunk[offset + 24:offset + 32] = (15).to_bytes(8, 'little')
    return bytes(chunk)


def test_the_place_of_a_shortcut_is_the_one_where_every_string_is_a_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    bindings = [f'tab_{number}' for number in range(1, 13)]
    objects = {0x1000 + 96 * index: _button({0: f'button_{index}', 32: bindings[index % 12]} if index % 7 else
                                            {0: f'button_{index}'})
               for index in range(60)}
    monkeypatch.setattr(channel, 'readmany', lambda addresses, _size: {a: objects[a] for a in addresses})
    assert checking.shortcut_field(list(objects), set(bindings)) == 32
    # a name that is no binding at that place, and no place holds: nothing is said rather than guessed
    objects[0x1000 + 96] = _button({0: 'button_1', 32: 'button_back'})
    assert checking.shortcut_field(list(objects), set(bindings)) is None


def _widget(address: str, parent: str, kind: str, shortcut: str | None = None) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': '', 'text': None,
            'own_rect': [0, 0, 1, 1], 'screen_rect': [0, 0, 1, 1], 'scale': [1, 1], 'alpha': 1.0, 'state': 0,
            'clipped': False, 'shortcut': shortcut}


def test_a_text_stands_on_the_nearest_button_above_it() -> None:
    tree = [_widget('button', 'top', 'PushButton'), _widget('layout', 'button', 'HBoxLayout'),
            _widget('text', 'layout', 'Textbox'), _widget('loose', 'top', 'Textbox')]
    by_address = {node['address']: node for node in tree}
    assert widgets.button_of(by_address['text'], by_address) is by_address['button']
    assert widgets.button_of(by_address['button'], by_address) is by_address['button']
    assert widgets.button_of(by_address['loose'], by_address) is None


def test_the_game_names_the_first_shortcut_and_the_gui_file_the_others() -> None:
    button = _widget('button', 'top', 'PushButton', 'confirm')
    source: guibuild.Node = {'type': 'button', 'attrs': [('shortcut', 'confirm'), ('shortcut', 'confirm_2')],
                           'children': []}
    by_address = {'button': button}
    assert buttons.shortcuts(button, by_address, {}, {id(button): source}) == ['confirm', 'confirm_2']
    assert buttons.shortcuts(button, by_address, {}, {}) == ['confirm']
    # a button that holds none says none, whatever its file declares
    other = _widget('other', 'top', 'PushButton')
    assert buttons.shortcuts(other, {'other': other}, {}, {id(other): source}) == []


def test_a_button_answers_to_the_shortcut_of_a_button_beside_it_that_does_the_same() -> None:
    """The option of an event: the button with the text selects it, and so does the button without
    a size beside it, which holds Shift+1. The one that holds Alt+1 previews the tooltip and lends
    nothing, and on a dangerous option the game hides the one that selects."""
    def node(kind: str, *clicks: str) -> guibuild.Node:
        return {'type': kind, 'attrs': [('onclick', click) for click in clicks], 'children': []}

    option = _widget('option', 'item', 'PushButton')
    select = _widget('select', 'item', 'PushButton', 'event_option_1')
    preview = _widget('preview', 'item', 'PushButton', 'sub_tab_1')
    tree = [_widget('item', 'top', 'Widget'), option, preview, select]
    by_address = {one['address']: one for one in tree}
    by_parent = {'item': [option, preview, select], 'top': [tree[0]]}
    source_of: dict[int, guibuild.Node | None] = {
                 id(option): node('button', '[EventOption.Select]'),
                 id(select): node('button', '[EventOption.Select]', "[GetVariableSystem.Clear('event_tooltip')]"),
                 id(preview): node('button', "[GetVariableSystem.Set('event_tooltip', EventOption.GetText)]",
                                   '[PdxGuiFoldOut.Unfold]')}
    assert buttons.lender(option, by_address, by_parent, source_of) is select
    # what the button on Alt+1 does is what it switches, not the name of its shortcut
    assert buttons.switched(source_of[id(preview)]) == 'event tooltip'
    assert buttons.switched(source_of[id(select)]) is None      # it also selects: not only a switch
    assert buttons.switched(source_of[id(option)]) is None
    assert buttons.shortcuts(option, by_address, by_parent, source_of) == ['event_option_1']
    select['state'] = onscreen.HIDDEN
    assert buttons.shortcuts(option, by_address, by_parent, source_of) == []


def test_a_unit_says_its_key_after_its_text_and_its_state() -> None:
    unit: units.Unit = {'text': 'Succession', 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '',
                          'state': None, 'explain': None, 'address': 'a', 'parent': 'p', 'chosen': True,
                          'keys': 'Ctrl+4'}
    assert reading.spoken(unit) == 'Succession, selected, Ctrl+4'
    unit['keys'] = ''
    assert reading.spoken(unit) == 'Succession, selected'
