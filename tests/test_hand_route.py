"""How `tools.ck3.hand.route_of` reads a hand route back out of a record, so the key round can walk it.

A step's target is never written in the route, only the window the next step is pressed in; a step
pressed in the same window as the next one only changed the window standing open, as a tab does.
"""
from tools.ck3 import hand


def test_a_recorded_route_comes_back_as_steps() -> None:
    route = ("hand: F1, CharacterWindow.SetTab('family') in character_window, right:DefaultOnCharacterRightClick "
             'in character_window, InteractionItem.OnClick@Vassal>2 more in character_interaction_menu_window, '
             'InteractionItem.OnClick@Grant Court Position in character_interaction_menu_window')
    assert hand.route_of(route, 'court_task_interaction_window') == ('character_window', 'F1', [
        ("CharacterWindow.SetTab('family')", ''),
        ('right:DefaultOnCharacterRightClick', 'character_interaction_menu_window'),
        ('InteractionItem.OnClick@Vassal>2 more', ''),
        ('InteractionItem.OnClick@Grant Court Position', 'court_task_interaction_window')])
    assert hand.route_of('hand: F1, marry_off_interaction in character_window', 'marriage_interaction_window') == (
        'character_window', 'F1', [('marry_off_interaction', 'marriage_interaction_window')])
    assert hand.route_of('hand: F1, hover:tutorial_highlight_main_character_button in character_window, '
                         "'memories' in character_window", 'memories_window') == ('character_window', 'F1', [
        ('hover:tutorial_highlight_main_character_button', ''), ("'memories'", 'memories_window')])
    assert hand.route_of('hand: F9, DecisionsViewItem.OnSelect@Found Military Order in decisions_view, '
                         'button:change_capital in decisiondetail_view', 'lease_out_baronies_window') == (
        'decisions_view', 'F9', [('DecisionsViewItem.OnSelect@Found Military Order', 'decisiondetail_view'),
                                 ('button:change_capital', 'lease_out_baronies_window')])
    assert hand.route_of('hand: button:button_x', 'x_window') == ('x_window', 'button:button_x', [])
    assert hand.route_of('hand: event:debug.1000', 'character_event') == ('character_event', 'event:debug.1000', [])


def test_the_last_step_records_its_window_also_when_it_is_pressed_in_that_window() -> None:
    """The holding view is recorded as a press on a district leaves it; read back without a target,
    the comparison round of 1.21.1 pressed the district and recorded nothing (4 December 2026)."""
    assert hand.route_of('hand: alt+S, GUIDistrictItem.OnClick in holding_view', 'holding_view') == (
        'holding_view', 'alt+S', [('GUIDistrictItem.OnClick', 'holding_view')])
    assert hand.route_of("hand: alt+S, HoldingView.SetTab('x') in holding_view, GUIDistrictItem.OnClick in holding_view",
                         'holding_view') == ('holding_view', 'alt+S', [
                             ("HoldingView.SetTab('x')", ''), ('GUIDistrictItem.OnClick', 'holding_view')])


def test_a_route_the_tool_cannot_walk_again_is_refused() -> None:
    assert hand.route_of('hand: F9, Hunt, Plan Hunt, Confirm, the capital', 'activity_planner') is None
    assert hand.route_of('hand: button:button_migrate, the county tier and Sarysyn on the map clicked with '
                         'the real mouse', 'window_migration') is None
    assert hand.route_of('shortcut F1', 'character_window') is None
    assert hand.route_of('hand: standing:Brussels on the map clicked with the real mouse', 'travel_planner_window') is None
    assert hand.route_of('hand: standing:Brussels on the map clicked with the real mouse, '
                         'TravelPlanner.OpenTravelRouteEditWindow in travel_planner_window',
                         'travel_route_edit_window') is None
