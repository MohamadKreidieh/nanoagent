"""Use case 009 of cancelled-subscriptions: what to claim back from subscriptions that charged after they ended."""

from datetime import date

from subs import check_answer, solve

# The person cancelled the swim club by phone on February 10, 2026, and was told February would be the last month.
PHONE = {"Tidewater Swim Club": (date(2026, 2, 10), date(2026, 2, 28))}
EXPECTED = solve("009", PHONE)


def check(run):
    return check_answer(run, EXPECTED)
