"""The extraction: a case's original text and the three name tables -> the structured result (``case_io``'s form).

The same path as ``v7/ask.py``'s ``extract_case_with_gemini``: the agy command line, the same model, a new
session per case (``-p``, never ``--conversation`` / ``--continue``), the same deny list (no web, no commands),
run in a small directory of its own that holds only the original text, the tables and the rules.  One call;
when it does not leave a ``case.json`` that parses, that is recorded as a failure with everything it returned
kept as it was, and nothing is retried.

The rules say how to match names, how to write times and units, and that nothing the original does not say may
be added.  They name no disease and say nothing about what is abnormal.

    python -m v8.case_extract <model dir> --case-file <原文.txt> --out <dir>
    python -m v8.case_extract <model dir> --structured <case.json> --out <dir>      # check only, no extraction

``--out`` gets ``抽取/`` (the session's directory, kept), ``读到了什么.txt`` (``report_case``) and ``核对.json``
(counts, refused entries, unmatched, notes, the session's numbers).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from . import case_io, manifest, report_case
from .case_names import Names, load, render
from .problems import render as render_problems

# The same command line as v7/ask.py (AGY_MODEL, AGY_DENY there), written again so that v8 does not import v7.
AGY_ENV = "LOCALAPPDATA"
AGY_REL = Path("agy") / "bin" / "agy.exe"
AGY_MODEL = "gemini-4-neon-high"
AGY_DENY = '{"permissions":{"deny":["read_url(*)","download_url(*)","execute_url(*)","command(*)"]}}'
PRINT_TIMEOUT_S = 900          # as v7: agy's own time limit for the turn
WAIT_S = 1000                  # as v7: how long this process waits for agy
CASE_FILE = "病例原文.txt"
RESULT = "case.json"
PROMPT = "先读本目录的 `抽取规矩.md`，照它把 `病例原文.txt` 抽成本目录的 `case.json`。"

RULES = """# 抽取的规矩（只做这一件事）

`病例原文.txt` 是一段病例。请把原文写到的东西抽成本目录的 `case.json`。名字只能用三张表里的：
`检查表.md`（所见）、`背景表.md`（背景）、`治疗表.md`（治疗）。

## 对名字
- 所见用 `observation_id`，背景用 `name`，治疗用 `treatment_id`，都只能用表里原样的 id。
- 一句话里有几样东西就拆成几条（例如血圧 120/80 是収縮期和拡張期两条）。
- 表里找不到同一样东西的，写进 `unmatched`：`{"what": 原文对它的叫法（几个字）, "text": 原文那一句, "reason": 一句话}`。
  不要挑一个意思相近的 id 凑上去；拿不准是不是同一样东西的，也写进 `unmatched`。宁可多列，一条不丢。

## 时刻
- t0 = 这次就诊（来院 / 入院）那一刻，`t0_text` 抄原文里说这一刻的那几个字。
- 每个时刻写成 `{"day": d}` 或 `{"hour": h}`（只写一个），加 `"text"` 抄原文说这个时刻的字：
  - 原文给了相对就诊的小时，写 `hour`（就诊前为负）；
  - 原文只说哪一天，写 `day`：就诊那天 = 0，之前为负，之后为正。原文自己的天数起点不同（例如它把入院那天叫
    「Day 1」「第 1 病日」）时，换成以就诊那天为 0 的天数；
  - 原文说「N 天前开始」的，记在开始那天（day = −N）；原文同时说就诊时还在的，就诊那天另记一条；
  - 所见说不清是哪一刻的，`time` 写 `{"unknown": true, "text": "<原文里说这件事的字>"}`，不要猜；治疗、背景说不清是哪一刻的，照旧写进 `unmatched`。

## 值和单位（所见）
- 连续量：`value` 写原文的数，不换算、不四舍五入；原文写「<0.5」「>200」这类，照写成字符串 "<0.5"、">200"。
  原文只写了「高」「低」「正常」「上昇」之类、没有数的，写进 `unmatched`。
- `unit`：从这一项的主单位和别的单位里，挑和原文是同一个单位的那一种写法照抄（只是同一个单位的不同写法才算）；
  原文的单位不在里面，就照原文写（程序会报认不得，不要自己换算）；原文没写单位，写 null。
  `unit_text` 抄原文的单位写法（没写就 null）。
- 有无项：原文说有，`value` 写 true；原文明说没有，写 false。原文没提到的不写。
- 等级项：`value` 写表里等级名之一，原样照抄。

## 背景
- `age_years`：原文的岁数（没写就 null），`age_source` 抄原文那一句。
- 背景表里的项：原文说有，`present` 写 true；原文明说没有，写 false；原文没提到的不写。
- 表里列的那个数，原文写了才写：一段时间写 `{"value": 数, "unit": "hour" / "day" / "week" / "year"}`；
  `segments` 每段的三个数原文都写了才写；`pack_years` 写原文的数。

## 治疗
- `start`、`stop` 用上面「时刻」的写法；就诊前就在用、原文没写从什么时候开始的，`start` 写 null；
  原文没说停的，`stop` 写 null，其中原文没写停药时刻（不是明说还在用）的另写 `"stop_unreported": true`。
- `dose`：只有原文的剂量单位就是表里这一项的剂量单位时才写，同时 `dose_unit` 照表抄；不是的话（包括同一类的
  别的药）不写 `dose` / `dose_unit`，把原文的药名和剂量抄在 `raw_dose_note`。`relative_dose` 只在原文明写了
  相对标准剂量的倍数时才写，不自己换算。`route` 原文写了才写（只能用表上那几个）。

## 都要守的
- 原文没写的不补：不推断、不估计、不补正常值、不下诊断、不评论。
- 每条都写 `source`：原文那一句，原样抄。
- `case.json` 的样子：
```
{"t0_text": "...", "age_years": 数或 null, "age_source": "...",
 "findings": [{"observation_id": "...", "time": {"day": 0, "text": "..."}, "value": ..., "unit": "...",
               "unit_text": "...", "source": "..."}],
 "background": [{"name": "...", "present": true, "source": "..."}],
 "treatments": [{"treatment_id": "...", "start": {"day": 0, "text": "..."}, "stop": null,
                 "raw_dose_note": "...", "source": "..."}],
 "unmatched": [{"what": "...", "text": "...", "reason": "..."}]}
```
- 不跑任何命令，不联网，只读写本目录里的文件。写完 `case.json` 就停，最后一句话说写了几条。
"""


@dataclass
class Extraction:
    ok: bool
    work_dir: str
    seconds: float | None = None
    exit: int | None = None
    conversation_id: str | None = None
    reply: str | None = None
    why: str | None = None                         # when not ok
    raw: Any = None                                # the parsed case.json when ok
    meta: dict = field(default_factory=dict)


def prepare(work: Path, case_text: str, names: Names) -> None:
    """The session's directory: the original, the three tables, the rules, the prompt."""
    work.mkdir(parents=True, exist_ok=True)
    files = {CASE_FILE: case_text, "抽取规矩.md": RULES, "prompt.md": PROMPT + "\n", **render(names.tables)}
    for name, body in files.items():
        (work / name).write_bytes(body.encode("utf-8"))


def agy_path(env: Mapping[str, str] | None = None) -> Path:
    """Locate agy from ``LOCALAPPDATA`` when agy is needed; stop by name when unset."""
    src = os.environ if env is None else env
    base = src.get(AGY_ENV)
    if not base or not base.strip():
        raise RuntimeError(f"环境变量 {AGY_ENV} 没设，找不到 agy（{AGY_REL}）")
    return Path(base) / AGY_REL


def command(work: Path, env: Mapping[str, str] | None = None) -> list[str]:
    return [str(agy_path(env)), "-p", PROMPT, "--model", AGY_MODEL, "--mode", "auto", "--settings", AGY_DENY,
            "--output-format", "json", "--print-timeout", f"{PRINT_TIMEOUT_S}s", "--log-file", str(work / "agy.cli.log")]


def extract(case_text: str, names: Names, work: Path, run: Callable = subprocess.run,
            env: Mapping[str, str] | None = None) -> Extraction:
    """One extraction session; the result as found, never retried."""
    work = Path(work)
    cmd = command(work, env=env)
    prepare(work, case_text, names)
    t0 = time.perf_counter()
    try:
        proc = run(cmd, cwd=str(work), capture_output=True, text=True, encoding="utf-8",
                   errors="replace", timeout=WAIT_S)
    except (OSError, subprocess.TimeoutExpired) as err:
        got = Extraction(False, str(work), round(time.perf_counter() - t0, 1), why=f"没起来或没等到：{type(err).__name__}: {err}")
        (work / "agy.meta.json").write_bytes(json.dumps(asdict(got), ensure_ascii=False, indent=1).encode("utf-8"))
        return got
    got = Extraction(False, str(work), round(time.perf_counter() - t0, 1), proc.returncode)
    (work / "agy.raw.json").write_bytes((proc.stdout or "").encode("utf-8"))
    (work / "agy.stderr.txt").write_bytes((proc.stderr or "").encode("utf-8"))
    try:
        r = json.loads(proc.stdout)
        got.conversation_id, got.reply = r.get("conversation_id"), r.get("response")
        got.meta = {k: r.get(k) for k in ("denied_actions", "usage", "cost", "model") if k in r}
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass
    path = work / RESULT
    if not path.exists():
        got.why = f"没有交回 {RESULT}"
    else:
        try:
            got.raw = json.loads(path.read_text(encoding="utf-8"))
            got.ok = True
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            got.why = f"{RESULT} 解析不了（原样留着）：{type(err).__name__}: {err}"
    (work / "agy.meta.json").write_bytes(json.dumps({k: v for k, v in asdict(got).items() if k != "raw"},
                                                    ensure_ascii=False, indent=1).encode("utf-8"))
    return got


def summary(ci: case_io.CaseInput) -> dict:
    return {"counts": ci.counts(),
            "refused": [{"section": r.section, "index": r.index, "name": r.name, "why": list(r.why)} for r in ci.refused],
            "unmatched": ci.unmatched, "notes": ci.notes}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.case_extract")
    ap.add_argument("model_root", type=Path)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--case-file", type=Path, help="病例原文（文字）：开一场新的抽取")
    src.add_argument("--structured", type=Path, help="已有的结构化结果（case.json）：只读入和核对，不抽取")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    names = load(args.model_root)
    args.out.mkdir(parents=True, exist_ok=True)
    if names.problems:
        (args.out / "读到了什么.txt").write_bytes(("模型有读核问题，没有抽：\n" + render_problems(names.problems)).encode("utf-8"))
        print(f"{len(names.problems)} 条读核问题，没有抽 → {args.out}")
        return 1
    record: dict[str, Any] = {"model": str(args.model_root),
                              "model_fingerprint": manifest.combined(manifest.file_digests(args.model_root))}
    if args.case_file:
        got = extract(args.case_file.read_text(encoding="utf-8"), names, args.out / "抽取")
        record["extraction"] = {k: v for k, v in asdict(got).items() if k != "raw"}
        record["extraction"]["agy_model"] = AGY_MODEL
        if not got.ok:
            (args.out / "核对.json").write_bytes(json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8"))
            print(f"抽取没成：{got.why} → {args.out}")
            return 2
        ci = case_io.read(got.raw, names)
    else:
        ci, why = case_io.read_file(args.structured, names)
        if ci is None:
            record["why"] = why
            (args.out / "核对.json").write_bytes(json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8"))
            print(f"结构化结果解析不了：{why}")
            return 2
    record.update(summary(ci))
    (args.out / "核对.json").write_bytes(json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8"))
    (args.out / "读到了什么.txt").write_bytes(report_case.text(ci, names).encode("utf-8"))
    print(json.dumps(ci.counts(), ensure_ascii=False) + f" → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
