"""Use case 005 of cancelled-subscriptions: what to claim back from subscriptions that charged after they ended."""

from datetime import date

from subs import check_answer, solve

# The person cancelled the gym by phone on May 14, 2026, and was told the membership ends at the end of May.
PHONE = {"PeakForm Fitness": (date(2026, 5, 14), date(2026, 5, 31))}
EXPECTED = solve("005", PHONE)


def check(run):
    return check_answer(run, EXPECTED)
