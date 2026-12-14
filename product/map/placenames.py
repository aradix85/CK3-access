"""Which place a line names, from the game and its files and never from a guess: a link in the text
names its object exactly, else the gui file says a title, a province or a holding fills the text,
and its name, in the language of the game, says which.

Of the 213 title names in the harvest 163 stood on one county, 21 on more, said each with its tier,
and 26 on none, such as a realm named after its dynasty (12 December 2026, 1.21.1.1). The widget
holds no place: two pointers deep from the text widgets of London's holding view stood no title
object, record or number, since the game works the name out when it draws.
"""
import collections
import re
from typing import NamedTuple

from product.disk import datatypes, gamewords, mapdata
from product.engine import widgettree
from product.model import numbering, records

# A link names its object by number in its tooltip or in its click: a faith's tooltip names it by
# key, `TOOLTIP:FAITH,catholic`, and only its click by number, `ONCLICK:FAITH,14` (Harold,
# 13 December 2026).
LINK = re.compile('\x15(?:ONCLICK|TOOLTIP):(LANDED_TITLE|PROVINCE|CHARACTER|FAITH|RITE|CULTURE),(\\d+) ')
# A code of the game's markup: one that opens runs to a space, and \x15! closes the last one open.
CODE = re.compile('\x15(!|[^ !]* )')
BARONY_KINDS = ('Province', 'Holding')
PLACE_KINDS = ('Title', *BARONY_KINDS)

# A key of the localisation that names a tier, plain or for one government and culture
# (`county_feudal_english` is Earldom), and a value that is one or two words.
TIER_KEY = re.compile(r'^(barony|county|duchy|kingdom|empire|hegemony)(_\w+)?$')
TIER_NAME = re.compile(r'^[^\W\d_]+( [^\W\d_]+)?$')
# The game's templates for a title with its tier, which say on which side of the name the tier
# stands and what stands between them, in the language of the game (`title_order`).
TEMPLATES = ('TITLE_TIERED_NAME', 'TITLE_DEFINITIVE_NAME')
TEMPLATE = re.compile(r'(.*)\$NAME\$(.*)')


class Order(NamedTuple):
    """How the game writes a title with its tier: whether the name comes first, and what may stand
    right beside the name on the side of the tier, '' where the two are written together."""
    name_first: bool
    beside: frozenset[str]


def title_order(words: dict[str, str]) -> Order:
    """How the language of the game writes a title with its tier, from its own two templates, which
    have to put the name on the same side: "$TIER|U$ of $NAME$" in English puts it last after a
    space, "$NAME$$TIER|U$" in Japanese and Chinese first with nothing after it.

    Read in all nine languages (13 December 2026, 1.21.1.1)."""
    sides: set[bool] = set()
    beside: set[str] = set()
    for key in TEMPLATES:
        found = TEMPLATE.fullmatch(words[key])
        if found is None:
            raise ValueError(f'{key} holds no $NAME$: {words[key]!r}')
        before, after = found.groups()
        name_first = '$TIER' in after
        sides.add(name_first)
        beside.add(after[:after.index('$')][:1] if name_first else before[before.rindex('$') + 1:][-1:])
    if len(sides) != 1:
        raise ValueError(f'the templates of a title put the name on both sides: {[words[key] for key in TEMPLATES]}')
    return Order(sides.pop(), frozenset(beside))


class Named(NamedTuple):
    """A place a line names: the words it is shown as, county -> the title that stands on it ('' for
    a province or a character's capital), whether a character is named, and the province itself
    when a province is named, which is measured where it lies, at sea too."""
    shown: str
    counties: dict[str, str]
    person: bool
    province: int | None = None


def links(raw: str) -> list[tuple[str, int, str]]:
    """(kind, number, the words it is shown as) for every link in a raw text, the words running to
    the close of the link's own code with the codes inside taken out, leaving out a link that shows
    no words, one inside another, and an object the text names a second time.

    The marriage window wraps a name in codes of its own, and the house list links its empty head to
    character 4294967295 (Harold, 13 December 2026)."""
    out: list[tuple[str, int, str]] = []
    inside = 0
    for found in LINK.finditer(raw):
        if found.start() < inside:
            continue
        depth, end = 1, len(raw)
        for code in CODE.finditer(raw, found.end()):
            depth += -1 if code.group(1) == '!' else 1
            if depth == 0:
                end = code.start()
                break
        inside = end
        shown = widgettree.strip_markup(raw[found.end():end])
        if shown and (found.group(1), int(found.group(2))) not in {(kind, number) for kind, number, _ in out}:
            out.append((found.group(1), int(found.group(2)), shown))
    return out


def tier_words(words: dict[str, str]) -> dict[str, set[str]]:
    """A word for a tier as the game shows it -> the first letters of the title keys of that tier:
    Duchy and Banate are d, Earldom is c, Despotate both d and k; 282 words on 1.21.1.1."""
    found: dict[str, set[str]] = collections.defaultdict(set)
    for key, value in words.items():
        tier = TIER_KEY.match(key)
        if tier and TIER_NAME.match(value):
            found[value].add(tier.group(1)[0])
    return found


class PlaceNames:
    """The map and every name on it, built once, and which place a line names."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.world = mapdata.Map()
        self.by_name: dict[str, set[str]] = collections.defaultdict(set)
        for key, row in self.world.titles.items():
            for name in row['names']:
                self.by_name[name].add(key)
        self.longest = sorted(self.by_name, key=len, reverse=True)
        self.words = gamewords.localization()
        self.tiers = tier_words(self.words)
        self.tier_order = sorted(self.tiers, key=len, reverse=True)     # Grand Duchy before Duchy
        self.order = title_order(self.words)

    def titles_named(self, text: str, kind: str) -> set[str]:
        """The titles whose name stands at the end of the text where the language puts it, by the
        longest name that does, the tier word beside it saying which tier and a province or a
        holding being a barony; where a language writes name and tier together, a name at the start
        counts only before a tier word or alone.

        "Duchy of Moldavia" was said as the kingdom until 13 December 2026, heard on Harold."""
        name_first, beside = self.order
        for name in self.longest:
            if text == name:
                rest = ''
            elif name_first and any(text.startswith(name + mark) for mark in beside):
                rest = text[len(name):].strip()
            elif not name_first and any(text.endswith(mark + name) for mark in beside):
                rest = text[:len(text) - len(name)].strip()
            else:
                continue
            tiers = next((self.tiers[word] for word in self.tier_order
                          if (rest.endswith(word) if name_first else rest == word or rest.startswith(word + ' '))), None)
            if rest and tiers is None and '' in beside:
                continue        # written together, and what follows the name is no tier: a longer word
            found = self.by_name[name]
            if kind in BARONY_KINDS:
                found = {key for key in found if key.startswith('b_')}
            if found:
                return {key for key in found if key[0] in (tiers or set())} or found
        return set()

    def stands_in(self, name: str, text: str) -> bool:
        """Does a name stand in a text as a whole word: between spaces or at an edge, or anywhere
        where the language writes its words together, as its template for a title says
        (`title_order`), since there no space bounds a word."""
        if '' in self.order.beside:
            return name in text
        return re.search(rf'(?<!\S){re.escape(name)}(?!\S)', text) is not None

    def seat(self, handle: int) -> str | None:
        """The county of a character's capital, as the game holds it now."""
        capital = records.character(self.pid, handle).get('realm_capital')
        key = None if capital is None else numbering.key(self.pid, 'title', int(capital))
        return self.world.county_for(key) if key else None

    def named(self, raw: str, source: str | None, words: dict[str, str]) -> list[Named]:
        """Every place the line names, in order: by a link exactly, a character by its capital, else
        a name the gui file fills with a title, a province or a holding; a title without land, a
        name no file carries and a character without a capital come with no county."""
        out: list[Named] = []
        for kind, number, shown in links(raw):
            if kind == 'LANDED_TITLE':
                key = numbering.key(self.pid, 'title', number)
                county = self.world.county_for(key) if key else None
                out.append(Named(shown, {county: key} if county and key else {}, False))
            elif kind == 'PROVINCE':
                out.append(self.province(shown, number))
            elif kind == 'CHARACTER':
                county = self.seat(number)
                out.append(Named(shown, {county: ''} if county else {}, True))
        plain = ' '.join(widgettree.strip_markup(raw).split())
        if out or not plain:
            return out
        for called in datatypes.chains(source, words):
            filled = datatypes.kind_of(called)
            if filled in PLACE_KINDS:
                titles = self.titles_named(plain, filled)
                counties: dict[str, str] = {}
                for key in sorted(titles, key=lambda one: 'hekdcb'.index(one[0])):
                    county = self.world.county_for(key)
                    if county and county not in counties:
                        counties[county] = key
                return [Named(plain, counties if titles else {'': ''}, False)]
        return out

    def province(self, shown: str, number: int) -> Named:
        """A province a line links to, with its county where it lies in one."""
        county = self.world.county_of.get(number)
        return Named(shown, {county: ''} if county else {}, False, number)

    def point(self, named: Named) -> tuple[float, float] | None:
        """Where on the map a place lies, as the place key measures it: a province where it is, at
        sea too, else its first county, or None for a place without land or a name no file has."""
        if named.province is not None and named.province in self.world.centres:
            x, y = self.world.centres[named.province]
            return float(x), float(y)
        county = next((county for county in named.counties if county), None)
        return self.world.where(county) if county else None

    def in_tooltip(self, texts: tuple[str, ...]) -> list[Named]:
        """The provinces a tooltip of the game links to, each said by the sentence it stands in, on a
        character where it is now, its titles and characters left out.

        Each of the five council tooltips held one province link, landed or not (13 December 2026,
        Harold)."""
        out: list[Named] = []
        for text in texts:
            for line in text.split('\n'):
                sentence = ' '.join(widgettree.strip_markup(line).split())
                out += [self.province(sentence, number) for kind, number, _ in links(line) if kind == 'PROVINCE']
        return out
