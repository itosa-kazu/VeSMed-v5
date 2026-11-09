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


def test_admission_convention_matches_the_data():
    """工头 11-10 01:4x：约定改写成与数据一致——现存字段 = 第一次测 CRP 的那次就诊的分；"入院当日"读法未存。
    唯一按入院时刻打的那例是保留例，只写匿名 id。"""
    import json
    add = _read("SCHEMA_ADDENDUM.md")
    s1 = add[add.index("## 1."): add.index("## 2.")]
    assert "两种读法都存" not in s1 and "other reading" not in s1
    assert "\"入院当日\"这一读法未存" in s1 and "50 / 51" in s1
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        holdout_ids = {h["anon_id"] for h in json.load(fh)["holdout"]}
    assert "`fcfd9f5f2211`" in s1 and "fcfd9f5f2211" in holdout_ids and "12283597" not in add
    rubric = _read("SEVERITY_RUBRIC.md")
    assert "\"入院当日\"这一读法未存" in rubric
    assert "入院当日读法要不要补打（需重新打分）" in _section(_read("CORPUS_LOG.md"), 13)


def test_full_course_v1_1_is_a_ceo_item_not_in_case_files():
    """工头 11-10 01:4x：r1 两例按 v1.1 的全程分不写进病例文件，CORPUS_LOG 第 13 节列为 CEO 待定（练习例写 case id、保留例写匿名 id）。"""
    import json
    s13 = _section(_read("CORPUS_LOG.md"), 13)
    item = s13[s13.index("r1 全程分要不要按 v1.1 重算"):].split("\n- ")[0]
    assert "CRP_ACUTE_PYELONEPHRITIS_PMC10602843" in item and "`2f196090880c`" in item
    assert "v1.0 0.70 → v1.1 0.90" in item and "v1.0 0.55 → v1.1 0.90" in item
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        man = json.load(fh)
    assert "2f196090880c" in {h["anon_id"] for h in man["holdout"]}
    assert "CRP_ACUTE_PYELONEPHRITIS_PMC10602843" in {p["case_id"] for p in man["practice"]}
    pdir = os.path.join(CORPUS, "practice")
    for n in os.listdir(pdir):
        with open(os.path.join(pdir, n), encoding="utf-8") as fh:
            assert "full_course_v1_1" not in fh.read()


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
