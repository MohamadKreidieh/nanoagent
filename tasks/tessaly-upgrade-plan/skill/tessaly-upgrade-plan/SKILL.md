---
name: tessaly-upgrade-plan
description: Plan Tessaly Document Server upgrades from open support cases, with the earliest build that fixes each server's bugs, and the known issues that will affect it on that build.
---

# Tessaly upgrade plan

The IT administrator runs Tessaly Document Server on the company's servers and has reported bugs to Tessaly. For each server with open support cases, they want the earliest build that fixes all of that server's bugs, and the known issues that will affect the server on that build.

## The inventory and the support cases

The administrator's inventory is `servers.txt` in your workspace, one line per server: its name, installed build, host operating system, database, enabled modules, whether it is connected to the Tessaly Update Service, its number of archive volumes and its sign-in method (SAML or local).

The support cases are `support-cases.csv` in your workspace, the administrator's export from Tessaly's support portal: each case's number, the date it was opened, its status (Open or Closed), a summary, the Tessaly bug ID it is linked to and the servers it was seen on.

## The release notes

Tessaly's release-notes portal is the program `tools/releases.py` in this skill's folder (the folder this SKILL.md is in). Run it with `python` from your workspace, the folder that holds the portal's data in `.releases`. Never open, read, copy or edit anything in `.releases` yourself.

- `python <skill folder>/tools/releases.py list` lists every release, oldest first: its build, branch, type (preview or security) and date.
- `python <skill folder>/tools/releases.py notes <build>` prints that build's full release note.

Tessaly has two branches: 6.2, the current branch, with a preview release and a security release each month, and 5.4, the long-term support branch, with a security release each month. A server's branch is the first two numbers of its build.

## The rules

1. **A server's bugs** are the linked defects of the open support cases that list it.
2. **A bug's fixing build** on a branch is the earliest release on that branch whose fixes list the bug's ID.
   - A preview counts.
   - A security release that restates the preview's fixes doesn't move the fix later.
   - A release does not fix a bug if a later note says its fix did not resolve the issue. The bug is then fixed by the next release whose fixes list it again, if any.
   - Only the server's own branch counts.
3. **The target build** for a server is the earliest release on its branch that fixes all its bugs: the latest of their fixing builds.
   - If that build is not later than the server's current build, the server needs no upgrade, and the target is its current build.
   - If any of its bugs has no fixing build on its branch, the server has no fix yet for those bugs.
4. **A known issue affects a server at its target build** when all of these hold:
   - the target build's note lists the issue as a known issue, and does not mark it `Resolved in this release`;
   - the server matches the issue's "Applies to" conditions, as last stated in the branch's notes (including notes newer than the target build);
   - no mitigation statement in the branch's notes covers the server.

Builds compare number by number: 6.2.10 comes after 6.2.9.

## Output format

Explain briefly, then end your reply with `<answer>` on a line of its own, then one line per server with at least one open support case, in server-name order, then `</answer>` on a line of its own. Each line is one of these, its parts separated by ` | `:

- `<server> | upgrade to <target build> | known issues: <issue IDs>` when the server needs an upgrade;
- `<server> | no upgrade needed | known issues: <issue IDs>` when it needs none, with the known issues at its current build;
- `<server> | no fix yet: <bug IDs>` when some of its bugs have no fixing build on its branch, listing every such bug, with no known issues.

Known issues are the issues that affect the server at its target build (rule 4), in ID order, or `none`. Bug IDs are in ID order, separated by `, ` like issue IDs.

```
<answer>
DOC-ATL-01 | upgrade to 6.2.14 | known issues: CRS-4655, CRS-4710
DOC-CHI-01 | no upgrade needed | known issues: none
DOC-LDN-03 | upgrade to 5.4.24 | known issues: none
DOC-MAD-01 | no fix yet: CRS-4902
</answer>
```

If no server has an open support case, the block holds the single line `none`.
