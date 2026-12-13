"""VeSMed V7 假病块三档测速脚本（第九节第 4 条：10×24、2,000×1,000、20,000×1,000）。

在填任何临床块之前，用随机权重、同形状稀疏块量每例粗筛/细算/总用时及峰值内存；
并同步对比朴素逐子块循环（use_batched_mech=False）与打包 3D 张量（use_batched_mech=True）的耗时差异。

用法:
  python -m v7.benchmark_speed --out-dir v7/step2_engine_run
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import json
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from v6.schema import load_v6_vocab

from .benchmark_progressive import load_case_entries, load_early_patient_with_result_delay
from .engine_blocks import build_random_system
from .engine_forward import CompiledMechanismBank
from .engine_inference import CoarseScreener, infer_v7

ROOT = Path(__file__).resolve().parents[1]
PILOT_MANIFEST = ROOT / "v7" / "pilot_practice_manifest.json"


def _get_process_memory_mb() -> tuple[float | None, float | None]:
    """读取当前进程真实工作集内存 RSS 与历史峰值 Peak RSS (MB)，Windows 下通过 ctypes 调 psapi，零第三方依赖。"""
    if sys.platform != "win32":
        return None, None
    try:
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), ctypes.c_ulong]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_bool
        handle = k32.GetCurrentProcess()
        ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
        if ok:
            return (
                round(counters.WorkingSetSize / (1024.0 * 1024.0), 2),
                round(counters.PeakWorkingSetSize / (1024.0 * 1024.0), 2),
            )
    except Exception:
        return None, None
    return None, None


def _run_tier(
    *,
    tier_name: str,
    n_diseases: int,
    state_dim: int,
    patients: list[Any],
    vocab: Any,
    top_k_coarse: int = 32,
    top_k_fine: int = 8,
    use_batched_mech: bool = True,
    mech_dtype: str | None = None,
    seed: int = 20261213,
) -> dict[str, Any]:
    gc.collect()
    rss_before, _ = _get_process_memory_mb()

    # 构建系统与索引期间不挂 tracemalloc 以免扭曲真实耗时；结束后另用 1 例短探针量单次推理 Python 堆峰值，
    # 系统静态常驻内存同时以真实进程 RSS 增量（含 NumPy C 缓冲）报告。
    t_build0 = time.perf_counter()
    system = build_random_system(
        vocab,
        state_dim=state_dim,
        n_diseases=n_diseases,
        seed=seed,
        subblock_write_width=6,
        enable_focal_heads_per_disease=2,
    )
    sys_build_ms = round((time.perf_counter() - t_build0) * 1000.0, 2)

    screener = CoarseScreener.build(system, vocab)
    compiled = CompiledMechanismBank.compile(system.mechanism_block.subblocks, system.manual.dt_h) if use_batched_mech else None

    per_case_timings: list[dict[str, Any]] = []
    for pat in patients:
        res = infer_v7(
            system,
            pat,
            vocab,
            screener=screener,
            compiled_mech=compiled,
            top_k_coarse=top_k_coarse,
            top_k_fine=top_k_fine,
            onset_grid_h=(-96.0, -48.0, -24.0, -6.0),
            severity_grid=(0.6, 1.0, 1.6),
            host_z_grid=(-0.75, 0.0, 0.75),
            use_batched_mech=use_batched_mech,
            mech_dtype=mech_dtype,
        )
        per_case_timings.append({
            "case_id": pat.case_id,
            **res.timing_ms,
        })

    rss_after, rss_peak = _get_process_memory_mb()
    # 单独测单次推理的 Python 堆瞬时峰值（不影响上面的真实计时；朴素对照组仅测速不额外挂 tracemalloc）
    if use_batched_mech:
        tracemalloc.start()
        _ = infer_v7(
            system,
            patients[0],
            vocab,
            screener=screener,
            compiled_mech=compiled,
            top_k_coarse=top_k_coarse,
            top_k_fine=top_k_fine,
            onset_grid_h=(-96.0, -48.0, -24.0, -6.0),
            severity_grid=(0.6, 1.0, 1.6),
            host_z_grid=(-0.75, 0.0, 0.75),
            use_batched_mech=True,
            mech_dtype=mech_dtype,
        )
        cur_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    else:
        cur_mem, peak_mem = 0, 0

    coarse_arr = [r["coarse_ms"] for r in per_case_timings]
    fine_arr = [r["fine_forward_ms"] + r["likelihood_ms"] + r["unknown_ms"] for r in per_case_timings]
    total_arr = [r["total_ms"] for r in per_case_timings]

    n_params_pat = system.patient_block.n_params()
    n_params_mech = system.mechanism_block.n_params()
    n_params_read = system.readout_block.n_params()
    sample_dis = next(iter(system.disease_blocks.values()))
    n_params_one_dis = sample_dis.n_params()

    rss_delta = round(rss_after - rss_before, 2) if (rss_after is not None and rss_before is not None) else None
    print(
        f"[speed] {tier_name}: mean={float(np.mean(total_arr)):.1f} ms "
        f"(coarse={float(np.mean(coarse_arr)):.2f}, fine={float(np.mean(fine_arr)):.1f}) "
        f"| RSS={rss_after} MB (delta={rss_delta} MB, peak={rss_peak} MB) | py_infer_peak={peak_mem/(1024*1024):.1f} MB",
        flush=True,
    )

    return {
        "tier_name": tier_name,
        "n_diseases": n_diseases,
        "state_dim": state_dim,
        "n_mech_subblocks": len(system.mechanism_block.subblocks),
        "top_k_coarse": min(top_k_coarse, n_diseases),
        "top_k_fine": min(top_k_fine, min(top_k_coarse, n_diseases)),
        "use_batched_mech": use_batched_mech,
        "system_build_ms": sys_build_ms,
        "screener_build_ms": screener.build_ms,
        "params_summary": {
            "patient_block": n_params_pat,
            "mechanism_block": n_params_mech,
            "readout_block": n_params_read,
            "one_disease_block": n_params_one_dis,
            "all_disease_blocks": n_params_one_dis * n_diseases,
            "total_system_params": n_params_pat + n_params_mech + n_params_read + n_params_one_dis * n_diseases,
        },
        "n_cases_timed": len(patients),
        "coarse_ms_mean": round(float(np.mean(coarse_arr)), 2),
        "coarse_ms_median": round(float(np.median(coarse_arr)), 2),
        "fine_ms_mean": round(float(np.mean(fine_arr)), 2),
        "fine_ms_median": round(float(np.median(fine_arr)), 2),
        "total_ms_mean": round(float(np.mean(total_arr)), 2),
        "total_ms_median": round(float(np.median(total_arr)), 2),
        "total_ms_max": round(float(np.max(total_arr)), 2),
        "tracemalloc_infer_peak_mb": round(peak_mem / (1024.0 * 1024.0), 2),
        "tracemalloc_infer_current_mb": round(cur_mem / (1024.0 * 1024.0), 2),
        "process_rss_before_mb": rss_before,
        "process_rss_after_mb": rss_after,
        "process_rss_delta_mb": rss_delta,
        "process_rss_peak_mb": rss_peak,
        "per_case": per_case_timings,
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="V7 3-tier synthetic speed benchmark (10x24, 2000x1000, 20000x1000).")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step2_engine_run")
    ap.add_argument("--top-k", type=int, default=32)
    args = ap.parse_args(argv)

    vocab = load_v6_vocab()
    entries = load_case_entries(manifest_path=PILOT_MANIFEST)
    patients = [load_early_patient_with_result_delay(e.path, vocab, e.cutoff_day)[0] for e in entries]

    # 换设计前后实测对比（2,000 病 × 1,000 格，取第 1 例做 apples-to-apples 对比）：
    # 1) 换前基线 A：朴素逐子块 Python 循环 + 全量平铺 Top-32 × G=36（实测前 4 病按 8 倍外推或直接跑 1 例 2-step）
    #    为了零外推、全部真实计时，直接对第 1 例跑：
    #    - naive_loop_flat_top32：朴素逐子块循环，平铺 Top-32×36
    #    - batched_f64_flat_top32：打包 BLAS matmul (float64)，平铺 Top-32×36
    #    - final_batched_f32_2step：最终设计（打包 BLAS matmul + (L,D,G) 布局 + 预计算 FiLM + 直写 + D>=256 float32 SIMD + 两步细算 Top-32×6 -> Top-8×36）
    naive_probe = _run_tier(
        tier_name="before_naive_loop_flat32_1case",
        n_diseases=2000,
        state_dim=1000,
        patients=patients[:1],
        vocab=vocab,
        top_k_coarse=args.top_k,
        top_k_fine=args.top_k,
        use_batched_mech=False,
        mech_dtype="float64",
    )
    mid_f64_flat_probe = _run_tier(
        tier_name="mid_blas_f64_flat32_1case",
        n_diseases=2000,
        state_dim=1000,
        patients=patients[:1],
        vocab=vocab,
        top_k_coarse=args.top_k,
        top_k_fine=args.top_k,
        use_batched_mech=True,
        mech_dtype="float64",
    )

    tiers = [
        _run_tier(
            tier_name="tier1_10d_24s",
            n_diseases=10,
            state_dim=24,
            patients=patients,
            vocab=vocab,
            top_k_coarse=args.top_k,
            top_k_fine=8,
            use_batched_mech=True,
        ),
        _run_tier(
            tier_name="tier2_2000d_1000s",
            n_diseases=2000,
            state_dim=1000,
            patients=patients,
            vocab=vocab,
            top_k_coarse=args.top_k,
            top_k_fine=8,
            use_batched_mech=True,
        ),
        _run_tier(
            tier_name="tier3_20000d_1000s",
            n_diseases=20000,
            state_dim=1000,
            patients=patients,
            vocab=vocab,
            top_k_coarse=args.top_k,
            top_k_fine=8,
            use_batched_mech=True,
        ),
    ]

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hard_limit_ms": 60000.0,
        "spec_targets_ms": {
            "tier1_10d_24s": 150.0,
            "tier2_2000d_1000s": 2000.0,
            "tier3_20000d_1000s": 5000.0,
        },
        "design_swap_comparison_2000d_1000s": {
            "before_naive_loop_flat32": naive_probe,
            "mid_blas_f64_flat32": mid_f64_flat_probe,
            "after_final_2step_f32_case0_ms": tiers[1]["per_case"][0]["total_ms"],
            "after_final_2step_f32_mean_ms": tiers[1]["total_ms_mean"],
            "speedup_vs_naive_case0": round(naive_probe["total_ms_mean"] / max(tiers[1]["per_case"][0]["total_ms"], 1e-6), 2),
        },
        "tiers": tiers,
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "speed_benchmark.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# VeSMed V7 假病块三档测速报告",
        "",
        f"- 生成时间 (UTC)：`{summary['generated_at_utc']}`",
        f"- 跑不动红线：单病例总用时 > `60,000 ms`（SPEC 目标线：10×24 `<150ms`、2,000×1,000 `<2,000ms`、20,000×1,000 `<5,000ms`）",
        f"- 换设计对比（2,000 病 × 1,000 格，同一第 1 例）：朴素逐子块循环平铺 Top-{args.top_k} `{naive_probe['total_ms_mean']:.1f} ms` → 打包 BLAS `float64` 平铺 `{mid_f64_flat_probe['total_ms_mean']:.1f} ms` → 最终设计（BLAS + 预计算 FiLM + 直写 + `float32` SIMD + 两步细算 Top-32×6→Top-8×36）`{tiers[1]['per_case'][0]['total_ms']:.1f} ms`（总加速 `{summary['design_swap_comparison_2000d_1000s']['speedup_vs_naive_case0']}×`）",
        "",
        "| 档位 | 病数 × 格数 | 机制子块数 | 粗筛均值 (ms) | 细算均值 (ms) | 总用时均值 / 最大 (ms) | 单例推理堆峰值 (MB) | 进程 RSS / 峰值 (MB) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tiers:
        lines.append(
            f"| `{t['tier_name']}` | `{t['n_diseases']} × {t['state_dim']}` | {t['n_mech_subblocks']} | "
            f"{t['coarse_ms_mean']:.2f} | {t['fine_ms_mean']:.2f} | {t['total_ms_mean']:.1f} / {t['total_ms_max']:.1f} | "
            f"{t['tracemalloc_infer_peak_mb']:.1f} | {t['process_rss_after_mb']} / {t['process_rss_peak_mb']} |"
        )
    md = "\n".join(lines) + "\n"
    (args.out_dir / "speed_benchmark.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
