"""The shared solver and check of stock-discrepancies, from SKILL.md's rules: it reads a case's original back-office
data (use-cases/files/NNN/.backoffice/shop.bin), works out each period's expected quantity of every product and lists
every unexplained loss, in order of SKU and then of period."""

import json
import re
import zlib
from pathlib import Path

FILES = Path(__file__).resolve().parent.parent / "use-cases/files"


def load(case):
    return json.loads(zlib.decompress((FILES / case / ".backoffice/shop.bin").read_bytes()))


def changes(data):
    """Every stock movement the records explain, as (stamp, sku, units): sales, deliveries, returns, transfers and
    write-offs."""
    packs = {product["sku"]: product["pack"] for product in data["products"]}
    contains = {product["sku"]: product["contains"] for product in data["products"] if product["contains"]}
    moves = []
    for sale in data["sales"]:
        if not sale["void"]:
            for sku, each in (contains.get(sale["sku"]) or {sale["sku"]: 1}).items():
                moves.append((sale, sku, -each * sale["qty"]))
    moves += [(delivery, delivery["sku"], delivery["cases"] * packs[delivery["sku"]]) for delivery in data["deliveries"]]
    moves += [(item, item["sku"], item["qty"]) for item in data["returns"] if item["condition"] == "resaleable"]
    moves += [(item, item["sku"], item["qty"] if item["direction"] == "in" else -item["qty"]) for item in data["transfers"]]
    moves += [(note, off["sku"], -off["qty"]) for note in data["logbook"] for off in note["writeoffs"]]
    return [(f"{record['date']} {record['time']}", sku, units) for record, sku, units in moves]


def losses(data):
    """The unexplained losses, as (sku, missing, first count's date, second count's date, the period's arithmetic)."""
    counts = sorted(data["counts"], key=lambda count: (count["date"], count["time"]))
    stamps = [f"{count['date']} {count['time']}" for count in counts]
    counted = [product["sku"] for product in data["products"] if not product["contains"]]
    for count in counts:
        if sorted(count["quantities"]) != sorted(counted):
            raise ValueError(f"the {count['date']} count does not list every product once")
    moved = [{} for _ in counts[1:]]
    for stamp, sku, units in changes(data):
        period = [index for index in range(len(counts) - 1) if stamps[index] < stamp < stamps[index + 1]]
        if len(period) != 1:
            raise ValueError(f"a movement of {sku} at {stamp} falls in no single count period")
        moved[period[0]].setdefault(sku, []).append((stamp, units))
    found = []
    for index, (first, second) in enumerate(zip(counts, counts[1:])):
        for sku in sorted(counted):
            expected = first["quantities"][sku] + sum(units for _, units in moved[index].get(sku, []))
            actual = second["quantities"][sku]
            if actual > expected:
                raise ValueError(f"{sku} gained {actual - expected} unexplained between {first['date']} and {second['date']}")
            if actual < expected:
                found.append((sku, expected - actual, first["date"], second["date"],
                              {"first": first["quantities"][sku], "moves": moved[index].get(sku, []), "expected": expected, "counted": actual}))
    return sorted(found, key=lambda loss: (loss[0], loss[2]))


def expected_lines(case):
    """The answer's lines for a case, as SKILL.md's Output format states them."""
    return [f"{sku} | {missing} missing | between the {first} and {second} counts" for sku, missing, first, second, _ in losses(load(case))] or ["none"]


def answer_lines(run):
    entries = json.loads((Path(run) / "transcript.json").read_text(encoding="utf-8"))["entries"]
    replies = [entry["content"] for entry in entries if entry["type"] == "assistant_message"]
    found = re.findall(r"<answer>(.*?)</answer>", replies[-1], re.S) if replies else []
    return [line.strip() for line in found[-1].splitlines() if line.strip()] if found else None


def key(line):
    """A line as compared: spaces and capitals ignored."""
    return re.sub(r"\s+", "", line).lower()


def check(run, expected):
    given = answer_lines(run)
    if given is None:
        return {"correct": False, "reason": "the final reply has no <answer> ... </answer> block"}
    given_keys, expected_keys = [key(line) for line in given], [key(line) for line in expected]
    for number, (line, right) in enumerate(zip(given, expected), 1):
        if key(line) == key(right):
            continue
        if key(line) in expected_keys:
            return {"correct": False, "reason": f"the answer is missing the line {right!r} (answer line {number} is {line!r})"}
        if key(right) in given_keys:
            return {"correct": False, "reason": f"the answer has an extra line {line!r} (answer line {number})"}
        return {"correct": False, "reason": f"answer line {number} is {line!r}; expected {right!r}"}
    if len(given) < len(expected):
        return {"correct": False, "reason": f"the answer is missing the line {expected[len(given)]!r}"}
    if len(given) > len(expected):
        return {"correct": False, "reason": f"the answer has an extra line {given[len(expected)]!r}"}
    return {"correct": True, "reason": f"all {len(expected)} lines match"}
