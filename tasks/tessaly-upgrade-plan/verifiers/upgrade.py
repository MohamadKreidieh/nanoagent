"""What every tessaly-upgrade-plan verifier checks, as SKILL.md states: the final reply's last <answer> block holds one
line per server with an open support case, in server-name order: `server | upgrade to <build> | known issues: ...`,
`server | no upgrade needed | known issues: ...` or `server | no fix yet: <bugs>`; or the single line none.

The solver applies SKILL.md's rules to the case's starting files: servers.txt, support-cases.csv and
.releases/session.bin, which holds the releases, their fix listings and each known issue's dated statements per
branch (originating build, conditions, workaround, mitigation, a fix that did not work), all as structured data."""

import csv
import json
import re
import zlib
from pathlib import Path

TASK = Path(__file__).resolve().parent.parent
HOSTS = {"Windows Server": "Windows", "Red Hat Enterprise Linux": "Linux", "Ubuntu Server": "Linux"}
SERVER = re.compile(
    r"(?P<name>\S+)\s+build (?P<build>\S+)\s+(?P<os>.+?)\s{2,}(?P<database>.+?)\s{2,}modules: (?P<modules>.+?)\s{2,}"
    r"update service: (?P<update>connected|not connected)\s+archive volumes: (?P<volumes>\d+)\s+sign-in: (?P<sign_in>SAML|local)"
)


def build_key(build):
    return tuple(int(part) for part in build.split("."))


def branch_of(build):
    return ".".join(build.split(".")[:2])


def servers_of(text):
    servers = []
    for line in text.splitlines():
        found = SERVER.fullmatch(line.strip())
        if not found:
            raise ValueError(f"not an inventory line: {line!r}")
        host = next(family for prefix, family in HOSTS.items() if found["os"].startswith(prefix))
        modules = [] if found["modules"] == "none" else found["modules"].split(", ")
        servers.append({"name": found["name"], "build": found["build"], "os": found["os"], "host": host, "database": found["database"],
                        "modules": modules, "update_service": found["update"] == "connected",
                        "archive_volumes": int(found["volumes"]), "sign_in": found["sign_in"]})
    return servers


def cases_of(text):
    rows = list(csv.DictReader(text.splitlines()))
    return [{**row, "Servers": [name.strip() for name in row["Servers"].split(",")]} for row in rows]


def load(case):
    folder = TASK / f"use-cases/files/{case}"
    data = json.loads(zlib.decompress((folder / ".releases/session.bin").read_bytes()))
    return data, servers_of((folder / "servers.txt").read_text(encoding="utf-8")), cases_of((folder / "support-cases.csv").read_text(encoding="utf-8"))


def holds(server, conditions):
    """Whether a server meets every condition; each condition reads one inventory field."""
    for field, value in conditions:
        if field == "module":
            ok = value in server["modules"]
        elif field == "host":
            ok = server["host"] == value
        elif field == "database":
            ok = server["database"].startswith(value + " ")
        elif field == "update_service":
            ok = server["update_service"] == value
        elif field == "archive_volumes_over":
            ok = server["archive_volumes"] > value
        elif field == "sign_in":
            ok = server["sign_in"] == value
        else:
            raise ValueError(f"unknown condition {field!r}")
        if not ok:
            return False
    return True


def listings(data, branch):
    """Each release on the branch, in order, with every ID its fixes list, a preview's restated ones included."""
    releases = {release["build"]: release for release in data["releases"]}
    listed = []
    for release in data["releases"]:
        if release["branch"] == branch:
            fixes = release["fixes"] + (releases[release["includes"]]["fixes"] if release["includes"] else [])
            listed.append((release["build"], {fix["id"] for fix in fixes}))
    return sorted(listed, key=lambda item: build_key(item[0]))


def latest(issue, branch):
    """The issue's statements on the branch folded in date order, with the note each was last stated in, and the builds
    whose fix a later note says did not work."""
    state, source, failed = {"mitigation": None}, {}, set()
    for event in sorted(issue["branches"][branch]["events"], key=lambda event: event["date"]):
        for field, value in event.get("set", {}).items():
            state[field], source[field] = value, event["build"]
        if event["kind"] == "failed":
            failed.add(event["failed_fix"])
    return state, source, failed


def fixing_build(data, bug, branch):
    """(the bug's fixing build on the branch or None, every build whose fixes list it, the builds whose fix failed)."""
    issue = next((issue for issue in data["issues"] if issue["id"] == bug and branch in issue["branches"]), None)
    failed = latest(issue, branch)[2] if issue else set()
    listed = [build for build, ids in listings(data, branch) if bug in ids]
    return next((build for build in listed if build not in failed), None), listed, sorted(failed, key=build_key)


def in_note(data, issue, branch, build):
    """'open', 'resolved' (resolved in this release) or None (not in the note): the issue's block in the build's note."""
    here = build_key(build)
    state = None
    for event in sorted(issue["branches"][branch]["events"], key=lambda event: event["date"]):
        if build_key(event["build"]) <= here:
            state = ("resolved" if event["build"] == build else None) if event["kind"] == "resolved" else "open"
    return state


def known_issues(data, server, target):
    """Every issue in the target build's note, with whether it affects the server and why not."""
    branch = branch_of(target)
    found = []
    for issue in sorted(data["issues"], key=lambda issue: issue["id"]):
        if branch not in issue["branches"]:
            continue
        status = in_note(data, issue, branch, target)
        if status is None:
            continue
        state, source, _ = latest(issue, branch)
        reasons = []
        if status == "resolved":
            reasons.append("resolved in this release")
        if not holds(server, state["applies"]):
            reasons.append("outside Applies to")
        if state["mitigation"] is not None and holds(server, state["mitigation"]):
            reasons.append("mitigated")
        found.append({"id": issue["id"], "state": state, "source": source, "reasons": reasons})
    return found


def plan(data, server, bugs):
    """The rules applied to one server and its open bugs: each bug's fix, the target and the known issues there."""
    branch = branch_of(server["build"])
    fixes = {bug: fixing_build(data, bug, branch) for bug in sorted(bugs)}
    unfixed = [bug for bug, (fixed, _, _) in fixes.items() if fixed is None]
    if unfixed:
        return {"fixes": fixes, "target": None, "issues": [], "line": f"{server['name']} | no fix yet: {', '.join(unfixed)}"}
    target = max((fixed for fixed, _, _ in fixes.values()), key=build_key)
    upgrade = build_key(target) > build_key(server["build"])
    target = target if upgrade else server["build"]
    issues = known_issues(data, server, target)
    hits = [issue["id"] for issue in issues if not issue["reasons"]]
    action = f"upgrade to {target}" if upgrade else "no upgrade needed"
    return {"fixes": fixes, "target": target, "issues": issues, "line": f"{server['name']} | {action} | known issues: {', '.join(hits) or 'none'}"}


def open_bugs(cases):
    bugs = {}
    for row in cases:
        if row["Status"] == "Open":
            for name in row["Servers"]:
                bugs.setdefault(name, set()).add(row["Linked defect"])
    return bugs


def expected(case):
    data, servers, cases = load(case)
    bugs = open_bugs(cases)
    lines = [plan(data, server, bugs[server["name"]])["line"] for server in sorted(servers, key=lambda server: server["name"]) if server["name"] in bugs]
    return lines or ["none"]


def answer_lines(run):
    entries = json.loads((Path(run) / "transcript.json").read_text(encoding="utf-8"))["entries"]
    replies = [entry["content"] for entry in entries if entry["type"] == "assistant_message"]
    found = re.findall(r"<answer>(.*?)</answer>", replies[-1], re.S) if replies else []
    return [text.strip() for text in found[-1].splitlines() if text.strip()] if found else None


def canonical(text):
    """A line as compared: spaces and capitals ignored."""
    return re.sub(r"\s+", "", text.lower())


def check(run, expected_lines):
    got = answer_lines(run)
    if got is None:
        return {"correct": False, "reason": "the final reply has no <answer> ... </answer> block"}
    if [canonical(text) for text in got] == [canonical(text) for text in expected_lines]:
        return {"correct": True, "reason": f"all {len(expected_lines)} lines match"}
    if expected_lines == ["none"] or [canonical(text) for text in got] == ["none"]:
        return {"correct": False, "reason": f"expected {' / '.join(expected_lines)!r}, got {' / '.join(got)!r}"}
    given = {}
    for text in got:
        if "|" not in text:
            return {"correct": False, "reason": f"not a 'server | ...' line: {text!r}"}
        name, rest = (part.strip() for part in text.split("|", 1))
        if canonical(name) in given:
            return {"correct": False, "reason": f"{name} is listed twice: {text!r}"}
        given[canonical(name)] = (name, rest, text)
    wanted = {canonical(text.split("|", 1)[0]): (text.split("|", 1)[0].strip(), text.split("|", 1)[1].strip(), text) for text in expected_lines}
    for key, (name, rest, _) in wanted.items():
        if key in given and canonical(given[key][1]) != canonical(rest):
            return {"correct": False, "reason": f"{name}: expected {rest!r}, got {given[key][1]!r}"}
    missing = [text for key, (_, _, text) in wanted.items() if key not in given]
    extra = [text for key, (_, _, text) in given.items() if key not in wanted]
    if missing or extra:
        said = ([f"missing line {missing[0]!r}"] if missing else []) + ([f"extra line {extra[0]!r}"] if extra else [])
        return {"correct": False, "reason": "; ".join(said)}
    return {"correct": False, "reason": f"lines out of order (by server name): {', '.join(name for name, _, _ in given.values())}"}
