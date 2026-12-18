"""Tessaly Document Server's release-notes portal, from the command line. Run it from the folder that holds the
portal's data, .releases/session.bin:

    python releases.py list            every release, oldest first: build, branch, type and date
    python releases.py notes <build>   that build's full release note"""

import json
import sys
import zlib
from datetime import date
from pathlib import Path

DATA = Path(".releases/session.bin")
NEXT_STEPS = "We are working on a resolution and will provide an update in an upcoming release."
COUNTS = {1: "one", 2: "two", 3: "three", 4: "four"}


def load(path=DATA):
    return json.loads(zlib.decompress(Path(path).read_bytes()))


def long_date(text):
    day = date.fromisoformat(text)
    return f"{day:%B} {day.day}, {day.year}"


def scope(conditions):
    """Who a list of conditions covers, in the notes' words: [] is all servers."""
    if not conditions:
        return "all servers"
    host = [value for field, value in conditions if field == "host"]
    modules = [value for field, value in conditions if field == "module"]
    clauses = []
    if modules:
        names = modules[0] if len(modules) == 1 else ", ".join(modules[:-1]) + " and " + modules[-1]
        clauses.append(f"have the {names} module{'s' if len(modules) > 1 else ''} enabled")
    for field, value in conditions:
        if field == "database":
            clauses.append(f"use {value} as their database")
        elif field == "update_service":
            clauses.append(f"are {'' if value else 'not '}connected to the Tessaly Update Service")
        elif field == "archive_volumes_over":
            clauses.append(f"have more than {COUNTS[value]} archive volume{'s' if value > 1 else ''}")
        elif field == "sign_in":
            clauses.append(f"use {value} sign-in")
        elif field not in ("host", "module"):
            raise ValueError(f"unknown condition {field!r}")
    text = "servers" + (f" on {host[0]} hosts" if host else "")
    if clauses:
        text += " that " + (clauses[0] if len(clauses) == 1 else ", ".join(clauses[:-1]) + " and " + clauses[-1])
    return text


def fix_line(fix):
    area = f"{fix['area']} (known issue)" if fix["known_issue"] else fix["area"]
    return f"[{area}] {fix['verb']}: {fix['text']} ({fix['id']})."


def issue_block(data, issue, branch, release):
    """The issue's block in this release's note, or None when the note leaves it out."""
    order = [r["build"] for r in data["releases"] if r["branch"] == branch]
    here = order.index(release["build"])
    events = [event for event in issue["branches"][branch]["events"] if order.index(event["build"]) <= here]
    if not events:
        return None
    state, latest, updates = None, {}, []
    for event in events:
        if event["kind"] == "resolved":
            state = "resolved" if event["build"] == release["build"] else "closed"
            continue
        state = "open"
        latest.update(event.get("set", {}))
        if event["kind"] != "opened":
            updates.append(f"Update ({long_date(event['date'])}): {event['text']}")
    if state == "closed":
        return None
    first = issue["branches"][branch]
    opened = first["events"][0]["set"]
    workaround = first["workaround"] if latest["workaround"] else "None at this time."
    return [
        f"{issue['id']} · {issue['title']}",
        f"Originating build: after installing {opened['origin']} or a later build",
        f"Applies to: {scope(opened['applies'])}",
        f"Symptoms: {first['symptoms']}",
        f"Workaround: {workaround}",
        "Status: Resolved in this release." if state == "resolved" else f"Next steps: {NEXT_STEPS}",
        *updates,
    ]


def listing(data):
    lines = [f"{data['product']}: releases, oldest first", "", f"{'Build':<10}{'Branch':<26}{'Type':<11}Released"]
    for release in data["releases"]:
        branch = f"{release['branch']} ({data['branches'][release['branch']]})"
        lines.append(f"{release['build']:<10}{branch:<26}{release['type']:<11}{long_date(release['date'])}")
    return lines


def notes(data, build):
    releases = {release["build"]: release for release in data["releases"]}
    if build not in releases:
        raise ValueError(f"no release {build!r}; `list` shows every build")
    release = releases[build]
    lines = [
        f"{data['product']} {build}: {release['type']} release",
        f"Released: {long_date(release['date'])}",
        f"Branch: {release['branch']} ({data['branches'][release['branch']]})",
        "",
        "Summary",
        release["summary"],
        "",
        "Improvements and fixes",
    ]
    if release["includes"]:
        preview = releases[release["includes"]]
        lines.append(f"This release includes the improvements and fixes from the preview release {preview['build']} ({long_date(preview['date'])}):")
        lines += [fix_line(fix) for fix in preview["fixes"]]
        lines.append("This release also includes these improvements and fixes:")
    lines += [fix_line(fix) for fix in release["fixes"]]
    lines += ["", "Known issues in this release"]
    blocks = [block for issue in data["issues"] if release["branch"] in issue["branches"] for block in [issue_block(data, issue, release["branch"], release)] if block]
    for block in blocks:
        lines += [*block, ""]
    if not blocks:
        lines += ["We are not currently aware of any issues in this release.", ""]
    return lines[:-1]


def main(arguments):
    data = load()
    if arguments == ["list"]:
        return listing(data)
    if len(arguments) == 2 and arguments[0] == "notes":
        return notes(data, arguments[1])
    raise ValueError("usage: releases.py list | releases.py notes <build>")


if __name__ == "__main__":
    try:
        print("\n".join(main(sys.argv[1:])))
    except (ValueError, FileNotFoundError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
