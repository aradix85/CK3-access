"""The right click of a line: what the gui files give a right click beside it (`rightclick.right_targets`)."""
from typing import cast

import pytest

from product.disk import guibuild
from product.engine import recorded
from product.reading import rightclick, widgets

PORTRAIT = '[DefaultOnCharacterRightClick(Character.GetID)]'
ARMS = '[DefaultOnCoatOfArmsRightClick(Title.GetID)]'


def widget(address: str, parent: str) -> recorded.Harvested:
    return cast(recorded.Harvested, {'address': address, 'parent': parent})


def gui(key: str, value: str) -> guibuild.Node:
    return cast(guibuild.Node, {'attrs': [(key, value)]})


def test_the_right_click_on_the_kind_of_object_the_line_shows_goes_first(monkeypatch: pytest.MonkeyPatch) -> None:
    """A candidate row of the marriage window (Harold, 13 December 2026): the portrait beside the
    button of the row, and in the button the name and the coat of arms of a claimed title."""
    monkeypatch.setattr(widgets, 'on_screen', lambda *_: True)
    tree = [widget('row', 'list'), widget('portrait', 'row'), widget('button', 'row'),
            widget('name', 'button'), widget('arms', 'button'), widget('label', 'button')]
    by = {one['address']: one for one in tree}
    sources: dict[int, guibuild.Node | None] = {
        id(by['portrait']): gui('onrightclick', PORTRAIT), id(by['arms']): gui('onrightclick', ARMS),
        id(by['name']): gui('text', '[Character.GetUINameNoTooltip|U]'), id(by['label']): gui('text', 'LABEL')}
    record = cast(recorded.Record, {'tree': tree})
    found = rightclick.right_targets(record, by, sources, (1920, 1200), ['name', 'label'], {'LABEL': 'Claims'})
    # The name shows a character: its portrait. A text that shows no object keeps the nearest.
    assert found == {'name': 'portrait', 'label': 'arms'}
    # The same chain, not the same type: the attacker's title is no defender's coat of arms.
    sources[id(by['name'])] = gui('text', '[War.GetActiveCasusBelli.GetAttacker.GetPrimaryTitle.GetNameNoTierNoTooltip]')
    sources[id(by['arms'])] = gui('onrightclick', '[DefaultOnCoatOfArmsRightClick('
                                                 'War.GetActiveCasusBelli.GetDefender.GetPrimaryTitle.GetID)]')
    sources[id(by['portrait'])] = gui('onrightclick', '[DefaultOnCoatOfArmsRightClick('
                                                     'War.GetActiveCasusBelli.GetAttacker.GetPrimaryTitle.GetID)]')
    assert rightclick.right_targets(record, by, sources, (1920, 1200), ['name'], {}) == {'name': 'portrait'}
    sources[id(by['name'])] = gui('text', '[Character.GetUINameNoTooltip|U]')
    sources[id(by['portrait'])] = gui('onrightclick', PORTRAIT)
    # Two portraits that both act on a character tell none apart, and the nearest decides.
    tree.append(widget('second', 'row'))
    by['second'] = tree[-1]
    sources[id(by['second'])] = gui('onrightclick', PORTRAIT)
    assert rightclick.right_targets(record, by, sources, (1920, 1200), ['name'], {}) == {'name': 'arms'}
