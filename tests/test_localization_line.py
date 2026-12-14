"""Which sentence a line of a localization file gives, without the game.

Until 10 December 2026 a line had to end at its closing quote, so every sentence with a comment
behind it was no key: 12526 lines of 1.21.1.1, most of them names. The game reads them: the save
of the Japanese state carries the first name `Koremochi_3`, whose line ends in a comment, and the
game itself wrote the player's name there as Koremochi.
"""
from product.disk import gamewords


def sentence(line: str) -> tuple[str, str] | None:
    found = gamewords.LOCALIZATION.match(line)
    return (found.group(1), found.group(2)) if found else None


def test_a_comment_behind_the_sentence_is_dropped() -> None:
    assert sentence(' Koremochi_3: "Koremochi" # 惟用\n') == ('Koremochi_3', 'Koremochi')
    assert sentence(' Zhilugu:0 "Zhílugu" # (Zhílǔgǔ)\n') == ('Zhilugu', 'Zhílugu')


def test_a_sentence_keeps_its_own_quotes_and_markup() -> None:
    assert sentence(' k.desc:0 ""#EMP You failed too?!#!" yells [employer.GetFirstName]."\n') == (
        'k.desc', '"#EMP You failed too?!#!" yells [employer.GetFirstName].')
    assert sentence(' WARN:2 "@warning_icon! #X Not now#!"\n') == ('WARN', '@warning_icon! #X Not now#!')


def test_a_comment_line_is_no_key() -> None:
    assert sentence(' # Koremochi: "Koremochi"\n') is None
