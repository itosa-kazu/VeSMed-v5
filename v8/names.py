"""One table of every name in every model file.

All kinds of names share one table, so a name means exactly one thing across
all files.  The table only records where each name was written; it never
renames, merges or invents a name.  Problems found:
- a name written more than once (each later place names the first place);
- a reference to a name that does not exist (with the closest existing name as
  a hint only; nothing is replaced);
- a name that is not text.

Numbering is by name (code-point order) within each kind, independent of the
order of files or of lines.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Any, Iterable

from .problems import Problem

# Every kind of name the model files will hold.  This batch registers the first
# two; the rest have their place so that later batches share the same table.
KINDS = ("variable", "axis", "derived", "background", "treatment", "observation", "disease")

KIND_WORDS = {
    "variable": "格",
    "axis": "体质主轴",
    "derived": "代数量",
    "background": "背景",
    "treatment": "治疗",
    "observation": "检查",
    "disease": "病",
}


@dataclass(frozen=True)
class Place:
    file: str
    line: int | None
    where: str

    def text(self) -> str:
        return self.file if self.line is None else f"{self.file}:{self.line}"


@dataclass(frozen=True)
class Entry:
    kind: str
    name: str
    place: Place


class NameTable:
    def __init__(self) -> None:
        self._written: dict[str, list[Entry]] = {}
        self._problems: list[Problem] = []

    # ------------------------------------------------------------ writing ---
    def add(self, kind: str, name: Any, place: Place) -> None:
        if kind not in KINDS:
            raise ValueError(f"unknown kind of name: {kind!r}")
        if not isinstance(name, str):
            self._problems.append(Problem(place.file, place.line, place.where,
                                          f"名字要是文字，读到的是 {name!r}"))
            return
        if name == "":
            self._problems.append(Problem(place.file, place.line, place.where, "名字是空的"))
            return
        self._written.setdefault(name, []).append(Entry(kind, name, place))

    def _first_and_rest(self, name: str) -> tuple[Entry, list[Entry]]:
        ordered = sorted(self._written[name],
                         key=lambda e: (e.place.file, -1 if e.place.line is None else e.place.line,
                                        e.place.where, e.kind))
        return ordered[0], ordered[1:]

    def problems(self) -> list[Problem]:
        """Problems from writing names (not-text names, duplicates)."""
        out = list(self._problems)
        for name in sorted(self._written):
            first, rest = self._first_and_rest(name)
            for e in rest:
                same = "" if e.kind == first.kind else (
                    f"，那里是{KIND_WORDS[first.kind]}、这里是{KIND_WORDS[e.kind]}")
                out.append(Problem(e.place.file, e.place.line, e.place.where,
                                   f"名字 {name} 重复（另一处在 {first.place.text()}{same}）"))
        return out

    # ------------------------------------------------------------ reading ---
    def entry(self, name: str) -> Entry | None:
        """The first place a name was written (sorted by file, line), or None."""
        if name not in self._written:
            return None
        return self._first_and_rest(name)[0]

    def names(self, kinds: Iterable[str] | None = None) -> list[str]:
        """Names of the given kinds, sorted; this order is the numbering."""
        wanted = set(KINDS if kinds is None else kinds)
        return sorted(n for n in self._written if self.entry(n).kind in wanted)

    def index(self, kind: str) -> dict[str, int]:
        """Name -> number within one kind, numbered by name."""
        return {name: i for i, name in enumerate(self.names([kind]))}

    def resolve(self, name: Any, place: Place, kinds: Iterable[str]) -> tuple[Entry | None, Problem | None]:
        """Look up a reference.  Unknown name -> a problem with the closest name as a hint."""
        kinds = tuple(kinds)
        words = "、".join(KIND_WORDS[k] for k in kinds)
        if not isinstance(name, str):
            return None, Problem(place.file, place.line, place.where,
                                 f"这里要写一个名字（{words}），读到的是 {name!r}")
        found = self.entry(name)
        if found is not None and found.kind in kinds:
            return found, None
        if found is not None:
            return None, Problem(place.file, place.line, place.where,
                                 f"名字 {name} 是{KIND_WORDS[found.kind]}（{found.place.text()}），"
                                 f"这里要的是{words}")
        hint = closest(name, self.names(kinds))
        tail = f"（最像：{hint}）" if hint else ""
        return None, Problem(place.file, place.line, place.where, f"名字 {name} 不存在{tail}")


def closest(name: str, candidates: list[str]) -> str | None:
    """The most similar existing name, as a hint only (difflib's default similarity cut)."""
    hits = difflib.get_close_matches(name, sorted(candidates), n=1)
    return hits[0] if hits else None
