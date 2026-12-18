"""The league's admin site, from the command line. Run it from the folder that holds the site's data, .league/site.bin:

    python fixtures.py versions          every published version of the fixture list, oldest first, with its note
    python fixtures.py show <version>    that version's full fixture list
    python fixtures.py referees          every referee, their club and contact
    python fixtures.py grounds           the grounds, their pitches and the driving times between them"""

import json
import sys
import zlib
from datetime import date, datetime
from pathlib import Path

SITE = Path(".league/site.bin")
COLUMNS = (("KO", 7), ("Match", 7), ("Division", 16), ("Home", 27), ("Away", 27), ("Ground", 20), ("Pitch", 7), ("Referee", 15), ("Status", 0))


def long_date(text):
    day = date.fromisoformat(text)
    return f"{day:%A} {day.day} {day:%B %Y}"


def published(text):
    moment = datetime.fromisoformat(text)
    return f"{long_date(moment.date().isoformat())} at {moment:%H:%M}"


def row(cells):
    return "".join(str(cell).ljust(width) for cell, (_, width) in zip(cells, COLUMNS)).rstrip()


def versions(site):
    lines = []
    for version in site["versions"]:
        lines += [f"Version {version['number']}, published {published(version['published'])}", f"  {version['note']}", ""]
    return lines[:-1]


def show(site, number):
    version = next((version for version in site["versions"] if str(version["number"]) == number), None)
    if version is None:
        sys.exit(f"no version {number!r}; the versions are 1 to {len(site['versions'])}")
    lines = [f"{site['league']}: fixtures, version {version['number']}, published {published(version['published'])}"]
    order = sorted(version["fixtures"], key=lambda fixture: (fixture["date"], fixture["ko"], fixture["ground"], fixture["pitch"], fixture["match"]))
    for day in sorted({fixture["date"] for fixture in order}):
        lines += ["", long_date(day), row(name for name, _ in COLUMNS)]
        for fixture in (fixture for fixture in order if fixture["date"] == day):
            fields = ("ko", "match", "division", "home", "away", "ground", "pitch", "referee", "status")
            lines.append(row(fixture[field] for field in fields))
    return lines


def referees(site):
    lines = ["Referee         Club                    Contact"]
    for referee in site["referees"]:
        lines.append(f"{referee['name']:<16}{referee['club'] or '-':<24}{referee['contact']}")
    return lines


def grounds(site):
    lines = ["Ground              Pitches  Address"]
    lines += [f"{ground['name']:<20}{ground['pitches']:<9}{ground['address']}" for ground in site["grounds"]]
    lines += ["", "Driving times between grounds, in minutes"]
    lines += [f"{one:<20}{other:<20}{minutes}" for one, other, minutes in site["drive"]]
    return lines


def main(arguments):
    site = json.loads(zlib.decompress(SITE.read_bytes()))
    if arguments == ["versions"]:
        lines = versions(site)
    elif len(arguments) == 2 and arguments[0] == "show":
        lines = show(site, arguments[1].lstrip("vV"))
    elif arguments == ["referees"]:
        lines = referees(site)
    elif arguments == ["grounds"]:
        lines = grounds(site)
    else:
        sys.exit("usage: python fixtures.py versions | show <version> | referees | grounds")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1:])
