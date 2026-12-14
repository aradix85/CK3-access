"""The comparison of two harvest records says what a patch did to a window, without a game."""
import json
import pathlib

import pytest

from tools.ck3 import compare, harvestrecord


def record(exe: str, names: list[str], route: str = 'shortcut F2') -> dict[str, object]:
    return {'window': 'my_realm_window', 'opened': True, 'exe': exe, 'route': route,
            'tree': [{'name': name} for name in names]}


def test_a_window_the_patch_left_alone_is_the_same() -> None:
    """Rows and nameless widgets do not count: a list is as long as the state makes it."""
    old = record('1.20', ['header', 'row', 'row', ''])
    new = record('1.21', ['header', 'row', 'row', 'row', 'row', ''])
    assert compare.verdict(old, new) == ('same', 'the same 2 names')


def test_a_rebuilt_window_names_what_came_and_went() -> None:
    old = record('1.20', ['header', 'holdings', 'close'])
    new = record('1.21', ['header', 'districts', 'build_queue'])
    assert compare.verdict(old, new) == (
        'changed', '2 names new (build_queue, districts), 2 gone (close, holdings), 1 kept')


def test_a_key_that_moved_is_said() -> None:
    old = record('1.20', ['header'], 'shortcut F5')
    new = record('1.21', ['header'], 'shortcut F6')
    assert compare.verdict(old, new) == ('same', 'the same 1 names; opened by shortcut F6, was shortcut F5')


def test_nothing_is_claimed_before_the_window_was_opened_again() -> None:
    old = record('1.20', ['header'])
    assert compare.verdict(old, None)[0] == 'waiting'
    assert compare.verdict(old, record('1.20', ['other']))[0] == 'waiting'


def test_a_route_is_walked_again_on_the_key_of_this_build() -> None:
    """A hand route of 1.20 opens the decisions on F8; the map of 1.21 names F9."""
    mapped = {'decisions_view': {'shortcut': 'F9'}, 'my_realm_window': {'shortcut': 'F2'}}
    by_hand = {'window': 'decisiondetail_view', 'route': 'hand: F8, PushButton in decisions_view'}
    assert compare.commands(by_hand, mapped) == ['hand', 'decisions_view', 'F9', 'PushButton=decisiondetail_view']
    assert compare.commands({'window': 'my_realm_window', 'route': 'shortcut F2'}, mapped) == ['harvest', 'my_realm_window']
    assert compare.commands({'window': 'diarchy_window', 'route': 'chain X in my_realm_window'}, mapped) == [
        'harvest', '--chain', 'diarchy_window']
    # A chain that came up along a view is asked for by that view, as the files name it.
    assert compare.commands({'window': 'activity_list_detail_host', 'route': 'chain X in activity_list',
                             'views': ['activity_list_detail_host_window']}, mapped) == [
        'harvest', '--chain', 'activity_list_detail_host_window']
    # The activity list lost its key in 1.21: it opens from its button, never through the console.
    assert compare.commands({'window': 'activity_list', 'route': 'shortcut F9'}, mapped) == [
        'harvest', '--click', 'activity_list']
    assert compare.commands({'window': 'war_results', 'route': 'clock: the game showed it'}, mapped) is None
    assert compare.commands({'window': 'army_window', 'route': 'hand: standing: a click on the map'}, mapped) is None


def test_a_chain_behind_a_chain_is_asked_again_once_its_source_is_written() -> None:
    """The first round has no route for the filter and says nothing of it; the second has."""
    asked: list[list[str]] = []

    def one_round(names: list[str]) -> list[str]:
        asked.append(names)
        return {1: ['1/1 view tax_slot_vassals   recorded'], 2: ['1/1 vassals_filter_window   recorded']}.get(len(asked), [])

    said = compare.chain_rounds(['tax_slot_vassals', 'vassals_filter_window', 'no_route_window'], one_round)
    assert asked == [['tax_slot_vassals', 'vassals_filter_window', 'no_route_window'],
                     ['vassals_filter_window', 'no_route_window'], ['no_route_window']]
    assert len(said) == 2


def test_a_line_about_a_longer_name_is_not_about_this_window() -> None:
    assert compare.mentions('accolade_view: stopped: nothing in knight_view can be pressed', 'accolade_view')
    assert not compare.mentions('create_accolade_view: in knight_view pressed PushButton', 'accolade_view')
    assert compare.mentions('  2/2 view tax_slot_vassals     window_tax_slot_vassals: 680 widgets', 'tax_slot_vassals')


def test_a_route_that_no_longer_opens_it_is_lost() -> None:
    old = record('1.20', ['header'])
    refused = {'window': 'my_realm_window', 'opened': False, 'exe': '1.21', 'reason': 'did not open in 3 tries'}
    assert compare.verdict(old, refused) == ('lost', 'the route no longer opens it: did not open in 3 tries')


def test_a_window_keeps_the_record_it_had_until_a_newer_one_replaces_it(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A record set aside whose route opened nothing goes back over the refusal the round left, with
    its capture, and never over a record that opened (her decision, 4 December 2026)."""
    out, aside = tmp_path / 'harvest', tmp_path / 'aside'
    out.mkdir()
    aside.mkdir()
    monkeypatch.setattr(harvestrecord, 'OUT', str(out))
    (aside / 'siege_window.json').write_text(json.dumps(record('1.20', ['header'])), encoding='utf-8')
    (aside / 'siege_window.jpg').write_bytes(b'capture')
    (out / 'siege_window.json').write_text(json.dumps({'window': 'siege_window', 'opened': False, 'reason': 'hidden'}),
                                           encoding='utf-8')
    compare.put_back(str(aside), ['siege_window'])
    assert json.loads((out / 'siege_window.json').read_text(encoding='utf-8'))['exe'] == '1.20'
    assert (out / 'siege_window.jpg').read_bytes() == b'capture' and not list(aside.iterdir())
    (aside / 'siege_window.json').write_text(json.dumps(record('1.19', ['header'])), encoding='utf-8')
    with pytest.raises(SystemExit, match='not written over'):
        compare.put_back(str(aside), ['siege_window'])
