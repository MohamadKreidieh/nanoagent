"""Use case 008 of cancelled-subscriptions: what to claim back from subscriptions that charged after they ended."""

from subs import check_answer, solve

EXPECTED = solve("008")


def check(run):
    return check_answer(run, EXPECTED)
