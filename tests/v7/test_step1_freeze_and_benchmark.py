"""VeSMed V7 Step-1 单元测试：冻结 V6 指纹校验、防泄漏审计、打分式子、两遍出入与离线 Replay 闭环。"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from v6.schema import load_all_cards, load_patient_from_case_json, load_v6_vocab
from v7.benchmark_progressive import (
    AgyCLIBackend,
    BenchmarkCaseEntry,
    FileReplayBackend,
    FutureLabTarget,
    LLMBackend,
    LLMCallRecord,
    LLMCallRequest,
    build_clean_vignette,
    build_llm_prompt,
    compute_pairwise_self_disagreement,
    evaluate_suite,
    extract_future_targets,
    format_markdown_report,
    main as benchmark_main,
    parse_llm_json_response,
    score_trajectory_predictions,
    standardized_point_error,
)
from v7.freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest

ROOT = Path(__file__).resolve().parents[2]
PILOT_MANIFEST = ROOT / "v7" / "pilot_practice_manifest.json"
PILOT_PROMPTS = ROOT / "v7" / "pilot_practice_run" / "prompts_bundle.jsonl"


class TestV7Step1FreezeAndBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.cards = load_all_cards(ROOT / "v6" / "cards", cls.vocab)

    def test_01_frozen_v6_manifest_integrity(self) -> None:
        self.assertTrue(DEFAULT_MANIFEST_PATH.exists(), "frozen_v6_manifest.json must exist")
        ok, errs = verify_manifest(DEFAULT_MANIFEST_PATH)
        self.assertTrue(ok, f"Frozen V6 verification failed: {errs}")
        manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertTrue(manifest["v6_code_cards_weights_unchanged_since_ref"])
        self.assertEqual(manifest["counts"]["v6_card_files"], 10)
        self.assertEqual(len(manifest["carried_defects"]), 2)

    def test_02_clean_vignette_zero_leakage(self) -> None:
        """确认构造给 LLM 的 Prompt 不含任何真值病名、PMC ID、确诊段或 cutoff 之后的未来化验值。"""
        case_path = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"
        raw = json.loads(case_path.read_text(encoding="utf-8"))
        pat_full = load_patient_from_case_json(case_path, self.vocab)
        pat_early = load_patient_from_case_json(case_path, self.vocab, cutoff_day=1.0)
        targets = extract_future_targets(pat_full, self.vocab, cutoff_day=1.0, horizon_end_day=9.0)
        self.assertGreater(len(targets), 0)

        vignette = build_clean_vignette(case_path, pat_early, targets, self.vocab, cutoff_day=1.0)
        prompt = build_llm_prompt(vignette, self.cards, targets)

        # 不得泄露论文标识、最终诊断、确诊病原体培养结果或未来 CRP 数值
        forbidden_tokens = [
            raw["source_pmcid"],
            raw["source_pmid"],
            "Streptococcus pneumoniae",
            "rhinovirus",
            "meropenem",
            "day 5: C-reactive protein",
            "day 3: C-reactive protein",
            "= 277",
            "= 87 ",
        ]
        for tok in forbidden_tokens:
            self.assertNotIn(tok, prompt, f"Leakage detected in LLM prompt: {tok!r}")

    def test_03_scoring_formula_exactness_and_missing_penalty(self) -> None:
        """校验标准化单点误差、层级等权聚合、方向命中率、GMFE 以及缺失惩罚。"""
        crp = self.vocab.items["serum_crp"]
        wbc = self.vocab.items["white_blood_cell_count"]
        targets = [
            FutureLabTarget("serum_crp", 3.0, 72.0, 100.0, "mg/L", True, early_last_value=300.0, early_last_day=0.0),
            FutureLabTarget("serum_crp", 5.0, 120.0, 50.0, "mg/L", True, early_last_value=300.0, early_last_day=0.0),
            FutureLabTarget("white_blood_cell_count", 3.0, 72.0, 10.0, "10^9/L", True, early_last_value=20.0, early_last_day=0.0),
        ]

        # 精确命中时误差为 0，方向 100%，GMFE = 1.0
        perfect = {("serum_crp", 3.0): 100.0, ("serum_crp", 5.0): 50.0, ("white_blood_cell_count", 3.0): 10.0}
        s_perf = score_trajectory_predictions(targets, perfect, self.vocab, bathtub_only=True)
        self.assertAlmostEqual(s_perf.ste_mean_item_weighted, 0.0, places=9)
        self.assertAlmostEqual(s_perf.log_items_gmfe, 1.0, places=9)
        self.assertAlmostEqual(s_perf.direction_accuracy, 1.0, places=9)
        self.assertAlmostEqual(s_perf.coverage, 1.0, places=9)

        # 故意缺一项时：覆盖率应下降，且 STE 必须包含缺失惩罚而非静默跳过
        partial = {("serum_crp", 3.0): 100.0, ("serum_crp", 5.0): 50.0}
        s_part = score_trajectory_predictions(targets, partial, self.vocab, bathtub_only=True)
        self.assertAlmostEqual(s_part.coverage, 2.0 / 3.0, places=6)
        self.assertAlmostEqual(s_part.ste_valid_only, 0.0, places=9)
        self.assertGreater(s_part.ste_mean_item_weighted, 0.0)

        # 两遍自身出入精确度校验
        rep1 = {("serum_crp", 3.0): 100.0, ("serum_crp", 5.0): 50.0, ("white_blood_cell_count", 3.0): 10.0}
        rep2 = {("serum_crp", 3.0): 200.0, ("serum_crp", 5.0): 50.0, ("white_blood_cell_count", 3.0): 10.0}
        self_diff = compute_pairwise_self_disagreement(targets, [rep1, rep2], self.vocab, bathtub_only=True)
        expected_crp_item_diff = 0.5 * (standardized_point_error(200.0, 100.0, crp) + 0.0)
        expected_case_diff = 0.5 * (expected_crp_item_diff + 0.0)  # WBC diff is 0
        self.assertAlmostEqual(self_diff, expected_case_diff, places=9)
        self.assertGreater(wbc.healthy_sigma(), 0.0)

    def test_04_file_replay_pipeline_and_verdict_logic(self) -> None:
        """端到端校验 FileReplayBackend：解析原样 JSONL、计算 LLM 两遍出入噪音底与 WIN/LOSS/TIE 判定。"""
        case_path = ROOT / "research" / "liver_slice" / "cases" / "DILI_AZITHROMYCIN_PMC13578465.json"
        pat_full = load_patient_from_case_json(case_path, self.vocab)
        targets = extract_future_targets(pat_full, self.vocab, cutoff_day=1.0, horizon_end_day=7.0)
        entry = BenchmarkCaseEntry(
            path=case_path,
            case_id="DILI_AZITHROMYCIN_PMC13578465",
            true_leaf="dili_hepatocellular",
            true_parent="dili",
            cutoff_day=1.0,
            horizon_end_day=7.0,
        )

        # 构造两遍高度偏离且自身有小幅波动的假 LLM 回放记录
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            replay_file = td_path / "raw_llm_responses.jsonl"
            rows = []
            for cond in ("full_deck", "leave_one_out"):
                for r_idx, scale in ((1, 3.5), (2, 3.8)):
                    pred_labs = {f"{t.item_id}@day{t.day:g}": round(t.true_value * scale, 3) for t in targets}
                    payload = {
                        "decision": "dili_hepatocellular" if cond == "full_deck" else "none_fit",
                        "ranked_candidates": ["dili_hepatocellular"],
                        "p_none_fit": 0.05 if cond == "full_deck" else 0.90,
                        "predicted_labs": pred_labs,
                        "brief_rationale": "synthetic replay fixture",
                    }
                    rows.append({
                        "request_id": f"{entry.case_id}__{cond}__r{r_idx}",
                        "case_id": entry.case_id,
                        "condition": cond,
                        "repeat_idx": r_idx,
                        "model": "gemini-4-neon-high",
                        "backend": "synthetic_fixture",
                        "timestamp_utc": "2026-12-13T00:00:00Z",
                        "raw_response_text": json.dumps(payload),
                        "tool_calls_detected": False,
                    })
            replay_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

            report = evaluate_suite(
                [entry],
                llm_backend=FileReplayBackend(replay_file),
                llm_model="gemini-4-neon-high",
                llm_repeats=2,
                out_dir=td_path / "out",
                verify_freeze=True,
            )
            agg = report["aggregate"]
            self.assertIsNotNone(agg["v6_primary_ste_bathtub_open"])
            self.assertIsNotNone(agg["llm_primary_ste_bathtub"])
            self.assertIsNotNone(agg["llm_primary_noise_floor_bathtub"])
            self.assertGreater(agg["llm_primary_noise_floor_bathtub"], 0.0)
            self.assertEqual(agg["primary_verdict_v6_vs_llm"], "WIN")
            self.assertAlmostEqual(agg["llm_secondary_tpr_reject_out_or_loo"], 1.0, places=6)
            self.assertAlmostEqual(agg["llm_secondary_fpr_reject_in_deck"], 0.0, places=6)

    def test_05_pilot_prompts_bundle_completeness(self) -> None:
        """确认练习集 6 例试跑导出的 prompts_bundle.jsonl 完整（11 条件 × 2 遍 = 22 条）且无工具/泄漏违规。"""
        self.assertTrue(PILOT_MANIFEST.exists())
        self.assertTrue(PILOT_PROMPTS.exists())
        lines = [json.loads(l) for l in PILOT_PROMPTS.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(lines), 22)
        for row in lines:
            self.assertIn("CANDIDATE DISEASE LIST:", row["prompt"])
            self.assertIn("none_fit", row["prompt"])
            self.assertNotIn("PMC", row["prompt"])

    def test_06_json_parser_handles_fenced_blocks(self) -> None:
        raw = 'Here is the result:\n```json\n{"decision": "none_fit", "predicted_labs": {"serum_crp@day3": 42.5}}\n```'
        parsed = parse_llm_json_response(raw)
        self.assertEqual(parsed["decision"], "none_fit")
        self.assertAlmostEqual(parsed["predicted_labs"]["serum_crp@day3"], 42.5)

    def test_07_agy_backend_utf8_flag_format_response_and_no_new_project(self) -> None:
        """核验常规长度走 -p <prompt>、明写 UTF-8、无 --new-project、固定空目录、解析 response 与 denied_actions。"""
        with tempfile.TemporaryDirectory() as td:
            clean_dir = Path(td) / "fixed_empty"
            backend = AgyCLIBackend(timeout_s=60, agy_bin="agy", work_dir=clean_dir)
            jp_prompt = "病名：閉塞性尿路感染症・結石性腎盂腎炎（感染性水腎症） / Obstructive pyelonephritis\nCRP・白血球"
            req = LLMCallRequest(
                request_id="CASE1__full_deck__r1",
                case_id="CASE1",
                condition="full_deck",
                repeat_idx=1,
                model="gemini-4-neon-high",
                prompt=jp_prompt,
                candidate_ids=("bacterial_pneumonia",),
                target_keys=("serum_crp@day3",),
            )

            outer_ok = {
                "response": json.dumps({
                    "decision": "bacterial_pneumonia",
                    "ranked_candidates": ["bacterial_pneumonia"],
                    "p_none_fit": 0.05,
                    "predicted_labs": {"serum_crp@day3": 120.0},
                    "brief_rationale": "典型細菌性肺炎・CRP低下傾向",
                }, ensure_ascii=False),
                "conversation_id": "conv-123",
                "status": "completed",
                "num_turns": 1,
                "usage": {"input_tokens": 500, "output_tokens": 100},
                "denied_actions": [],
            }
            fake_proc = subprocess.CompletedProcess(
                args=["agy"], returncode=0, stdout=json.dumps(outer_ok, ensure_ascii=False), stderr=""
            )

            with mock.patch("v7.benchmark_progressive.subprocess.run", return_value=fake_proc) as m_run:
                rec = backend.invoke(req)

            self.assertIsNone(rec.parse_error)
            self.assertFalse(rec.tool_calls_detected)
            self.assertEqual(rec.parsed_json["decision"], "bacterial_pneumonia")
            self.assertAlmostEqual(rec.parsed_json["predicted_labs"]["serum_crp@day3"], 120.0)

            called_cmd = m_run.call_args.args[0]
            called_kw = m_run.call_args.kwargs
            self.assertNotIn("--new-project", called_cmd)
            self.assertEqual(called_cmd[:3], ["agy", "-p", jp_prompt])
            self.assertIn("--output-format", called_cmd)
            self.assertEqual(called_cmd[called_cmd.index("--output-format") + 1], "json")
            self.assertEqual(called_kw["encoding"], "utf-8")
            self.assertEqual(called_kw["cwd"], str(clean_dir))
            self.assertEqual(called_kw["stdin"], subprocess.DEVNULL)
            self.assertNotIn("input", called_kw)

            # 存在 denied_actions 时必须标记 tool_calls_detected = True
            outer_denied = dict(outer_ok, denied_actions=[{"tool": "read_file"}])
            fake_denied = subprocess.CompletedProcess(
                args=["agy"], returncode=0, stdout=json.dumps(outer_denied, ensure_ascii=False), stderr=""
            )
            with mock.patch("v7.benchmark_progressive.subprocess.run", return_value=fake_denied):
                rec_d = backend.invoke(req)
            self.assertTrue(rec_d.tool_calls_detected)

    def test_08_agy_backend_over_32767_uses_stream_json_without_truncation(self) -> None:
        """核验超长提示词自动切 --input-format stream-json --output-format stream-json，UTF-8 stdin 零截断。"""
        with tempfile.TemporaryDirectory() as td:
            clean_dir = Path(td) / "fixed_empty_long"
            backend = AgyCLIBackend(timeout_s=60, agy_bin="agy", work_dir=clean_dir)
            marker_tail = "TAIL_MARKER_END_・_FINAL"
            long_prompt = ("症状・所見データ行 " * 3500) + marker_tail
            self.assertGreater(len(long_prompt), 32767)

            req = LLMCallRequest(
                request_id="LONG__full_deck__r1",
                case_id="LONG",
                condition="full_deck",
                repeat_idx=1,
                model="gemini-4-neon-high",
                prompt=long_prompt,
                candidate_ids=("viral_pneumonia",),
                target_keys=("serum_crp@day3",),
            )
            stream_stdout = "\n".join([
                json.dumps({"event": "init", "conversation_id": "conv-stream-1", "init": {"model": "gemini-4-neon-high"}}),
                json.dumps({
                    "event": "step_update",
                    "step_update": {"step_type": "agent_response", "text_delta": "{\"decision\":"},
                }),
                json.dumps({
                    "event": "result",
                    "result": {
                        "conversation_id": "conv-stream-1",
                        "status": "SUCCESS",
                        "response": json.dumps({"decision": "viral_pneumonia", "predicted_labs": {"serum_crp@day3": 18.0}}),
                        "denied_actions": [],
                    },
                }),
            ])
            fake_proc = subprocess.CompletedProcess(args=["agy"], returncode=0, stdout=stream_stdout, stderr="")

            with mock.patch("v7.benchmark_progressive.subprocess.run", return_value=fake_proc) as m_run:
                rec = backend.invoke(req)

            self.assertIsNone(rec.parse_error)
            self.assertFalse(rec.tool_calls_detected)
            self.assertEqual(rec.parsed_json["decision"], "viral_pneumonia")

            called_cmd = m_run.call_args.args[0]
            called_kw = m_run.call_args.kwargs
            self.assertNotIn("-p", called_cmd)
            self.assertNotIn("--new-project", called_cmd)
            self.assertEqual(called_cmd[called_cmd.index("--input-format") + 1], "stream-json")
            self.assertEqual(called_cmd[called_cmd.index("--output-format") + 1], "stream-json")
            self.assertEqual(called_kw["encoding"], "utf-8")
            sent_obj = json.loads(called_kw["input"].strip())
            self.assertEqual(sent_obj.get("event"), "user")
            self.assertNotIn("type", sent_obj)
            sent_text = sent_obj["message"]["content"][0]["text"]
            self.assertEqual(sent_text, long_prompt)
            self.assertTrue(sent_text.endswith(marker_tail))

            # 缺 result 事件必须记失败
            no_res_stdout = json.dumps({"event": "init", "conversation_id": "c2"}) + "\n"
            with mock.patch(
                "v7.benchmark_progressive.subprocess.run",
                return_value=subprocess.CompletedProcess(args=["agy"], returncode=0, stdout=no_res_stdout, stderr=""),
            ):
                rec_no_res = backend.invoke(req)
            self.assertIsNotNone(rec_no_res.parse_error)
            self.assertIn("MISSING_RESULT", rec_no_res.parse_error)

            # result.status 不是 SUCCESS 必须记失败
            err_res_stdout = json.dumps({
                "event": "result",
                "result": {"status": "ERROR", "response": "", "error": "bad input"},
            }) + "\n"
            with mock.patch(
                "v7.benchmark_progressive.subprocess.run",
                return_value=subprocess.CompletedProcess(args=["agy"], returncode=0, stdout=err_res_stdout, stderr=""),
            ):
                rec_err = backend.invoke(req)
            self.assertIsNotNone(rec_err.parse_error)
            self.assertIn("STATUS_ERROR", rec_err.parse_error)

    def test_09_agy_backend_rejects_non_empty_work_dir(self) -> None:
        """固定工作目录非空时必须报错，防止悄悄读取残留文件或 AGENTS.md。"""
        with tempfile.TemporaryDirectory() as td:
            dirty_dir = Path(td) / "dirty"
            dirty_dir.mkdir()
            (dirty_dir / "AGENTS.md").write_text("leak", encoding="utf-8")
            backend = AgyCLIBackend(work_dir=dirty_dir)
            req = LLMCallRequest("R1", "C1", "full_deck", 1, "gemini-4-neon-high", "hello", (), ())
            rec = backend.invoke(req)
            self.assertIsNotNone(rec.parse_error)
            self.assertIn("not empty", rec.parse_error)

    def test_10_three_consecutive_failures_abort_and_report_banner_and_nonzero_exit(self) -> None:
        """连续 3 次调用失败立即中止、报表第 1 行明写失败数、CLI 返回非零退出码。"""

        class AlwaysFailBackend(LLMBackend):
            name = "agy"

            def __init__(self) -> None:
                self.calls = 0

            def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
                self.calls += 1
                return LLMCallRecord(
                    request_id=req.request_id,
                    case_id=req.case_id,
                    condition=req.condition,
                    repeat_idx=req.repeat_idx,
                    model=req.model,
                    backend=self.name,
                    timestamp_utc="2026-12-13T00:00:00Z",
                    prompt_sha256="abc",
                    raw_response_text="",
                    parsed_json=None,
                    tool_calls_detected=False,
                    parse_error=f"AGY_EXIT_1: simulated failure #{self.calls}",
                )

        case_a = ROOT / "research" / "liver_slice" / "cases" / "DILI_AZITHROMYCIN_PMC13578465.json"
        case_b = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"
        entries = [
            BenchmarkCaseEntry(case_a, "DILI_AZITHROMYCIN_PMC13578465", "dili_hepatocellular", "dili"),
            BenchmarkCaseEntry(case_b, "PNEUMONIA_BACTERIAL_CAP_PMC13402538", "bacterial_pneumonia", "pneumonia"),
        ]
        fail_backend = AlwaysFailBackend()
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            report = evaluate_suite(
                entries,
                llm_backend=fail_backend,
                llm_repeats=2,
                out_dir=out_dir,
                verify_freeze=True,
                max_consecutive_failures=3,
            )
            # 2 病例 × 2 条件 × 2 遍 = 8 次调用，但连错 3 次必须立刻停在第 3 次！
            self.assertEqual(fail_backend.calls, 3)
            fs = report["llm_failure_summary"]
            self.assertTrue(fs["aborted_early"])
            self.assertEqual(fs["failed_calls"], 3)
            self.assertEqual(fs["failed_cases_count"], 1)
            self.assertEqual(report["aggregate"]["primary_verdict_v6_vs_llm"], "ABORTED_LLM_FAILURES")

            md = format_markdown_report(report)
            first_line = md.splitlines()[0]
            self.assertIn("FAILED / ABORTED", first_line)
            self.assertIn("3 次", first_line)
            self.assertIn("1 例", first_line)

            # 校验 main() 退出码非零（中止返回 2）
            with mock.patch("v7.benchmark_progressive.AgyCLIBackend", return_value=AlwaysFailBackend()):
                rc = benchmark_main([
                    "--case", str(case_a),
                    "--case", str(case_b),
                    "--llm-backend", "agy",
                    "--llm-repeats", "2",
                    "--out-dir", str(Path(td) / "cli_out"),
                ])
            self.assertEqual(rc, 2)

            # 校验单次失败（未触发 3 次中止）也必须在第 1 行写明失败并返回非零退出码 1
            partial_replay = Path(td) / "partial.jsonl"
            pat_full = load_patient_from_case_json(case_a, self.vocab)
            targets = extract_future_targets(pat_full, self.vocab, 1.0, 7.0)
            ok_payload = json.dumps({
                "decision": "dili_hepatocellular",
                "predicted_labs": {f"{t.item_id}@day{t.day:g}": t.true_value for t in targets},
            })
            # 仅写入 r1，缺失 r2 触发 1 次失败
            partial_replay.write_text(
                json.dumps({
                    "request_id": "DILI_AZITHROMYCIN_PMC13578465__full_deck__r1",
                    "raw_response_text": ok_payload,
                    "tool_calls_detected": False,
                }) + "\n",
                encoding="utf-8",
            )
            rc_partial = benchmark_main([
                "--case", str(case_a),
                "--llm-backend", "file_replay",
                "--replay-jsonl", str(partial_replay),
                "--llm-repeats", "2",
                "--out-dir", str(Path(td) / "partial_out"),
            ])
            self.assertEqual(rc_partial, 1)
            md_partial = (Path(td) / "partial_out" / "benchmark_report.md").read_text(encoding="utf-8")
            self.assertIn("WARNING / FAILURES", md_partial.splitlines()[0])
            self.assertIn("1 次失败", md_partial.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
