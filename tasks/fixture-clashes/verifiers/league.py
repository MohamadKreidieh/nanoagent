"""The rules of the fixture-clashes skill, applied to a case's original .league/site.bin, and the check of an answer.

site.bin is zlib-compressed JSON: {"league", "divisions": {name: "adult" | "U16" | "U14"}, "clubs": {team: club},
"grounds": [{"name", "pitches", "address"}], "drive": [[ground, ground, minutes]], "referees": [{"name", "club",
"contact"}], "versions": [{"number", "published", "note", "fixtures": [{"match", "date", "ko", "division", "home",
"away", "ground", "pitch", "referee", "status"}]}]}."""

import json
import re
import zlib
from itertools import combinations
from pathlib import Path

KINDS = ("pitch", "referee", "conflict")


def load(path):
    return json.loads(zlib.decompress(Path(path).read_bytes()))


def start(fixture):
    hours, minutes = fixture["ko"].split(":")
    return int(hours) * 60 + int(minutes)


def end(site, fixture):
    return start(fixture) + (120 if site["divisions"][fixture["division"]] == "adult" else 90)


def driving(site, one, other):
    if one == other:
        return 0
    return next(minutes for a, b, minutes in site["drive"] if {a, b} == {one, other})


def too_close(site, one, other):
    """Rule 4: the later of two matches kicks off before the earlier ends plus the drive between their grounds."""
    first, second = sorted((one, other), key=start)
    return start(second) < end(site, first) + driving(site, first["ground"], second["ground"])


def clashes(site, fixtures):
    """Every clash among the scheduled fixtures: (date, kind, pitch or referee, match numbers)."""
    scheduled = [fixture for fixture in fixtures if fixture["status"] == ""]
    found = set()
    for one, other in combinations(scheduled, 2):
        if one["date"] != other["date"]:
            continue
        pair = tuple(sorted((one["match"], other["match"])))
        if (one["ground"], one["pitch"]) == (other["ground"], other["pitch"]) and start(one) < end(site, other) and start(other) < end(site, one):
            found.add((one["date"], "pitch", f"{one['ground']} pitch {one['pitch']}", pair))
        if one["referee"] == other["referee"] and too_close(site, one, other):
            found.add((one["date"], "referee", one["referee"], pair))
    clubs = {referee["name"]: referee["club"] for referee in site["referees"] if referee["club"]}
    for fixture in scheduled:
        club = clubs.get(fixture["referee"])
        if club is None:
            continue
        own = [other for other in scheduled if other["date"] == fixture["date"] and club in (site["clubs"][other["home"]], site["clubs"][other["away"]])]
        if any(other is fixture or too_close(site, fixture, other) for other in own):
            found.add((fixture["date"], "conflict", fixture["referee"], (fixture["match"],)))
    return found


def answer(path):
    return lines_of(load(path))


def lines_of(site):
    """The answer's lines: every clash of the latest version, with the version from which it held in every later one."""
    each = [clashes(site, version["fixtures"]) for version in site["versions"]]
    lines = []
    for clash in sorted(each[-1], key=lambda clash: (clash[0], KINDS.index(clash[1]), clash[2], clash[3])):
        since = len(each)
        while since > 1 and clash in each[since - 2]:
            since -= 1
        date, kind, name, matches = clash
        lines.append(f"{kind} | {name} | {date} | {', '.join(matches)} | since v{site['versions'][since - 1]['number']}")
    return lines or ["none"]


def answer_lines(run):
    entries = json.loads((Path(run) / "transcript.json").read_text(encoding="utf-8"))["entries"]
    replies = [entry["content"] for entry in entries if entry["type"] == "assistant_message"]
    found = re.findall(r"<answer>(.*?)</answer>", replies[-1], re.S) if replies else []
    return [line.strip() for line in found[-1].splitlines() if line.strip()] if found else None


def key(line):
    """A line as compared: spaces and capitals ignored."""
    return re.sub(r"\s+", "", line).lower()


def check_answer(run, expected):
    lines = answer_lines(run)
    if lines is None:
        return {"correct": False, "reason": "the final reply has no <answer> ... </answer> block"}
    wanted = [key(line) for line in expected]
    for index in range(max(len(lines), len(expected))):
        if index >= len(lines):
            return {"correct": False, "reason": f"missing line {index + 1}: expected {expected[index]!r}"}
        if index >= len(expected):
            return {"correct": False, "reason": f"extra line {index + 1}: {lines[index]!r}"}
        if key(lines[index]) != wanted[index]:
            missing = "" if wanted[index] in map(key, lines) else f"; {expected[index]!r} is missing from the answer"
            return {"correct": False, "reason": f"line {index + 1} is {lines[index]!r}, expected {expected[index]!r}{missing}"}
    return {"correct": True, "reason": f"all {len(expected)} lines are right"}
