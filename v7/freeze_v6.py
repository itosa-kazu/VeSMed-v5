"""Freeze现版 V6（代码、疾病卡、器官权重、词表与适配器）并生成/校验逐文件 SHA256 清单。

用法:
  python -m v7.freeze_v6 --write      # 生成/核验 v7/frozen_v6_manifest.json
  python -m v7.freeze_v6 --verify     # 校验磁盘上全部冻结文件与 manifest 逐字节一致
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST_PATH = Path(__file__).resolve().parent / "frozen_v6_manifest.json"

FROZEN_GLOBS: tuple[str, ...] = (
    "v6/*.py",
    "v6/cards/*.json",
    "v6/weights/*.json",
    "v6/orderable_assays.json",
    "v6/README.md",
    "v6/rust_core/Cargo.toml",
    "v6/rust_core/pyproject.toml",
    "v6/rust_core/src/*.rs",
    "vocab/core_vocab.json",
    "vocab/vocab.py",
    "engine/adapter.py",
    "engine/schema.py",
)

KNOWN_CARRIED_DEFECTS: list[dict[str, Any]] = [
    {
        "id": "V6-DEFECT-1",
        "title": "Continuous focal readouts ignore lag_h (dead field on 100/110 card entries)",
        "locations": [
            "v6/fast_kernel.py:640-643",
            "v6/inference.py:1205-1208",
        ],
        "contrast_working_binary_locations": [
            "v6/fast_kernel.py:604-607",
            "v6/inference.py:1185-1188",
        ],
        "example": "v6/cards/legionella_pneumonia.json:389-398 (serum_sodium lag_h=12.0 unused)",
        "policy": "Frozen intentionally as-is in Step 1 baseline; to be fixed as a separate audited commit at the start of Step 2.",
    },
    {
        "id": "V6-DEFECT-2",
        "title": "Non-log-scale continuous focal readouts are not clipped to physiological bounds",
        "locations": [
            "v6/fast_kernel.py:654-655",
        ],
        "policy": "Frozen intentionally as-is in Step 1 baseline; to be fixed as a separate audited commit at the start of Step 2.",
    },
]


def _git_output(args: list[str]) -> str:
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def _collect_file_hashes() -> dict[str, dict[str, Any]]:
    targets: set[Path] = set()
    for pat in FROZEN_GLOBS:
        targets.update(ROOT.glob(pat))
    files_map: dict[str, dict[str, Any]] = {}
    for p in sorted(targets, key=lambda x: x.relative_to(ROOT).as_posix()):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        data = p.read_bytes()
        files_map[rel] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }
    return files_map


def _digest_subset(files_map: dict[str, dict[str, Any]], keys: list[str]) -> str:
    lines = [f"{k}:{files_map[k]['sha256']}" for k in sorted(keys)]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def build_manifest() -> dict[str, Any]:
    head_commit = _git_output(["rev-parse", "HEAD"])
    head_short = _git_output(["rev-parse", "--short", "HEAD"])
    ref_baseline = "093deb9"
    diff_v6_since_ref = [
        line.strip()
        for line in _git_output(["diff", "--name-only", f"{ref_baseline}..HEAD", "--", "v6/"]).splitlines()
        if line.strip()
    ]
    files_map = _collect_file_hashes()

    v6_code_keys = [k for k in files_map if k.startswith("v6/") and (k.endswith(".py") or k.startswith("v6/rust_core/"))]
    v6_card_keys = [k for k in files_map if k.startswith("v6/cards/")]
    v6_weight_keys = [k for k in files_map if k.startswith("v6/weights/") or k == "v6/orderable_assays.json"]
    v6_core_keys = [k for k in files_map if k.startswith("v6/") and k != "v6/README.md"]
    vocab_adapter_keys = [k for k in files_map if k.startswith("vocab/") or k.startswith("engine/")]

    return {
        "schema_version": "1.0",
        "frozen_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseline_name": "v6_frozen_pre_v7_step1",
        "git_head_commit": head_commit,
        "git_head_short": head_short,
        "v6_readme_reference_commit": ref_baseline,
        "v6_files_changed_between_ref_and_head": diff_v6_since_ref,
        "v6_code_cards_weights_unchanged_since_ref": (diff_v6_since_ref == ["v6/README.md"] or diff_v6_since_ref == []),
        "summary_digests": {
            "v6_core_code_cards_weights_sha256": _digest_subset(files_map, v6_core_keys),
            "v6_code_sha256": _digest_subset(files_map, v6_code_keys),
            "v6_cards_sha256": _digest_subset(files_map, v6_card_keys),
            "v6_weights_sha256": _digest_subset(files_map, v6_weight_keys),
            "vocab_and_adapter_sha256": _digest_subset(files_map, vocab_adapter_keys),
            "full_manifest_bundle_sha256": _digest_subset(files_map, list(files_map.keys())),
        },
        "counts": {
            "total_files": len(files_map),
            "v6_code_files": len(v6_code_keys),
            "v6_card_files": len(v6_card_keys),
            "v6_weight_and_assay_files": len(v6_weight_keys),
            "vocab_and_adapter_files": len(vocab_adapter_keys),
        },
        "carried_defects": KNOWN_CARRIED_DEFECTS,
        "files": files_map,
    }


def verify_manifest(manifest_path: Path = DEFAULT_MANIFEST_PATH) -> tuple[bool, list[str]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    expected_files: dict[str, dict[str, Any]] = manifest["files"]

    current_files = _collect_file_hashes()
    for rel, meta in expected_files.items():
        if rel not in current_files:
            errors.append(f"MISSING: {rel}")
            continue
        if current_files[rel]["sha256"] != meta["sha256"]:
            errors.append(
                f"MODIFIED: {rel} expected={meta['sha256'][:16]} actual={current_files[rel]['sha256'][:16]}"
            )
    extra = sorted(set(current_files.keys()) - set(expected_files.keys()))
    for rel in extra:
        errors.append(f"UNTRACKED_NEW_FROZEN_SCOPE_FILE: {rel}")

    return len(errors) == 0, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Freeze or verify V6 baseline SHA256 manifest.")
    ap.add_argument("--write", action="store_true", help="Generate and write frozen_v6_manifest.json")
    ap.add_argument("--verify", action="store_true", help="Verify current files match frozen_v6_manifest.json")
    ap.add_argument("--path", type=Path, default=DEFAULT_MANIFEST_PATH, help="Manifest JSON path")
    args = ap.parse_args(argv)

    if args.write:
        manifest = build_manifest()
        args.path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote freeze manifest to {args.path}")
        print(f"  HEAD: {manifest['git_head_short']} ({manifest['git_head_commit']})")
        print(f"  Diff v6/ since {manifest['v6_readme_reference_commit']}: {manifest['v6_files_changed_between_ref_and_head']}")
        print(f"  v6_core_sha256:   {manifest['summary_digests']['v6_core_code_cards_weights_sha256']}")
        print(f"  full_bundle_sha:  {manifest['summary_digests']['full_manifest_bundle_sha256']}")
        print(f"  total_files:      {manifest['counts']['total_files']}")

    if args.verify or not args.write:
        ok, errs = verify_manifest(args.path)
        if not ok:
            print("FREEZE VERIFICATION FAILED:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print(f"FREEZE VERIFICATION OK: {args.path} matches all frozen files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
