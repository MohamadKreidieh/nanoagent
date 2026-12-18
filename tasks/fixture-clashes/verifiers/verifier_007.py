"""Use case 007 of fixture-clashes: the clashes in the latest fixture list, and the version that caused each."""

from pathlib import Path

from league import answer, check_answer

EXPECTED = answer(Path(__file__).resolve().parent.parent / "use-cases/files/007/.league/site.bin")


def check(run):
    return check_answer(run, EXPECTED)
