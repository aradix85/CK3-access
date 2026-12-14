"""The word for an icon in a text: by the concept link around it, before a number by the concept it is
the icon of, a state by `icons.json`, and nothing where the game names it nowhere or the text says
it already.

The texts are those of the harvest, as memory held them (1.21.1.1, 13 December 2026).
"""
import os
import re

from product.disk import gamewords, guifiles
from product.reading import icons


def said(raw: str) -> str:
    return icons.spoken(raw, gamewords.localization())


def test_an_icon_in_a_concept_link_says_that_concept() -> None:
    assert said('Average Cost: \x15TOOLTIP:GAME_CONCEPT,gold_i \x16gold_icon!\x15! 310') == 'Average Cost: Gold 310'
    assert said('\x15TOOLTIP:GAME_CONCEPT,influence_i \x16influence_icon!\x15! 250') == 'Influence 250'


def test_an_icon_beside_its_own_word_says_nothing_more() -> None:
    prowess = ('\x15E; \x15TOOLTIP:GAME_CONCEPT,prowess Prowess\x15!\x15!: \x15TOOLTIP:GAME_CONCEPT,prowess_i '
               '\x16skill_prowess_icon!\x15!+4')
    assert said(prowess) == 'Prowess: +4'
    hook = 'Use a \x15TOOLTIP:GAME_CONCEPT,hook_i \x16cs_weak_hook_icon!\x15!\x15e; \x15TOOLTIP:GAME_CONCEPT,hook Hook\x15!\x15!'
    assert said(hook) == 'Use a Hook'


def test_an_icon_in_no_link_names_the_number_after_it_and_nothing_before_a_word() -> None:
    assert said('Total Cost: \x16piety_icon_christian!2410') == 'Total Cost: Piety 2410'      # a faith's own piety
    assert said('\x16spiritual_fulfillment_icon!\x15P +\x15!\x15positive_value 22\x15!') == 'Spiritual Fulfillment +22'
    assert said('\x16opinion_icon! Popup') == 'Popup'           # a picture beside a label, in the message settings
    assert said('\x16time_icon! 30 years') == '30 years'        # no concept is the time icon's


def test_a_state_in_front_of_a_sentence_has_its_word_from_the_table() -> None:
    assert said('\x16warning_icon! \x15X Must be an Adult to change\x15!') == 'warning: Must be an Adult to change'
    assert said('\x15indent_newline:6 \x16trigger_pass_inactive! \x15trigger_inactive You are here\x15!\x15!') == (
        'met: You are here')
    assert said('No icon at all') == 'No icon at all'


def test_every_icon_of_the_table_is_a_texticon_of_the_game() -> None:
    """A patch that renames one would leave its word unsaid without a sound."""
    named: set[str] = set()
    for _, _, full in guifiles.files():
        if 'texticon' in os.path.basename(full):
            with open(full, encoding='utf-8-sig', errors='replace') as handle:
                named |= set(re.findall(r'icon\s*=\s*"?(\w+)', handle.read()))
    assert set(icons.STATES) <= named
