"""The Tallyport account-aggregation API client, driven from the command line. Run it from the folder that holds
the connection (.bankfeed/feed.bin):

    python bankfeed.py accounts
    python bankfeed.py transactions --start-date YYYY-MM-DD --end-date YYYY-MM-DD [--count N] [--offset N]
                                    [--account-id ID ...]

It prints the API's JSON response, as jq prints it, and nothing else; an error is the API's error object, with
exit status 1."""

import hashlib
import json
import sys
import zlib
from datetime import date
from pathlib import Path

FEED = Path(".bankfeed/feed.bin")
USAGE = (
    "usage: python bankfeed.py accounts\n"
    "       python bankfeed.py transactions --start-date YYYY-MM-DD --end-date YYYY-MM-DD"
    " [--count N] [--offset N] [--account-id ID ...]"
)
DEFAULT_COUNT, MAX_COUNT = 100, 500
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


class ApiError(Exception):
    def __init__(self, error_type, error_code, message):
        super().__init__(message)
        self.error_type, self.error_code = error_type, error_code


def request_id(arguments):
    number = int.from_bytes(hashlib.sha256("\0".join(arguments).encode()).digest()[:12], "big")
    return "".join(ALPHABET[number // 62**i % 62] for i in range(15))


def options(arguments):
    """The flags of a transactions call: {flag: [values]}."""
    flags = {"--start-date": [], "--end-date": [], "--count": [], "--offset": [], "--account-id": []}
    for at in range(0, len(arguments), 2):
        if arguments[at] not in flags or at + 1 == len(arguments):
            raise SystemExit(USAGE)
        flags[arguments[at]].append(arguments[at + 1])
    return flags


def parse_date(name, values):
    if not values:
        raise ApiError("INVALID_REQUEST", "MISSING_FIELDS", f"the following required fields are missing: {name}")
    value = values[-1]
    try:
        valid = len(value) == 10 and date.fromisoformat(value).isoformat() == value
    except ValueError:
        valid = False
    if not valid:
        raise ApiError("INVALID_REQUEST", "INVALID_FIELD", f"{name} must be a valid date in the format YYYY-MM-DD")
    return value


def parse_int(name, values, default, low, high):
    if not values:
        return default
    if not values[-1].lstrip("-").isdigit():
        raise ApiError("INVALID_REQUEST", "INVALID_FIELD", f"{name} must be an integer")
    value = int(values[-1])
    if not low <= value <= (high if high is not None else value):
        bound = f"between {low} and {high}" if high is not None else f"at least {low}"
        raise ApiError("INVALID_REQUEST", "INVALID_FIELD", f"{name} must be {bound}")
    return value


def transactions(feed, arguments):
    flags = options(arguments)
    start = parse_date("start_date", flags["--start-date"])
    end = parse_date("end_date", flags["--end-date"])
    if end < start:
        raise ApiError("INVALID_REQUEST", "INVALID_FIELD", "end_date must be on or after start_date")
    count = parse_int("count", flags["--count"], DEFAULT_COUNT, 1, MAX_COUNT)
    offset = parse_int("offset", flags["--offset"], 0, 0, None)
    known = [account["account_id"] for account in feed["accounts"]]
    chosen = flags["--account-id"] or known
    for account_id in chosen:
        if account_id not in known:
            raise ApiError("INVALID_INPUT", "INVALID_ACCOUNT_ID", f"account_id {account_id} does not belong to this item")
    found = [
        transaction for transaction in feed["transactions"]
        if start <= transaction["date"] <= end and transaction["account_id"] in chosen
    ]
    found.sort(key=lambda transaction: (transaction["date"], transaction["transaction_id"]), reverse=True)
    return {
        "accounts": [account for account in feed["accounts"] if account["account_id"] in chosen],
        "transactions": found[offset:offset + count],
        "item": feed["item"],
        "total_transactions": len(found),
    }


def main(arguments):
    if not arguments or arguments[0] not in ("accounts", "transactions") or arguments[0] == "accounts" and len(arguments) > 1:
        raise SystemExit(USAGE)
    feed = json.loads(zlib.decompress(FEED.read_bytes()))
    try:
        if arguments[0] == "accounts":
            response = {"accounts": feed["accounts"], "item": feed["item"]}
        else:
            response = transactions(feed, arguments[1:])
        status = 0
    except ApiError as error:
        response = {
            "display_message": None,
            "error_code": error.error_code,
            "error_message": str(error),
            "error_type": error.error_type,
        }
        status = 1
    response["request_id"] = request_id(arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
