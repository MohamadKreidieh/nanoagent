---
name: check-stock-losses
description: Find a shop's unexplained stock losses from its daily stock counts and back-office records, with how many went missing and between which two counts.
---

# Unexplained stock losses

A shop counts its stock every morning before opening. Find every product with an unexplained loss over the counts on file, how many units went missing, and between which two counts, once every sale, delivery, return, transfer and recorded write-off is accounted for.

## The back-office system

The shop's records are reached through the program `tools/backoffice.py` in this skill's folder (the folder this SKILL.md is in). Run it with `python` from the workspace, which holds the system's data in `.backoffice/`. Never open, read, copy or edit anything in `.backoffice/` yourself. Dates are written `YYYY-MM-DD`.

- `python <skill folder>/tools/backoffice.py products`: every product: SKU, name, price, pack size (units per delivery case) and, for a bundle, the products and quantities it contains.
- `python <skill folder>/tools/backoffice.py count <date>`: that morning's count sheet: the date, the time the count was taken and who counted, then one line per product, `SKU  name  quantity`, with `(recount)` after a product that was recounted that morning.
- `python <skill folder>/tools/backoffice.py sales <date>`: that day's till sales, one line per sale line, with time, receipt, SKU, quantity and amount; voided lines are marked `VOID`.
- `python <skill folder>/tools/backoffice.py deliveries <date>`: goods received that day: time received, SKU, number of cases and supplier.
- `python <skill folder>/tools/backoffice.py returns <date>`: customer returns: time, SKU, quantity and condition (`resaleable` or `damaged`).
- `python <skill folder>/tools/backoffice.py transfers <date>`: transfers with the other branch: time, direction (`out` when dispatched to the other branch, `in` when received from it), SKU, quantity and reference.
- `python <skill folder>/tools/backoffice.py logbook <date>`: the staff's notes for the day, each with its time and who wrote it. Some record write-offs (items broken, damaged or binned); others are about anything else.

## The rules

1. **Count periods.** Each pair of consecutive counts makes a period. A count is taken at the time shown on its sheet, before opening. A transaction belongs to the period whose first count is before it and whose second count is after it, by time, not by date: a sale on the afternoon of the 4th belongs to the period from the 4th's count to the 5th's.
2. **Recounts.** For a product marked `(recount)` on a count sheet, that quantity is its true count that morning.
3. **Expected quantity** at the second count of a period is the first count
   - minus units sold (voided lines don't count; selling a bundle removes each product it contains, in the quantities it contains; a bundle itself is never counted),
   - plus deliveries received, in units: cases times the product's pack size,
   - plus returns whose condition is `resaleable` (damaged returns don't go back into stock),
   - plus transfers `in`, minus transfers `out` (a transfer leaves when dispatched and arrives when received; between the two it is in neither shop's stock),
   - minus write-offs recorded in that period's logbook entries.
4. **An unexplained loss** is a period where the counted quantity is lower than the expected quantity: the difference is the number missing.

## Output format

Explain briefly, then end the reply with `<answer>` on a line of its own, then one line per unexplained loss, in order of SKU (alphabetical) and then of period, then `</answer>` on a line of its own. Each line is the SKU, the number missing and the dates of the period's two counts:

```
<answer>
CND-07 | 6 missing | between the 2026-11-05 and 2026-11-06 counts
MUG-12 | 2 missing | between the 2026-11-03 and 2026-11-04 counts
MUG-12 | 1 missing | between the 2026-11-11 and 2026-11-12 counts
</answer>
```

If there are no unexplained losses, the block holds the single line `none`.
