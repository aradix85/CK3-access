"""Prints per database of the game's files how many keys it holds, how many of them the localisation
names, and from how many files.

Usage:  python -m tools.ck3.databasecounts
"""
from product.disk import database, gamewords


def main() -> None:
    localization = gamewords.localization()
    print(f"{'database'!s:<12} {'keys'!s:>6} {'named'!s:>6} {'files'!s:>6}")
    for kind, branch in database.PLACES.items():
        print(f'{kind:<12} {len(database.entries(kind)):6d} {len(database.named(kind, localization)):6d} '
              f'{len(database.files(branch)):6d}')


if __name__ == '__main__':
    main()
