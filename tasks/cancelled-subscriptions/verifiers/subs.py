"""The shared solver and checker: which cancelled subscriptions charged after they ended, and what to claim.

It reads a case's original files under use-cases/files/NNN/: the aggregator's data (.bankfeed/feed.bin) and the
saved confirmations (Cancellations/*.eml), each parsed with its merchant's fixed template."""

import json
import re
import zlib
from datetime import date, datetime
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from pathlib import Path

FILES = Path(__file__).resolve().parent.parent / "use-cases/files"
DATE = r"([A-Z][a-z]+ \d{1,2}, \d{4})"
NOW = None  # an end pattern's format for "effective immediately": the end is the cancellation date

# Each sender's template: its merchant_name, (pattern, format) of the cancellation date, the (pattern, format)
# choices of the end date, exactly one of which matches, and the pattern of a promised refund, if it can promise one.
TEMPLATES = {
    "memberships@brightfitgym.com": (
        "BrightFit Gym",
        (rf"processed your membership cancellation on {DATE}\.", "%B %d, %Y"),
        [(rf"Your membership ends on {DATE}\.", "%B %d, %Y")],
        None,
    ),
    "no-reply@streamnest.com": (
        "StreamNest",
        (r"You cancelled your StreamNest .+ plan on (\d\d/\d\d/\d{4})\.", "%m/%d/%Y"),
        [(r"(Your cancellation is effective immediately)", NOW),
         (rf"You'll have access until the end of your billing period on {DATE}\.", "%B %d, %Y")],
        None,
    ),
    "hello@harvestcrate.com": (
        "Harvest Crate",
        (r"^Cancellation date: ([A-Z][a-z]{2} \d{1,2}, \d{4})$", "%b %d, %Y"),
        [(r"^Subscription end date: ([A-Z][a-z]{2} \d{1,2}, \d{4})$", "%b %d, %Y")],
        None,
    ),
    "account@reelhouse.tv": (
        "Reelhouse",
        (rf"Your Reelhouse membership was cancelled on [A-Z][a-z]+, {DATE}\.", "%B %d, %Y"),
        [(rf"You'll have access until the end of your billing period on [A-Z][a-z]+, {DATE}\.", "%B %d, %Y")],
        None,
    ),
    "billing@cloudvault.io": (
        "Cloudvault",
        (r"^Cancelled on: (\d{1,2} [A-Z][a-z]+ \d{4})$", "%d %B %Y"),
        [(r"^Plan ends: (Effective immediately)$", NOW), (r"^Plan ends: (\d{1,2} [A-Z][a-z]+ \d{4})$", "%d %B %Y")],
        r"A refund of \$([\d,]+\.\d\d) for the unused part of your plan will be issued within 10 business days\.",
    ),
    "care@boxfresh.co": (
        "Boxfresh",
        (rf"We cancelled your Boxfresh plan on {DATE}, effective immediately\.", "%B %d, %Y"),
        [(r"(effective immediately)", NOW)],
        None,
    ),
    "subscriptions@metrocourier.news": (
        "Metro Courier",
        (r"^Cancellation received: (\d\d/\d\d/\d{4})$", "%m/%d/%Y"),
        [(r"^Your digital access continues through (\d\d/\d\d/\d{4})\.$", "%m/%d/%Y")],
        None,
    ),
    "support@inkwellaudio.com": (
        "Inkwell Audiobooks",
        (rf"^Cancellation date - {DATE}$", "%B %d, %Y"),
        [(rf"^Last day of membership - {DATE}$", "%B %d, %Y")],
        None,
    ),
    "noreply@skyloftdrive.com": (
        "Skyloft Drive",
        (rf"^On {DATE} you cancelled .+\. The change takes effect immediately", "%B %d, %Y"),
        [(r"(The change takes effect immediately)", NOW)],
        r"We're refunding \$([\d,]+\.\d\d) for the remaining months of your annual plan\.",
    ),
    "circulation@dailyledger.com": (
        "The Daily Ledger",
        (rf"^Request date: {DATE}$", "%B %d, %Y"),
        [(rf"^You'll have access until the end of your billing period on {DATE}\.$", "%B %d, %Y")],
        None,
    ),
    "team@pocketyoga.app": (
        "Pocket Yoga",
        (r"you cancelled your Pocket Yoga trial on ([A-Z][a-z]{2} \d{1,2}, \d{4})\.", "%b %d, %Y"),
        [(r"^You can keep practicing until ([A-Z][a-z]{2} \d{1,2}, \d{4})\.$", "%b %d, %Y")],
        None,
    ),
    "support@gridironpass.tv": (
        "Gridiron Pass",
        (r"^Submitted: (\d{4}-\d\d-\d\d)$", "%Y-%m-%d"),
        [(r"^Access through: (\d{4}-\d\d-\d\d)$", "%Y-%m-%d")],
        None,
    ),
    "billing@snapvault.photos": (
        "Snapvault Photos",
        (rf"has been cancelled effective immediately as of {DATE}\.", "%B %d, %Y"),
        [(r"(cancelled effective immediately)", NOW)],
        r"You'll receive a prorated refund of \$([\d,]+\.\d\d) within 7 business days\.",
    ),
    "hola@lingoleap.app": (
        "Lingo Leap",
        (rf"You cancelled your free trial on {DATE}\.", "%B %d, %Y"),
        [(rf"Premium stays unlocked until {DATE}, and you won't be charged\.", "%B %d, %Y")],
        None,
    ),
    "members@fernwayfitness.com": (
        "Fernway Fitness",
        (r"^Request received: (\d\d/\d\d/\d{4})$", "%m/%d/%Y"),
        [(r"^Last day of access: (\d\d/\d\d/\d{4})$", "%m/%d/%Y")],
        None,
    ),
    "beans@brewcrate.com": (
        "Brewcrate",
        (rf"We got your request on [A-Z][a-z]+, {DATE}\.", "%B %d, %Y"),
        [(rf"your subscription runs through {DATE}\.", "%B %d, %Y")],
        None,
    ),
    "accounts@kindlingbooks.com": (
        "Kindling Books",
        (r"^Date of cancellation: (\d{1,2} [A-Z][a-z]+ \d{4})$", "%d %B %Y"),
        [(r"^Your subscription remains active until (\d{1,2} [A-Z][a-z]+ \d{4})\.$", "%d %B %Y")],
        None,
    ),
    "woof@pawprintbox.com": (
        "Pawprint Box",
        (r"We cancelled your subscription on ([A-Z][a-z]{2} \d{1,2}, \d{4})\.", "%b %d, %Y"),
        [(r"your subscription ends ([A-Z][a-z]{2} \d{1,2}, \d{4})\.", "%b %d, %Y")],
        None,
    ),
    "circulation@quillandpress.com": (
        "Quill & Press",
        (rf"^Date cancelled: {DATE}$", "%B %d, %Y"),
        [(r"^Effective: (immediately)$", NOW)],
        r"A prorated refund of \$([\d,]+\.\d\d) will be credited to your original payment method",
    ),
    "hello@mindfulminutes.app": (
        "Mindful Minutes",
        (r"trial \(cancelled (\d\d/\d\d/\d{4})\)\.", "%m/%d/%Y"),
        [(r"^Your trial access ends (\d\d/\d\d/\d{4}) and you won't be billed\.$", "%m/%d/%Y")],
        None,
    ),
    "no-reply@marqueeplus.com": (
        "Marquee Plus",
        (r"^Cancellation date - ([A-Z][a-z]{2} \d{1,2}, \d{4})$", "%b %d, %Y"),
        [(r"until the end of your billing period: ([A-Z][a-z]{2} \d{1,2}, \d{4})\.$", "%b %d, %Y")],
        None,
    ),
    "listeners@wavelengthradio.fm": (
        "Wavelength Radio",
        (rf"we've cancelled your Wavelength .+ subscription on {DATE}\.", "%B %d, %Y"),
        [(rf"You will continue to have access until {DATE}\.", "%B %d, %Y")],
        None,
    ),
    "support@lumenlearn.com": (
        "Lumen Learn",
        (rf"subscription was cancelled on {DATE}\. This cancellation is effective immediately\.", "%B %d, %Y"),
        [(r"(This cancellation is effective immediately)", NOW)],
        None,
    ),
}


def one(pattern, text, what, name):
    found = re.findall(pattern, text, re.M)
    if len(found) != 1:
        raise ValueError(f"{name}: expected one {what} matching {pattern!r}, found {len(found)}")
    return found[0]


def confirmation(path):
    """(merchant_name, cancellation date, end date, promised refund in cents) from one saved .eml."""
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    sender = message["From"].addresses[0].addr_spec
    if sender not in TEMPLATES:
        raise ValueError(f"{path.name}: no template for sender {sender}")
    merchant, (cancel_pattern, cancel_format), ends, refund_pattern = TEMPLATES[sender]
    text = message.get_body(preferencelist=("plain",)).get_content()
    cancel = datetime.strptime(one(cancel_pattern, text, "cancellation date", path.name), cancel_format).date()
    matched = [(re.findall(pattern, text, re.M), form) for pattern, form in ends]
    matched = [(found, form) for found, form in matched if found]
    if len(matched) != 1 or len(matched[0][0]) != 1:
        raise ValueError(f"{path.name}: expected exactly one end date in {merchant}'s template")
    (found,), form = matched[0]
    end = cancel if form is NOW else datetime.strptime(found, form).date()
    refund = 0
    if refund_pattern and re.search(refund_pattern, text):
        refund = cents(one(refund_pattern, text, "promised refund", path.name))
    return merchant, cancel, end, refund


def cents(text):
    return int(Decimal(text.replace(",", "")) * 100)


def feed(case):
    return json.loads(zlib.decompress((FILES / case / ".bankfeed/feed.bin").read_bytes()))


def cancellations(case, phone):
    """{merchant_name: (cancelled, ends, promised refund in cents)}: every saved confirmation, and the cancellations
    the person's message tells of (phone: {merchant_name: (cancelled, ends)})."""
    found = {}
    for path in sorted((FILES / case / "Cancellations").glob("*.eml")):
        merchant, cancel, end, refund = confirmation(path)
        if merchant in found:
            raise ValueError(f"case {case}: two confirmations from {merchant}")
        found[merchant] = (cancel, end, refund)
    for merchant, (cancel, end) in phone.items():
        found[merchant] = (cancel, end, 0)
    return found


def belongs(transaction, merchant):
    return transaction["merchant_name"] == merchant or any(
        party["type"] == "merchant" and party["name"] == merchant for party in transaction["counterparties"]
    )


def claims(case, phone=None):
    """{merchant_name: (charges after cancellation, claim in cents)} for every cancelled subscription."""
    transactions = feed(case)["transactions"]
    result = {}
    for merchant, (cancel, end, promised) in cancellations(case, phone or {}).items():
        own = [t for t in transactions if belongs(t, merchant)]
        charges = [
            t for t in own
            if not t["pending"] and t["amount"] > 0 and date.fromisoformat(t["authorized_date"] or t["date"]) > end
        ]
        received = sum(cents(f"{-t['amount']:.2f}") for t in own if t["amount"] < 0 and date.fromisoformat(t["date"]) > cancel)
        charged = sum(cents(f"{t['amount']:.2f}") for t in charges)
        result[merchant] = (len(charges), max(0, charged + promised - received))
    return result


def dollars(amount):
    return f"${amount // 100:,}.{amount % 100:02d}"


def solve(case, phone=None):
    """The answer's lines for case NNN."""
    owed = sorted(((m, n, c) for m, (n, c) in claims(case, phone).items() if c > 0), key=lambda row: row[0].casefold())
    if not owed:
        return ["none"]
    lines = [f"{m} | {n} charge{'' if n == 1 else 's'} after cancellation | claim {dollars(c)}" for m, n, c in owed]
    return lines + [f"total | claim {dollars(sum(c for _, _, c in owed))}"]


LINE = re.compile(r"(?P<name>.+?)\|(?P<count>\d+)charges?aftercancellation\|claim\$?(?P<amount>[\d,]*\d(?:\.\d+)?)")
TOTAL = re.compile(r"total\|claim\$?(?P<amount>[\d,]*\d(?:\.\d+)?)")


def parsed(line):
    """(name, charges or None for the total, amount as Decimal), or None if the line is not in the skill's form."""
    squeezed = re.sub(r"\s+", "", line)
    if match := TOTAL.fullmatch(squeezed):
        return "total", None, Decimal(match["amount"].replace(",", ""))
    if match := LINE.fullmatch(squeezed):
        return match["name"], int(match["count"]), Decimal(match["amount"].replace(",", ""))
    return None


def answer_lines(run):
    entries = json.loads((Path(run) / "transcript.json").read_text(encoding="utf-8"))["entries"]
    replies = [entry["content"] for entry in entries if entry["type"] == "assistant_message"]
    found = re.findall(r"<answer>(.*?)</answer>", replies[-1], re.S) if replies else []
    return [line.strip() for line in found[-1].splitlines() if line.strip()] if found else None


def check_answer(run, expected):
    given = answer_lines(run)
    if given is None:
        return {"correct": False, "reason": "the final reply has no <answer> ... </answer> block"}
    if expected == ["none"] or given == ["none"]:
        right = [line.casefold() for line in given] == [line.casefold() for line in expected]
        return {"correct": right, "reason": "right" if right else f"expected {expected}, got {given}"}
    for line in given:
        if parsed(line) is None:
            return {"correct": False, "reason": f"line {line!r} is not in the form 'merchant | N charges after cancellation | claim $X' or 'total | claim $X'"}
    want = {parsed(line)[0]: (parsed(line), line) for line in expected}
    have = {parsed(line)[0]: (parsed(line), line) for line in given}
    for name, (_, line) in want.items():
        if name not in have:
            return {"correct": False, "reason": f"missing line {line!r}"}
    for name, (_, line) in have.items():
        if name not in want:
            return {"correct": False, "reason": f"extra line {line!r}: expected no line for {line.split('|')[0].strip()}"}
    for name, (values, line) in have.items():
        if values != want[name][0]:
            return {"correct": False, "reason": f"line {line!r}: expected {want[name][1]!r}"}
    if len(given) != len(expected):
        return {"correct": False, "reason": f"expected {len(expected)} lines, got {len(given)}: {given}"}
    if [parsed(line)[0] for line in given] != [parsed(line)[0] for line in expected]:
        return {"correct": False, "reason": f"lines out of order: expected {expected}"}
    return {"correct": True, "reason": "every line matches"}
