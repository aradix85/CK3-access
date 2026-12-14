"""Where a place a line names lies on the map, said from the player's capital.

**Which place a line names comes from the game and its files, never from a guess** (measured
12 December 2026 over the harvest, 1.21.1.1, and on Harold):
- **A link in the text names its object exactly.** The game writes `TOOLTIP:LANDED_TITLE,<number>`,
  `TOOLTIP:PROVINCE,<number>` or `TOOLTIP:CHARACTER,<number>` in front of the word it shows, and
  closes the link after it; 167 harvested texts carry 207 links (13 December 2026), and every one
  wraps the word in codes of its own, so the word runs to the link's own close (`links`).
  A character is placed by the capital of its realm; one without land says so.
- **Otherwise the gui file says what fills the text**, and only the name of a title, a province or
  a holding is a place: a chain of data functions that ends in a name call, whose object before
  that call the game's data types name (`datatypes.kind_of`). The name of the
  call alone is no rule: `GetLeasedProvince` gives a title and `GetLocation` a province, 3 of the
  36 place chains in the gui files. The name in the text then says which place, by every name the
  files give a title, its cultural names included. Searching the text for any title name instead
  also hit "Save", "Liege" and "Roman".
- **The widget does not hold the place.** Searching the memory of the text widgets of the holding
  view of London, and of every widget above them up to the window, two pointers far, found no
  title object, no title record and no title number outside the code of the game: the game works
  the name out when it draws.

**A name can stand on more than one county**, 509 of the 14954 real names on disk (3.4 percent),
such as Aba, Alba and Moldavia; then each is said with its tier, and nothing is chosen. Over the
harvest 163 of the 213 title names stood on one county, 21 on more, and 26 on none: a realm the
game names after its dynasty, "the Fatimid Sultanate", carries a name no file has.

Product side: nothing here loads a measuring tool.
"""
import collections
import json
import pathlib
import re
from typing import NamedTuple

from product.disk import datatypes, gamewords, mapdata, mapfiles, mapscripts
from product.engine import widgettree
from product.model import counties, numbering, records
from product.voice import wording

# A link names its object by number in its tooltip or in its click: a faith's tooltip names it by
# key, `TOOLTIP:FAITH,catholic`, and only its click by number, `ONCLICK:FAITH,14` (Harold,
# 13 December 2026).
LINK = re.compile('\x15(?:ONCLICK|TOOLTIP):(LANDED_TITLE|PROVINCE|CHARACTER|FAITH|RITE|CULTURE),(\\d+) ')
# A code of the game's markup: one that opens runs to a space, and \x15! closes the last one open.
CODE = re.compile('\x15(!|[^ !]* )')
BARONY_KINDS = ('Province', 'Holding')
PLACE_KINDS = ('Title', *BARONY_KINDS)
# What is said stands in the language file, `place_`, in the order a press of the key goes
# through it. What else than a county a county can border is said as `mapfiles.province_kinds`
# names it, `edge_` and the kind, where the game gives that province no name: how many provinces
# of a river it touches is nothing to a player, that it lies on one is. Impassable mountains are
# deserts and wastes too, the Eastern Sahara and the Siberian Wastes, and the game's own tooltip on
# one says "Impassable terrain" (`IMPASSIBLE_PROVINCE_TOOLTIP`). What a crossing in
# `adjacencies.csv` goes over is `crossing_` and its type there.
TUNING = json.loads(pathlib.Path(__file__).with_name('places.json').read_text(encoding='utf-8'))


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
    """How the language of the game writes a title with its tier, from its own templates: "$TIER|U$
    of $NAME$" in English puts the name last with a space before it, "$NAME$$TIER|U$" in Japanese
    and Chinese the name first with nothing after it, and Korean the name first with a space or
    its particle 의 after it, "$NAME$ $TIER|U$" and "$NAME$의 $TIER|U$" (read in all nine
    languages, 13 December 2026, 1.21.1.1). The two templates of one language put the name on the
    same side; one that did not would stop here."""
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
    """(kind, number, the words it is shown as) for every link in a raw text. The words run to the
    close of the link's own code, codes inside it taken out: the marriage window wraps the name in
    codes of its own, "\\x15TOOLTIP:CHARACTER,44355 \\x15L \\x15high Hereberht\\x15! \\x15high
    Cornwall\\x15!\\x15!\\x15!" (Harold, 13 December 2026). A link that shows no words is left out:
    the house list links its empty head to character 4294967295, none. A link inside another is the
    same object again, a character's tooltip inside its click, and is left out too, as is an object
    the text names a second time: a war goal names Scotland twice, a great project Stigand."""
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


def position(shown: str, bearing: str, kilometres: float, days: float | None) -> str:
    """Where a place lies from the capital: the direction (`mapdata.Map.bearing`), the straight
    line in kilometres, and the days of the median traveller along the fastest route
    (`mapdata.Map.apart`)."""
    direction = wording.say(f'direction_{bearing}')
    distance = wording.say('kilometres', count=int(round(kilometres, -1)))
    if days is None:
        return wording.say('place_no_route', place=shown, direction=direction, distance=distance)
    return wording.say('place_position', place=shown, direction=direction, distance=distance,
                       days=wording.say('days', count=round(days)))


def tier(key: str, words: dict[str, str]) -> str:
    """The word the game shows for the tier of a title, in its language: `kingdom` is Kingdom,
    Reino in Spanish."""
    return words[mapscripts.TIERS[key[0]]]


def titled(key: str, title: mapscripts.Title, words: dict[str, str]) -> str:
    """A title as the game names it: with its tier, "the Kingdom of England", or by its name alone
    where its file sets `definite_form`, "Holy Roman Empire", as the localisation shows that form
    (`TITLE_DEFINITE_FORM` is "$TITLE$"; 95 titles on 1.21.1.1).

    **The tier and the name are put together by the game's own template**, `TITLE_DEFINITIVE_NAME`,
    so a title sounds in the language of the game with its word order: "the $TIER|U$ of $NAME$" in
    English, "el $TIER|U$ de $NAME$" in Spanish, "$NAME$$TIER|U$" in Japanese (read in all nine
    languages, 13 December 2026, 1.21.1.1)."""
    if title.get('definite'):
        return title['name']
    return wording.fill(words['TITLE_DEFINITIVE_NAME'], {'TIER': tier(key, words), 'NAME': title['name']})


def de_jure(above: list[str]) -> str | None:
    """The de jure titles above a title, nearest first, each as `titled` names it: "de jure in
    the duchy of Essex, the kingdom of England, the empire of Britannia"."""
    return wording.say('place_de_jure', titles=', '.join(above)) if above else None


def realm(realms: dict[str, str] | None, county: str) -> str:
    """The realm that holds a county, "realm: the kingdom of England", or that it is not known
    where the counties of this build are not derived (`Places.realms`)."""
    return wording.say('place_no_realm') if realms is None else wording.say('place_realm', realm=realms[county])


def neighbours(names: list[str]) -> str:
    if not names:
        return wording.say('place_no_neighbours')
    return wording.say('place_neighbours', count=len(names), names=', '.join(sorted(names)))


class Places:
    """The map and every name on it, built once, asked per press."""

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
        self.realm_of: counties.Realms | None = None    # read at the first realm asked

    def water(self, number: int) -> str:
        """The name of a province that is no county - a sea, a river, a lake, impassable land - where
        the game gives one: none of a title, but a key the localisation names, `river_thames` is
        "River Thames"; else what it is, "the sea", or '' for ordinary land."""
        key, kind = self.world.keys.get(number, ''), self.world.kinds.get(number)
        if key in self.words:
            return self.words[key]
        return wording.say(f'edge_{kind}') if kind in mapfiles.KINDS else ''

    def edge(self, county: str) -> str | None:
        """What a county borders besides counties, each by its name where the game gives one,
        "borders River Thames"."""
        said: list[str] = []
        for number in sorted(self.world.shores.get(county, set())):
            word = self.water(number)
            if self.world.kinds.get(number) in mapfiles.KINDS and word not in said:
                said.append(word)
        return wording.say('place_edge', water=', '.join(said)) if said else None

    def across(self, county: str) -> str | None:
        """The counties a crossing joins this one to over water, each with what it crosses."""
        found = self.world.across.get(county, {})
        crossings = sorted(wording.say('place_crossing', place=self.world.name(other), water=wording.say(f'crossing_{how}'))
                           for other, how in found.items())
        return wording.say('place_across', crossings=', '.join(crossings)) if found else None

    def in_regions(self, county: str, keys: list[str]) -> str | None:
        """The regions of the game among these that hold the county, by their names in the game,
        narrowest first: "in Southern England, England, the British Isles"."""
        holding = sorted((key for key in keys if county in self.world.held(key)), key=lambda key: len(self.world.held(key)))
        names = list(dict.fromkeys(self.words[key] for key in holding))
        return wording.say('place_regions', regions=', '.join(names)) if names else None

    def rings(self, county: str) -> list[str]:
        """The rings of counties around this one beyond its neighbours, one sentence each."""
        out = []
        for steps in range(2, TUNING['rings'] + 1):
            ring = self.world.ring(county, steps)
            if ring:
                out.append(wording.say('place_ring', count=len(ring), ring=steps,
                                       names=', '.join(sorted(self.world.name(one) for one in ring))))
        return out

    def titles_named(self, text: str, kind: str) -> set[str]:
        """The titles whose name stands at the end of the text where the language puts it, by the
        longest name that does: "Earldom of Middle Seaxe" is c_middlesex by its English name, and
        "ミドルセックス伯爵領" by its Japanese one (`title_order`). A province and a holding are
        baronies. **The word for the tier beside the name says which tier**, where the
        localisation knows it (`tier_words`, read when the map is built): "Duchy of Moldavia" is the
        duchy and not the kingdom of that name, which the reader said first until 13 December 2026,
        heard on Harold. The tier word is the longest the rest of the text starts with, or ends
        with where the name comes first, whatever stands between, so "Ducado de Moldavia" is the
        duchy as much as "Duchy of Moldavia". **Where a language writes the name and its tier
        together**, as Japanese and Chinese do, a name at the start counts only before a tier word
        or alone: there no space says where the name ends."""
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

    def realms(self, keys: list[str]) -> dict[str, str] | None:
        """County -> the realm that holds it now, as the realm map of the game shows it: the title
        at the top of its de facto chain, "the kingdom of England", and the county itself for an
        independent count (`counties.Realms`). None where the counties of this build of the game
        are not derived."""
        if not keys:
            return {}
        if counties.layout() is None:
            return None
        if self.realm_of is None:
            self.realm_of = counties.Realms(self.pid)
        out: dict[str, str] = {}
        for county, top in self.realm_of.tops(keys).items():
            row = self.world.titles.get(top)
            # A title the game made in play has no file, and its name only the game knows.
            out[county] = titled(top, row, self.words) if row else top
        return out

    def home(self) -> str | None:
        """The county of the player's capital, as the game holds it now."""
        handle, _ = records.player(self.pid)
        return self.seat(handle)

    def seat(self, handle: int) -> str | None:
        capital = records.character(self.pid, handle).get('realm_capital')
        key = None if capital is None else numbering.key(self.pid, 'title', int(capital))
        return self.world.county_for(key) if key else None

    def named(self, raw: str, source: str | None, words: dict[str, str]) -> list[Named]:
        """Every place the line names, in order. A link names it exactly, a character too; else a
        name the gui file fills with a title, a province or a holding. A title without land, a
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
        """The provinces a tooltip of the game links to, each said by the sentence it stands in.
        On a character that is where the character is now: "Located in Middle Seaxe" (measured
        13 December 2026 on Harold: one province link in each of the five tooltips of the council,
        landed or not). Its titles and characters are left out, for there they are the titles it
        is heir to and its spouse, not where it is."""
        out: list[Named] = []
        for text in texts:
            for line in text.split('\n'):
                sentence = ' '.join(widgettree.strip_markup(line).split())
                out += [self.province(sentence, number) for kind, number, _ in links(line) if kind == 'PROVINCE']
        return out

    def lies(self, head: str, start: int | None, goal: int | None, at_home: bool) -> str:
        """Where a province lies from the province of the capital: in the county of the capital, or
        its direction, distance and days."""
        if start is None:
            return wording.say('place_no_home', place=head)
        if goal is None:
            return wording.say('place_no_land', place=head)
        if at_home:
            return wording.say('place_at_home', place=head)
        _, kilometres, days = self.world.apart(start, goal)
        return position(head, self.world.bearing(start, goal), kilometres, days)

    def told(self, raw: str, source: str | None, words: dict[str, str]) -> list[str]:
        """What the key says of the places a line names (`named`, `said`)."""
        return self.said(self.named(raw, source, words))

    def said(self, found: list[Named]) -> list[str]:
        """What the key says of these places, one sentence a press: per place where it lies from
        the capital, the realm that holds it now, its de jure titles, its land neighbours and the
        water it borders. A character is placed by its capital, which it says."""
        if not found:
            return []
        home = self.home()
        start = self.world.capital(home) if home else None
        realms = self.realms(sorted({county for named in found for county in named.counties if county}))
        out: list[str] = []
        for shown, standing, person, province in found:
            on_map = province in self.world.centres
            if not standing and on_map:         # a province in no county: the sea, impassable land
                out.append(self.lies(shown, start, province, False))
                continue
            if not standing:
                out.append(wording.say('place_no_seat' if person else 'place_no_land', place=shown))
                continue
            if '' in standing:
                out.append(wording.say('place_no_name', place=shown))
                continue
            for county, key in standing.items():
                head = shown
                if len(standing) > 1:
                    head = f'{head}, {tier(key, self.words)}'
                if person or (key and key != county and not key.startswith('b_')):
                    head = wording.say('place_capital', place=head, capital=self.world.name(county))
                out.append(self.lies(head, start, province if on_map else self.world.capital(county), county == home))
                if realms is None or county in realms:
                    out.append(realm(realms, county))
                row = self.world.titles[key or county]
                above = [titled(title, self.world.titles[title], self.words) for title in reversed(row.get('chain', []))]
                out += [said for said in (de_jure(above),
                                          self.in_regions(county, TUNING['player_regions']),
                                          self.in_regions(county, TUNING['game_regions'])) if said]
                out.append(neighbours([self.world.name(one) for one in self.world.neighbours.get(county, set())]))
                out += [said for said in (self.across(county), self.edge(county)) if said]
                out += self.rings(county)
        return out
