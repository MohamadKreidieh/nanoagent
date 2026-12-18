"""Use case 005 of unit-inspections: every unit's new problems since its tenancy's move-in inspection."""

from new_problems import check_answer, expected_lines

EXPECTED = expected_lines("005")


def check(run):
    return check_answer(run, EXPECTED)
