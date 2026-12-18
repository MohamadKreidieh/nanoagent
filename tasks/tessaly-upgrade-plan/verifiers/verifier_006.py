"""Use case 006 of tessaly-upgrade-plan: for each server with open support cases, the earliest build that fixes all its
bugs and the known issues that affect it there."""

from upgrade import check as check_answer, expected

EXPECTED = expected("006")


def check(run):
    return check_answer(run, EXPECTED)
