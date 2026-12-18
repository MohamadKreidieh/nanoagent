"""Use case 009 of stock-discrepancies: every unexplained loss in the case's back-office records."""

import stock

EXPECTED = stock.expected_lines("009")


def check(run):
    return stock.check(run, EXPECTED)
