"""One problem found while reading or checking the model files, and how the list is printed.

A problem is one line: ``file:line: where: what is wrong``.  The program never
fixes anything it reports; every reader collects all of its problems first and
the caller prints them together, sorted by file, then line.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, order=True)
class Problem:
    file: str
    line: int | None
    where: str
    message: str

    def sort_key(self) -> tuple:
        # Problems without a line (whole-file problems) come first in their file.
        return (self.file, -1 if self.line is None else self.line, self.where, self.message)

    def text(self) -> str:
        head = self.file if self.line is None else f"{self.file}:{self.line}"
        if self.where:
            return f"{head}: {self.where}: {self.message}"
        return f"{head}: {self.message}"


def sort_problems(problems: Iterable[Problem]) -> list[Problem]:
    return sorted(problems, key=Problem.sort_key)


def render(problems: Iterable[Problem]) -> str:
    """All problems, one per line, sorted; empty string when there are none."""
    lines = [p.text() for p in sort_problems(problems)]
    return "".join(line + "\n" for line in lines)
