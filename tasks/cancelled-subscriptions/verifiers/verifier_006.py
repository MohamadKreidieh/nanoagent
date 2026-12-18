"""Use case 006 of cancelled-subscriptions: what to claim back from subscriptions that charged after they ended."""

from datetime import date

from subs import check_answer, solve

# The person cancelled the alarm monitoring by phone on April 2, 2026, and was told it stops at the end of April.
PHONE = {"HomeShield Security": (date(2026, 4, 2), date(2026, 4, 30))}
EXPECTED = solve("006", PHONE)


def check(run):
    return check_answer(run, EXPECTED)
