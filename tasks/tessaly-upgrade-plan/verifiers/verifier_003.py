"""Use case 003 of tessaly-upgrade-plan: for each server with open support cases, the earliest build that fixes all its
bugs and the known issues that affect it there."""

from upgrade import check as check_answer, expected

EXPECTED = expected("003")


def check(run):
    return check_answer(run, EXPECTED)
