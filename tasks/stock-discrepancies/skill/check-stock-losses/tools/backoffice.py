"""The shop's back-office system, from the command line. Run it from the folder that holds .backoffice/:

    python backoffice.py products            every product, its pack size and, for a bundle, what it contains
    python backoffice.py count <date>        that morning's stock count sheet
    python backoffice.py sales <date>        that day's till sales
    python backoffice.py deliveries <date>   goods received that day, in cases
    python backoffice.py returns <date>      customer returns that day
    python backoffice.py transfers <date>    transfers with the other branch that day
    python backoffice.py logbook <date>      the staff's notes for the day

Dates are written YYYY-MM-DD."""

import json
import sys
import zlib
from datetime import date
from pathlib import Path

DATA = Path(".backoffice/shop.bin")
KINDS = ("count", "sales", "deliveries", "returns", "transfers", "logbook")


def money(pounds):
    return f"£{pounds:,.2f}"


def products(data):
    width = max(len(product["name"]) for product in data["products"])
    lines = [f"{data['shop']}, {data['branch']}: product list", "",
             f"{'SKU':<8}{'Product':<{width + 2}}{'Price':>8}  {'Pack':>4}"]
    for product in data["products"]:
        pack = f"{product['pack']:>4}" if product["pack"] else "   -"
        contains = ", ".join(f"{each} x {sku}" for sku, each in (product["contains"] or {}).items())
        lines.append(f"{product['sku']:<8}{product['name']:<{width + 2}}{money(product['price']):>8}  {pack}"
                     + (f"  bundle of {contains}" if contains else ""))
    return lines


def count(data, day):
    sheet = [count for count in data["counts"] if count["date"] == day]
    if not sheet:
        return [f"No stock count was taken on {day}."]
    sheet = sheet[0]
    names = {product["sku"]: product["name"] for product in data["products"]}
    width = max(len(name) for name in names.values())
    lines = [f"{data['shop']}, {data['branch']}: morning stock count",
             f"Date: {day} ({date.fromisoformat(day):%A})", f"Counted at {sheet['time']} by {sheet['by']}", ""]
    for sku, quantity in sheet["quantities"].items():
        lines.append(f"{sku:<8}{names[sku]:<{width + 2}}{quantity:>4}" + (" (recount)" if sku in sheet["recounts"] else ""))
    return lines


def sales(data, day):
    rows = [sale for sale in data["sales"] if sale["date"] == day]
    lines = [f"Till sales {day}", ""]
    for sale in rows:
        lines.append(f"{sale['time']}  receipt {sale['receipt']}  {sale['sku']:<8}{sale['qty']:>3}  {money(sale['amount']):>9}"
                     + ("  VOID" if sale["void"] else ""))
    return lines if rows else [f"No till sales on {day}."]


def deliveries(data, day):
    rows = [item for item in data["deliveries"] if item["date"] == day]
    lines = [f"Goods received {day}", ""]
    for item in rows:
        lines.append(f"{item['time']}  {item['sku']:<8}{item['cases']:>3} case{'s' if item['cases'] != 1 else ' '}  {item['supplier']}")
    return lines if rows else [f"No deliveries received on {day}."]


def returns(data, day):
    rows = [item for item in data["returns"] if item["date"] == day]
    lines = [f"Customer returns {day}", ""]
    for item in rows:
        lines.append(f"{item['time']}  {item['sku']:<8}{item['qty']:>3}  {item['condition']}")
    return lines if rows else [f"No customer returns on {day}."]


def transfers(data, day):
    rows = [item for item in data["transfers"] if item["date"] == day]
    lines = [f"Transfers with {data['other_branch']} {day}", ""]
    for item in rows:
        where = (f"received from {data['other_branch']}, sent {item['sent']}" if item["direction"] == "in"
                 else f"dispatched to {data['other_branch']}, received there {item['received']}")
        lines.append(f"{item['time']}  {item['direction']:<4}{item['sku']:<8}{item['qty']:>3}  {item['ref']}  {where}")
    return lines if rows else [f"No transfers on {day}."]


def logbook(data, day):
    rows = [note for note in data["logbook"] if note["date"] == day]
    lines = [f"Logbook {day}", ""]
    for note in rows:
        lines.append(f"{note['time']}  {note['by']}: {note['text']}")
    return lines if rows else [f"No logbook notes on {day}."]


def main(arguments):
    if not DATA.exists():
        sys.exit("No back-office data here: run this from the folder that holds .backoffice/.")
    data = json.loads(zlib.decompress(DATA.read_bytes()))
    if arguments == ["products"]:
        return products(data)
    if len(arguments) != 2 or arguments[0] not in KINDS:
        sys.exit(__doc__)
    kind, day = arguments
    days = sorted(count["date"] for count in data["counts"])
    try:
        date.fromisoformat(day)
    except ValueError:
        sys.exit(f"{day!r} is not a date: write it YYYY-MM-DD.")
    if not days[0] <= day <= days[-1]:
        sys.exit(f"No records for {day}: the records on file run from {days[0]} to {days[-1]}.")
    return {"count": count, "sales": sales, "deliveries": deliveries, "returns": returns,
            "transfers": transfers, "logbook": logbook}[kind](data, day)


if __name__ == "__main__":
    print("\n".join(main(sys.argv[1:])))
