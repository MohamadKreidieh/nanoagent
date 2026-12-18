---
name: new-inspection-problems
description: Find, for every unit of an apartment building, the problems its inspections show now that were not there when the tenant moved in.
---

# New problems since move-in

A property manager wants to know, for every unit in the building, what new problems there are: items failing now that were not failing when the tenant moved in. Damage that was already there at move-in is not the tenant's and does not count, even if it is still there.

## The inspection system

The building's inspection records are in the property-management system, reached through its command-line client `tools/inspections.py` in this skill's folder (the folder this SKILL.md is in). Run it with `python`, from the folder that holds the system's data (the `.inspections` folder: your workspace):

- `python <skill folder>/tools/inspections.py units` lists every unit in the building: its label, tenant and tenancy start date, and the unit's former label if it was relabelled.
- `python <skill folder>/tools/inspections.py list <unit>` lists the inspection records filed under that unit label, oldest first: record id, type (`move_in`, `routine`, `reinspection`, `move_out`), date and time, inspector and status (`final`, `draft`, `void`).
- `python <skill folder>/tools/inspections.py show <record id>` prints the full report as JSON: its header (record id, unit, type, status, date and time, inspector, tenant, meter readings, keys seen, alarm tests), its checklist of items room by room, each with its `room`, `item` and `result` (`pass`, `fail` or `n/a`) and, when it fails, a `note` and a `photo`, and the inspector's general comments.

Never open, read, copy or edit anything in `.inspections` yourself: it is the system's own data.

## The rules

1. **Which reports count.** Only reports with status `final` count; `draft` and `void` reports are ignored.
2. **The baseline** is the unit's `move_in` report for the current tenancy: the latest `final` move-in report on or after the tenancy start date shown by `units`.
3. **The current state** is the unit's latest `final` report of any other type (by date and time), after the baseline. Earlier reports after the baseline don't matter, even if they found problems.
4. **A new problem** is an item whose result is `fail` in the current state and was not `fail` in the baseline (it was `pass`, `n/a`, or not on the baseline at all). Items are matched by room and item name.
5. An item failing in both the baseline and the current state is **pre-existing**, whatever the notes say, and is not a new problem.
6. A unit with no report after its baseline has no current state: report it as `not inspected`.
7. **Units are matched by label.** If a unit was relabelled, `units` shows its former label, and reports filed under the former label belong to it.

## Output format

Explain briefly, then end the reply with `<answer>` on a line of its own, then one line per unit in alphabetical order of the unit's current label, then `</answer>` on a line of its own:

```
<answer>
2A | no new problems
2B | new problems: Bathroom / Extractor fan; Kitchen / Oven door seal
3A | not inspected
3B | new problems: Living room / Floor
</answer>
```

- Each line is the unit's current label, ` | `, and its status: `new problems: ` followed by its new problems, `no new problems`, or `not inspected`.
- Each new problem is written `Room / Item`, exactly as the reports name them, in the reports' checklist order, separated by `; `.
- `no new problems` and `not inspected` are written exactly so.
