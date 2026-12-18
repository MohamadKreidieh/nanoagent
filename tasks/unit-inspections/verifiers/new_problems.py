"""What every unit-inspections verifier computes and checks, as SKILL.md states. The answer comes from the case's
original .inspections/records.bin by the skill's rules: only final reports count; the baseline is the latest move-in on
or after the tenancy start; the current state is the latest report of another type after it; a new problem is an item
failing now that did not fail at the baseline; units are matched by their current and former labels. The reply's last
<answer> block must hold one line per unit, in order of label, each exactly as EXPECTED once the fixed words' spaces
and capitals are set aside."""

import importlib.util
import json
import re
from pathlib import Path

TASK = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("inspections",
                                              TASK / "skill/new-inspection-problems/tools/inspections.py")
inspections = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspections)

NONE, NOT, NEW = "no new problems", "not inspected", "new problems:"


def unit_state(data, unit):
    """(baseline, current state or None, new problems as "Room / Item" in checklist order) for one unit."""
    labels = {unit["unit"], unit["former_label"]} - {None}
    final = [report for report in data["reports"] if report["unit"] in labels and report["status"] == "final"]
    move_ins = [report for report in final
                if report["type"] == "move_in" and report["date"][:10] >= unit["tenancy_start"]]
    baseline = max(move_ins, key=lambda report: report["date"])
    later = [report for report in final if report["type"] != "move_in" and report["date"] > baseline["date"]]
    if not later:
        return baseline, None, []
    current = max(later, key=lambda report: report["date"])
    failing = {(item["room"], item["item"]) for item in baseline["items"] if item["result"] == "fail"}
    found = [f"{item['room']} / {item['item']}" for item in current["items"]
             if item["result"] == "fail" and (item["room"], item["item"]) not in failing]
    return baseline, current, found


def expected_lines(case):
    data = inspections.load(TASK / f"use-cases/files/{case}/.inspections/records.bin")
    lines = []
    for unit in sorted(data["units"], key=lambda unit: unit["unit"]):
        _, current, found = unit_state(data, unit)
        status = NOT if current is None else f"{NEW} {'; '.join(found)}" if found else NONE
        lines.append(f"{unit['unit']} | {status}")
    return lines


def squeeze(text):
    return re.sub(r"\s+", "", text).lower()


def parse(line):
    """(unit label, status: NONE, NOT or a tuple of "Room / Item") of one answer line, or None if it is malformed."""
    parts = line.split("|")
    if len(parts) != 2:
        return None
    label, rest = parts[0].strip(), parts[1].strip()
    for fixed in (NONE, NOT):
        if squeeze(rest) == squeeze(fixed):
            return label, fixed
    head = re.match(r"new\s*problems\s*:", rest, re.I)
    if not head:
        return None
    items = []
    for entry in rest[head.end():].split(";"):
        pieces = entry.split("/")
        if len(pieces) != 2 or not all(piece.strip() for piece in pieces):
            return None
        items.append(f"{pieces[0].strip()} / {pieces[1].strip()}")
    return label, tuple(items)


def show(status):
    return status if isinstance(status, str) else f"{NEW} {'; '.join(status)}"


def check_answer(run, expected):
    lines = answer_lines(run)
    if lines is None:
        return {"correct": False, "reason": "the final reply has no <answer> ... </answer> block"}
    want = [parse(line) for line in expected]
    got = []
    for line in lines:
        parsed = parse(line)
        if parsed is None:
            return {"correct": False, "reason": f"the line {line!r} is not 'unit | status' as the output format states"}
        got.append(parsed)
    wanted = {label: status for label, status in want}
    seen = set()
    for (label, status), line in zip(got, lines):
        if label not in wanted:
            return {"correct": False, "reason": f"extra line for unit {label}, which is not in the building: {line!r}"}
        if label in seen:
            return {"correct": False, "reason": f"unit {label} has more than one line: {line!r}"}
        seen.add(label)
        if status != wanted[label]:
            return {"correct": False,
                    "reason": f"unit {label}: the answer says {line!r}; expected {label} | {show(wanted[label])}"}
    for label, _ in want:
        if label not in seen:
            return {"correct": False, "reason": f"the line for unit {label} is missing"}
    for number, ((label, _), (wanted_label, _)) in enumerate(zip(got, want), start=1):
        if label != wanted_label:
            return {"correct": False,
                    "reason": f"the lines are not in order of unit label: line {number} is unit {label}, "
                              f"not {wanted_label}"}
    return {"correct": True, "reason": f"all {len(want)} units' lines are right"}


def answer_lines(run):
    entries = json.loads((Path(run) / "transcript.json").read_text(encoding="utf-8"))["entries"]
    replies = [entry["content"] for entry in entries if entry["type"] == "assistant_message"]
    blocks = re.findall(r"<answer>(.*?)</answer>", replies[-1], re.S) if replies else []
    return [line.strip() for line in blocks[-1].splitlines() if line.strip()] if blocks else None
