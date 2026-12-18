"""The property-management system's command-line client: `python inspections.py units` lists the building's units,
`python inspections.py list <unit>` a unit's inspection records and `python inspections.py show <record id>` one report
as JSON. Run it from the folder that holds the system's data, .inspections/records.bin."""

import json
import sys
import zlib
from pathlib import Path

DATA = Path(".inspections/records.bin")


def load(path=DATA):
    """The building: {"building": its name, "units": [{"unit", "tenant", "tenancy_start", "former_label"}],
    "reports": [every inspection report, as the system exports it]}."""
    return json.loads(zlib.decompress(Path(path).read_bytes()))


def units(data):
    rows = [["Unit", "Tenant", "Tenancy start", ""]]
    for unit in data["units"]:
        former = f"formerly {unit['former_label']}" if unit["former_label"] else ""
        rows.append([unit["unit"], unit["tenant"], unit["tenancy_start"], former])
    return f"{data['building']}: {len(data['units'])} units\n\n" + table(rows)


def records(data, label):
    found = [report for report in data["reports"] if report["unit"] == label]
    if not found:
        return f"No records are filed under unit {label}."
    rows = [["Record", "Type", "Date and time", "Inspector", "Status"]]
    for report in sorted(found, key=lambda report: report["date"]):
        rows.append([report["record_id"], report["type"], report["date"].replace("T", " "), report["inspector"],
                     report["status"]])
    count = f"{len(found)} record" + ("s" if len(found) > 1 else "")
    return f"Unit {label}: {count}, oldest first\n\n" + table(rows)


def table(rows):
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]
    return "\n".join("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows)


def main(arguments):
    data = load()
    if arguments == ["units"]:
        print(units(data))
    elif len(arguments) == 2 and arguments[0] == "list":
        print(records(data, arguments[1].strip().upper()))
    elif len(arguments) == 2 and arguments[0] == "show":
        found = [report for report in data["reports"] if report["record_id"] == arguments[1].strip().upper()]
        if not found:
            sys.exit(f"There is no record {arguments[1]}.")
        print(json.dumps(found[0], indent=2, ensure_ascii=False))
    else:
        sys.exit("usage: python inspections.py units | list <unit> | show <record id>")


if __name__ == "__main__":
    main(sys.argv[1:])
