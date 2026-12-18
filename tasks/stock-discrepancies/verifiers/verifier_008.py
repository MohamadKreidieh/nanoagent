"""Use case 008 of stock-discrepancies: every unexplained loss in the case's back-office records."""

import stock

EXPECTED = stock.expected_lines("008")


def check(run):
    return stock.check(run, EXPECTED)
