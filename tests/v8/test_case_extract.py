"""The extraction session (case_extract) with a stand-in for the command line: what its directory holds, that it is
called once with v7's model and a new session, and that a result that does not parse is recorded as it is and
not retried.  No model is called."""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_case_io import N
from test_case_names import model as case_model
from v8 import case_extract as X


class Runner:
    """Stands in for subprocess.run: writes ``body`` as case.json (None: writes nothing) and counts calls."""

    def __init__(self, body: str | None, stdout: str = '{"conversation_id": "c1", "response": "写了 1 条"}'):
        self.body, self.stdout, self.calls = body, stdout, []

    def __call__(self, cmd, cwd, **kw):
        self.calls.append((cmd, cwd, kw))
        if self.body is not None:
            (Path(cwd) / X.RESULT).write_bytes(self.body.encode("utf-8"))
        return SimpleNamespace(returncode=0, stdout=self.stdout, stderr="")


GOOD = json.dumps({"t0_text": "来院時", "age_years": 50, "findings": [
    {"observation_id": "crea", "time": {"day": 0}, "value": 1.2, "unit": "mg/dL", "source": "s"}],
    "background": [], "treatments": [], "unmatched": []}, ensure_ascii=False)


class Session(unittest.TestCase):
    def run_with(self, runner):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name) / "抽取"
        app_dir = Path(tmp.name) / "localappdata"
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(app_dir)}):
            return X.extract("原文", N, work, run=runner), work

    def test_directory_and_command(self):
        r = Runner(GOOD)
        got, work = self.run_with(r)
        self.assertTrue(got.ok)
        self.assertEqual((got.conversation_id, got.reply), ("c1", "写了 1 条"))
        self.assertEqual(sorted(p.name for p in work.iterdir()),
                         sorted([X.CASE_FILE, "抽取规矩.md", "prompt.md", "检查表.md", "背景表.md", "治疗表.md",
                                 X.RESULT, "agy.raw.json", "agy.stderr.txt", "agy.meta.json"]))
        self.assertEqual((work / X.CASE_FILE).read_text(encoding="utf-8"), "原文")
        self.assertEqual(len(r.calls), 1)
        cmd, cwd, _ = r.calls[0]
        self.assertEqual(cmd[0], str(work.parent / "localappdata" / "agy" / "bin" / "agy.exe"))
        self.assertEqual(cwd, str(work))
        self.assertEqual(cmd[cmd.index("--model") + 1], X.AGY_MODEL)
        self.assertEqual(cmd[cmd.index("--settings") + 1], X.AGY_DENY)
        self.assertIn("-p", cmd)
        for flag in ("--conversation", "--continue", "-c", "-r", "--resume", "--dangerously-skip-permissions"):
            self.assertNotIn(flag, cmd)
        self.assertEqual(got.raw["findings"][0]["observation_id"], "crea")

    def test_unparsable_result_recorded_as_is_and_not_retried(self):
        r = Runner('{"findings": [')
        got, work = self.run_with(r)
        self.assertFalse(got.ok)
        self.assertEqual(len(r.calls), 1)
        self.assertIn("解析不了", got.why)
        self.assertEqual((work / X.RESULT).read_text(encoding="utf-8"), '{"findings": [')
        meta = json.loads((work / "agy.meta.json").read_text(encoding="utf-8"))
        self.assertFalse(meta["ok"])

    def test_no_result(self):
        r = Runner(None, stdout="not json")
        got, work = self.run_with(r)
        self.assertEqual((got.ok, got.why, len(r.calls)), (False, f"没有交回 {X.RESULT}", 1))
        self.assertEqual((work / "agy.raw.json").read_text(encoding="utf-8"), "not json")

    def test_runner_that_cannot_start(self):
        def broken(cmd, cwd, **kw):
            raise FileNotFoundError("agy.exe")
        got, _ = self.run_with(broken)
        self.assertFalse(got.ok)
        self.assertIn("FileNotFoundError", got.why)

    def test_missing_localappdata_stops_command_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "抽取"
            r = Runner(GOOD)
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("LOCALAPPDATA", None)
                with self.assertRaises(RuntimeError) as ctx:
                    X.command(work)
                msg = str(ctx.exception)
                self.assertIn("LOCALAPPDATA", msg)
                self.assertIn("没设", msg)
                self.assertIn("找不到 agy", msg)
                with self.assertRaises(RuntimeError) as ctx2:
                    X.extract("原文", N, work, run=r)
                self.assertIn("LOCALAPPDATA", str(ctx2.exception))
                self.assertEqual(r.calls, [])
                os.environ["LOCALAPPDATA"] = "   "
                with self.assertRaises(RuntimeError) as ctx3:
                    X.command(work)
                self.assertIn("LOCALAPPDATA", str(ctx3.exception))

    def test_structured_entry_runs_without_localappdata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            case_model().write(root)
            structured = Path(tmp) / "case.json"
            structured.write_text(GOOD, encoding="utf-8")
            out_dir = Path(tmp) / "out"
            raw_txt = Path(tmp) / "raw.txt"
            raw_txt.write_text("原文", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("LOCALAPPDATA", None)
                importlib.reload(X)
                self.assertFalse(hasattr(X, "AGY"))
                with contextlib.redirect_stdout(io.StringIO()):
                    rc = X.main([str(root), "--structured", str(structured), "--out", str(out_dir)])
                self.assertEqual(rc, 0)
                checked = json.loads((out_dir / "核对.json").read_text(encoding="utf-8"))
                self.assertEqual(checked["counts"]["findings"], 1)
                self.assertTrue((out_dir / "读到了什么.txt").is_file())
                with self.assertRaises(RuntimeError) as ctx:
                    X.main([str(root), "--case-file", str(raw_txt), "--out", str(Path(tmp) / "out_raw")])
                self.assertIn("LOCALAPPDATA", str(ctx.exception))

    def test_structured_entry_accepts_unknown_time_finding_and_writes_report(self):
        payload = json.dumps(
            {
                "t0_text": "来院時",
                "age_years": 50,
                "findings": [
                    {"observation_id": "crea", "time": {"day": 0}, "value": 1.2, "unit": "mg/dL", "source": "来院時 Cr 1.2"},
                    {"observation_id": "crea", "time": {"unknown": True, "text": "前医にて"}, "value": 1.9, "unit": "mg/dL",
                     "source": "前医にて Cr 1.9"},
                ],
                "background": [],
                "treatments": [],
                "unmatched": [],
            },
            ensure_ascii=False,
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            case_model().write(root)
            structured = Path(tmp) / "case_unk.json"
            structured.write_text(payload, encoding="utf-8")
            out_dir = Path(tmp) / "out_unk"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = X.main([str(root), "--structured", str(structured), "--out", str(out_dir)])
            self.assertEqual(rc, 0)
            checked = json.loads((out_dir / "核对.json").read_text(encoding="utf-8"))
            self.assertEqual(checked["counts"]["findings"], 2)
            self.assertEqual(checked["counts"]["refused_findings"], 0)
            rep = (out_dir / "读到了什么.txt").read_text(encoding="utf-8")
            self.assertIn("时刻不明", rep)
            self.assertIn("前医にて", rep)


PRE_CARD2A_RULES = """# 抽取的规矩（只做这一件事）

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
  - 说不清是哪一刻的，写进 `unmatched`，不要猜。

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


def _split_rules_sections(text: str) -> list[tuple[str, str]]:
    parts = text.split("\n## ")
    out = [("#head", parts[0])]
    for block in parts[1:]:
        title, _, body = block.partition("\n")
        out.append((title, body))
    return out


class RulesDiff(unittest.TestCase):
    def test_rules_diff_is_strictly_confined_to_the_time_section(self):
        old_secs = _split_rules_sections(PRE_CARD2A_RULES)
        now_secs = _split_rules_sections(X.RULES)
        self.assertEqual([t for t, _ in now_secs], [t for t, _ in old_secs])
        self.assertEqual(
            [t for t, _ in now_secs],
            ["#head", "对名字", "时刻", "值和单位（所见）", "背景", "治疗", "都要守的"],
        )
        for (old_title, old_body), (now_title, now_body) in zip(old_secs, now_secs):
            if now_title != "时刻":
                self.assertEqual(now_body, old_body, f"段 {now_title!r} 不许改动")
            else:
                self.assertNotEqual(now_body, old_body)
                old_lines = old_body.splitlines()
                now_lines = now_body.splitlines()
                self.assertEqual(now_lines[:-1], old_lines[:-1])
                self.assertEqual(old_lines[-1], "  - 说不清是哪一刻的，写进 `unmatched`，不要猜。")
                self.assertEqual(
                    now_lines[-1],
                    '  - 所见说不清是哪一刻的，`time` 写 `{"unknown": true, "text": "<原文里说这件事的字>"}`，不要猜；'
                    "治疗、背景说不清是哪一刻的，照旧写进 `unmatched`。",
                )


if __name__ == "__main__":
    unittest.main()
