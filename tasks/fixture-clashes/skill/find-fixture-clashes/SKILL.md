---
name: find-fixture-clashes
description: Find the double-booked pitches and the referees who can't make all their matches in a league's latest fixture list, and which published version caused each clash.
---

# Fixture clashes

The league office republishes the whole fixture list every time anything changes. The league secretary wants to know which pitches are double-booked and which referees can't make all their matches in the latest list, and which published version caused each clash, so the office knows which change to undo.

## The league's admin site

The admin site is the program `tools/fixtures.py` in this skill's folder (the folder this SKILL.md is in). Run it with `python` from your workspace, the folder that holds the site's data in `.league`. Never open, read, copy or edit anything in `.league` yourself.

- `python <skill folder>/tools/fixtures.py versions` lists every published version of the fixture list, oldest first: its number, when it was published and the office's note.
- `python <skill folder>/tools/fixtures.py show <version>` shows that version's full fixture list for the rest of the season, by date. Each fixture has its kick-off time (KO), match number, division, home and away teams, ground, pitch, referee and status: empty for a scheduled match, `Postponed`, or `TBC` when its date isn't confirmed yet. A match keeps its match number in every version.
- `python <skill folder>/tools/fixtures.py referees` lists every referee, the club they play for or coach (if any) and their contact.
- `python <skill folder>/tools/fixtures.py grounds` lists each ground's pitches, and the league's table of driving times between grounds, in minutes.

## The rules

1. **The current fixtures** are those in the latest version. Matches marked `Postponed` or `TBC` are not scheduled, and are ignored.
2. **How long a match occupies its pitch:** adult divisions 2 hours from kick-off; under-16 and under-14 divisions 1 hour 30 minutes. A referee is busy for the same period.
3. **A pitch clash:** two scheduled matches on the same pitch of the same ground, on the same date, whose periods overlap. Ending at 12:00 and starting at 12:00 is not an overlap.
4. **A referee clash:** a referee is assigned to two matches on the same date where the later one kicks off before the earlier one ends plus the driving time between their grounds (0 within one ground).
5. **A conflict of interest:** a referee is assigned to a match involving their own club, or to one that overlaps a match of any of their club's teams (their own club's match periods plus driving time, as in rule 4). A club's teams all carry its name: Hollins Athletic Reserves and Hollins Athletic U16 are Hollins Athletic teams.
6. **Which version caused a clash:** the earliest version from which the clash exists in every version up to the latest. A clash that appeared, went away and came back was caused by the version where it came back.

Each pair of matches that clash on a pitch, or for a referee, is one clash; a conflict of interest is one clash for each match the referee is given. A clash is the same in two versions when its type, its pitch or referee, its date and its matches are the same.

## Output format

Explain briefly, then end your reply with `<answer>` on a line of its own, then one line per clash in the latest version, then `</answer>` on a line of its own:

```
<answer>
pitch | Hollins Field pitch 1 | 2027-02-14 | M114, M131 | since v7
referee | J. Okafor | 2027-02-21 | M140, M152 | since v9
conflict | P. Walsh | 2027-02-28 | M166 | since v8
</answer>
```

- Each line is the type (`pitch`, `referee` or `conflict`); the pitch, as the ground's name, `pitch` and its number, or the referee's name as the site gives it; the date as YYYY-MM-DD; the match numbers; and `since v` with the number of the version that caused the clash, separated by ` | `.
- A `pitch` or `referee` line names both matches, in ascending order, separated by `, `. A `conflict` line names the refereed match.
- Lines are ordered by date, then by type (`pitch`, `referee`, `conflict`), then by the pitch or referee name, then by the match numbers.
- If there are no clashes, the block holds the single line `none`.
