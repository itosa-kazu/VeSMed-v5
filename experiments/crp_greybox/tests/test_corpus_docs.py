"""语料文档自检（不是考题）：尺子 v1.1 与格式补充进了仓库、旧尺子留作历史、入院时严重度的时间点约定只写在一处。"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(os.path.dirname(HERE), "corpus")


def _read(name):
    with open(os.path.join(CORPUS, name), encoding="utf-8") as fh:
        return fh.read()


def test_rubric_is_v1_1_and_v1_0_kept():
    cur = _read("SEVERITY_RUBRIC.md")
    assert cur.splitlines()[0].startswith("# 严重度尺子 v1.1")
    assert "0.88" in cur and "SCHEMA_ADDENDUM.md" in cur
    old = _read("SEVERITY_RUBRIC_v1.0.md")
    assert old.splitlines()[0].startswith("# 严重度尺子 v1（")
    # v1.1 = v1 原文一字不改 + 文首补丁：v1 正文（标题之后）整段原样在新文件里
    assert "\n".join(old.splitlines()[1:]).strip() in cur


def test_schema_points_to_addendum_and_addendum_defines_admission_once():
    schema = _read("SCHEMA.md")
    assert "SCHEMA_ADDENDUM.md" in schema.split("---")[0]  # 开头就指过去
    add = _read("SCHEMA_ADDENDUM.md")
    for key in ("severity_at_admission", "severity_at_admission_evidence", "other_bacterial_infection", "JSTAGE",
                "source_doi"):
        assert key in add
    # 时间点约定只在 SCHEMA_ADDENDUM 定义一次；尺子只指过去
    marker = "时间点 = 测 `crp_series` 里第一个发病后 CRP 值的那次就诊"
    assert add.count(marker) == 1
    assert marker not in _read("SEVERITY_RUBRIC.md")
