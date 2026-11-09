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


def _section(text, n):
    """CORPUS_LOG 第 n 节正文（到下一个二级标题为止）。"""
    start = text.index(f"\n## {n}. ")
    nxt = text.find("\n## ", start + 1)
    return text[start: nxt if nxt != -1 else len(text)]


def test_holdout_scoring_registers_side_report_three_before_any_evaluation():
    """工头 11-10 01:4x：r2 的 1 例重叠照 (a)+(c)；评法加旁报三，登记在任何保留集评估之前。"""
    log = _read("CORPUS_LOG.md")
    s12 = _section(log, 12)
    two = s12.index("**旁报二**")
    three = s12.index("**旁报三** = r1r2 30 例去 7 例重叠 23 例")
    assert two < three and "11-10 01:4x 工头在任何保留集评估之前登记" in s12
    assert "known_overlap_r2" in s12
    assert "待工头裁" not in _section(log, 11) and "新发现的 1 例重叠" not in _section(log, 13)


def test_docs_say_practice_frozen_at_r1_and_r2_practice_elsewhere():
    """工头 11-10 01:4x：三臂评估前练习集冻结为 r1 26 例，r2 练习例在 corpus/practice_r2/。"""
    readme = open(os.path.join(os.path.dirname(CORPUS), "README.md"), encoding="utf-8").read()
    s11 = _section(_read("CORPUS_LOG.md"), 11)
    for text in (readme, s11):
        assert "corpus/practice_r2/" in text and "冻结为 r1 26 例" in text
    assert "r2 练习 1 例追加在 `corpus/practice/`" not in s11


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
