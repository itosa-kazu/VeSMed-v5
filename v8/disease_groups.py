"""The optional post-hoc clinical groups (写法约定 t6b §7.4, ``model/disease_groups.yaml``).

The file sits beside ``model/diseases/`` and only sums the posterior afterwards; nothing in the walk, the priors or
the likelihood reads it.  Literally (7.4):

- 「文件不存在时不报错、不告警，仅输出各个病各自的后验」: no file = ``Groups(file=None)``, no problem, an empty table;
- 「文件存在时，校验每个 members 条目均为已加载的 disease_id（否则报错），允许同一病属于零个、一个或多个组」;
- 「P(g | data) = Σ_{H: H∩g≠∅} P(H | data)」: ``posterior.by_group(post, groups.table())``.

The file is read from the model tree as it was loaded (``background_schema.load``: the same parser, line numbers);
it is one mapping ``groups:`` → a list of {group_id, name_ja, name_en, members}, all four written (7.4's example).
Besides 7.4's own check (members are loaded disease ids) only what the table needs to be a table stops by name: the
shape, a field missing or unknown, a group_id written twice (the groups are told apart by it).  A file with any
problem gives no groups (the problems are printed; the per-disease posteriors stand alone).  A member written twice
in one group counts once (the sum is over hypotheses that meet the group); 7.4 says nothing about it, nothing said.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .names import closest
from .problems import Problem
from .yaml_load import YMap, YSeq

GROUPS_FILE = "disease_groups.yaml"     # 7.4: model/disease_groups.yaml, outside model/diseases/
FIELDS = ("group_id", "name_ja", "name_en", "members")
RULE = "约定 7.4"


@dataclass(frozen=True)
class Group:
    group_id: str
    name_ja: str
    name_en: str
    members: tuple[str, ...]
    line: int | None


@dataclass
class Groups:
    file: str | None                        # the file as displayed; None = not there (7.4: then no groups, no word)
    groups: tuple[Group, ...] = ()
    problems: list[Problem] = field(default_factory=list)

    def table(self) -> dict[str, tuple[str, ...]]:
        """group_id -> members, what ``posterior.by_group`` takes ({} without the file or with problems)."""
        return {g.group_id: g.members for g in self.groups}


def read(tree, diseases: Mapping[str, Any]) -> Groups:
    """The groups file of a loaded model tree (``dm.model.loaded.tree``), checked against the loaded diseases
    (``dm.diseases``)."""
    display = f"{tree.root_display}/{GROUPS_FILE}"
    if display not in tree.docs:
        return Groups(None)
    doc, out, problems = tree.docs[display], [], []

    def report(line, where, message):
        problems.append(Problem(display, line, where, f"{message}（{RULE}）"))

    if not isinstance(doc, YMap) or not isinstance(doc.get("groups"), YSeq):
        report(getattr(doc, "line", None), "groups", "文件要写成 groups: 下面一串组")
        return Groups(display, (), problems)
    for key in doc:
        if key != "groups":
            report(doc.key_lines.get(key), str(key), f"认不出的字段 {key!r}（只认 groups）")
    seen: dict[str, int | None] = {}
    known = sorted(diseases)
    for i, (item, line) in enumerate(zip(doc["groups"], doc["groups"].item_lines)):
        where = f"groups[{i}]"
        if not isinstance(item, YMap):
            report(line, where, "每组要写成映射（group_id、name_ja、name_en、members）")
            continue
        bad = False
        for key in item:
            if key not in FIELDS:
                report(item.key_lines.get(key), f"{where}.{key}", f"认不出的字段 {key!r}（能写：{', '.join(FIELDS)}）")
                bad = True
        for key in FIELDS[:3]:
            if not isinstance(item.get(key), str) or not item[key].strip():
                report(item.key_lines.get(key, item.line), f"{where}.{key}", f"要写 {key}（一个名字），写的是 {item.get(key)!r}")
                bad = True
        members = item.get("members")
        if not isinstance(members, YSeq):
            report(item.key_lines.get("members", item.line), f"{where}.members", f"要写 members（一串 disease_id），写的是 {members!r}")
            bad = True
            members = YSeq(item.line)
        for j, (m, mline) in enumerate(zip(members, members.item_lines)):
            if not isinstance(m, str) or m not in diseases:
                hint = closest(m, known) if isinstance(m, str) else None
                report(mline, f"{where}.members[{j}]", f"{m!r} 不是已加载的 disease_id" + (f"（最像：{hint}）" if hint else ""))
                bad = True
        gid = item.get("group_id")
        if isinstance(gid, str) and gid in seen:
            report(item.key_lines.get("group_id"), f"{where}.group_id",
                   f"group_id {gid!r} 写了两遍（第一次在第 {seen[gid]} 行）：组靠它分开")
            bad = True
        elif isinstance(gid, str):
            seen[gid] = item.key_lines.get("group_id")
        if not bad:
            out.append(Group(gid, item["name_ja"], item["name_en"], tuple(dict.fromkeys(members)), line))
    return Groups(display, () if problems else tuple(out), problems)
