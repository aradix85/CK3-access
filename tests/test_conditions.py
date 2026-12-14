"""A condition of the gui files comes to what the window shows of its parts, and to nothing known
where the window shows nothing.

The big portraits of a character event show their tooltip only without the name plates, which the
window draws under `IsGameSettingEnabled('show_event_name_plates')`: with the plates on, the reader
said "icon" for each portrait and "no tooltip here" on the explain key (14 December 2026, Harold,
debug.1 and lover.0001)."""
from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import conditions

PORTRAIT = ("[And(EventWindowData.ShouldShowPortraitInfo('right_portrait'), "
            "Not(IsGameSettingEnabled('show_event_name_plates')))]")
PLATES = "[IsGameSettingEnabled('show_event_name_plates')]"


def test_and_or_not_over_what_is_witnessed() -> None:
    plates_on = {"IsGameSettingEnabled('show_event_name_plates')": True}
    assert conditions.holds(PORTRAIT, plates_on) is False      # one part false: the whole is
    assert conditions.holds(PORTRAIT, {"IsGameSettingEnabled('show_event_name_plates')": False}) is None
    assert conditions.holds('[Or( Not(InDebugMode), IsPauseMenuShown )]', {'InDebugMode': False}) is True
    assert conditions.holds('[Not(IsInteractionMenuOpenForCharacter(Character.GetID))]', plates_on) is None
    assert conditions.holds('no', {}) is False and conditions.holds('yes', {}) is True


def _widget(address: str, parent: str, state: int | None) -> recorded.Harvested:
    rect = [0.0, 0.0, 10.0, 10.0]
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': 'Widget', 'name': '',
            'text': None, 'own_rect': rect, 'screen_rect': rect, 'scale': [1, 1], 'alpha': 1.0,
            'state': state, 'clipped': False}


def test_a_widget_witnesses_its_own_condition_where_its_parent_is_drawn() -> None:
    """A condition with a data context in it is no witness: it may hold for one character and not
    for the next."""
    window, plates, lover, hidden_parent, under = (_widget('w', '', 0), _widget('p', 'w', 0), _widget('l', 'w', onscreen.HIDDEN),
                                                   _widget('h', 'w', onscreen.HIDDEN), _widget('u', 'h', 0))
    tree = [window, plates, lover, hidden_parent, under]
    sources: dict[int, guibuild.Node | None] = {
        id(plates): {'type': 'container', 'attrs': [('visible', PLATES)], 'children': []},
        id(lover): {'type': 'icon', 'attrs': [('visible', '[Character.IsLover]')], 'children': []},
        id(under): {'type': 'icon', 'attrs': [('visible', '[InDebugMode]')], 'children': []}}
    by_address = {node['address']: node for node in tree}
    assert conditions.witnessed(tree, sources, by_address) == {"IsGameSettingEnabled('show_event_name_plates')": True}
