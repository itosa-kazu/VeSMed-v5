"""实机探测 AgyCLIBackend 超 28,000 字自动切换 stream-json 通道（不丢字、不截断、UTF-8）。

用法（工头人工放行后运行）:
  python -m v7.tools.probe_agy_stream_json --out v7/step2_fix7_run/probe_agy_stream_json_out.json
本地离线自检（不调用 agy）:
  python -m v7.tools.probe_agy_stream_json --dry-run
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from v7.benchmark_progressive import AgyCLIBackend, LLMCallRequest

TAIL_TOKEN = "STREAM_JSON_TAIL_OK_20261213_・_END"


def build_synthetic_long_prompt(min_chars: int = 30500) -> str:
    """构造不含任何病例、超过 Windows 28,000 阈值且含 UTF-8 日文「・」的无害探测提示词。"""
    header = (
        "You are running a transport-integrity probe (no medical cases, no tools).\n"
        "STRICT RULES:\n"
        "1. Do NOT use any tools, do NOT read any files.\n"
        "2. Scroll to the very end of this message and find the exact token after 'FINAL_TAIL_TOKEN:'.\n"
        "3. Reply with ONLY a single valid JSON object: "
        "{\"ok\": true, \"echo_tail_token\": \"<exact token from end>\", \"saw_middle_dot\": true}\n\n"
        "PADDING_START:\n"
    )
    footer = f"\nPADDING_END\nFINAL_TAIL_TOKEN: {TAIL_TOKEN}\n"
    unit = "PADDING_LINE_UTF8_CHECK_・_0123456789_ABCDEFGHIJKLMNOPQRSTUVWXYZ\n"
    needed = max(0, min_chars - len(header) - len(footer))
    repeats = (needed // len(unit)) + 1
    prompt = header + (unit * repeats) + footer
    assert len(prompt) >= min_chars
    return prompt


def run_probe(
    *,
    model: str = "gemini-4-neon-high",
    min_chars: int = 30500,
    agy_cwd: Path | None = None,
    timeout_s: int = 180,
    out_path: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    backend = AgyCLIBackend(timeout_s=timeout_s, work_dir=agy_cwd)
    prompt = build_synthetic_long_prompt(min_chars=min_chars)
    req = LLMCallRequest(
        request_id="PROBE_STREAM_JSON_GT_28000",
        case_id="SYNTHETIC_PROBE",
        condition="stream_json_probe",
        repeat_idx=1,
        model=model,
        prompt=prompt,
        candidate_ids=(),
        target_keys=(),
    )
    cmd, stdin_payload, use_stream_json = backend._build_command_and_stdin(req)

    result: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dry_run": dry_run,
        "model": model,
        "prompt_chars": len(prompt),
        "threshold_chars": backend.MAX_WIN_CMD_CHARS,
        "triggered_stream_json": use_stream_json,
        "cmd": cmd,
        "stdin_chars": len(stdin_payload) if stdin_payload is not None else 0,
        "expected_tail_token": TAIL_TOKEN,
        "work_dir": str(backend.work_dir),
    }

    if not dry_run:
        rec = backend.invoke(req)
        echoed = (rec.parsed_json or {}).get("echo_tail_token") if isinstance(rec.parsed_json, dict) else None
        result["record"] = asdict(rec)
        result["tail_token_matched"] = (echoed == TAIL_TOKEN)
        result["success"] = (
            rec.parse_error is None
            and not rec.tool_calls_detected
            and isinstance(rec.parsed_json, dict)
            and echoed == TAIL_TOKEN
        )
    else:
        stdin_obj = json.loads(stdin_payload.strip()) if stdin_payload else {}
        result["stdin_event_field"] = stdin_obj.get("event")
        result["record"] = None
        result["tail_token_matched"] = None
        result["success"] = bool(
            use_stream_json
            and stdin_payload is not None
            and stdin_obj.get("event") == "user"
            and TAIL_TOKEN in stdin_payload
        )

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Probe AgyCLIBackend >28,000-char stream-json transport.")
    ap.add_argument("--model", type=str, default="gemini-4-neon-high")
    ap.add_argument("--min-chars", type=int, default=30500)
    ap.add_argument("--agy-cwd", type=Path, default=None)
    ap.add_argument("--timeout-s", type=int, default=180)
    ap.add_argument("--out", type=Path, default=Path("v7/step2_fix7_run/probe_agy_stream_json_out.json"))
    ap.add_argument("--dry-run", action="store_true", help="Verify command & stdin payload without invoking agy")
    args = ap.parse_args(argv)

    res = run_probe(
        model=args.model,
        min_chars=args.min_chars,
        agy_cwd=args.agy_cwd,
        timeout_s=args.timeout_s,
        out_path=args.out if not args.dry_run else None,
        dry_run=args.dry_run,
    )
    print(json.dumps({k: v for k, v in res.items() if k != "record"}, indent=2, ensure_ascii=False))
    if not args.dry_run and res.get("record"):
        rec = res["record"]
        print(f"parse_error={rec['parse_error']} | tool_calls={rec['tool_calls_detected']} | tail_matched={res['tail_token_matched']} | elapsed_ms={rec['elapsed_ms']}")
    return 0 if res.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
