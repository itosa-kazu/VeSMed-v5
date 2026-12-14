"""Fingerprints: sha256 of every model file's bytes and of every v8 code file's bytes.

The manifest holds one digest per file plus one combined digest for the model
files and one for the code.  Comparing a saved manifest with the files on disk
says which file changed, appeared or disappeared.  Digests are over the exact
bytes on disk (``.gitattributes`` keeps those bytes equal to what git stores).

    python -m v8.manifest <model dir> --write <manifest.json>
    python -m v8.manifest <model dir> --check <manifest.json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .yaml_load import list_files

CODE_ROOT = Path(__file__).resolve().parent
MANIFEST_NAME = "model_manifest.json"


def file_digests(root: Path, skip: frozenset[str] = frozenset()) -> dict[str, str]:
    """Relative POSIX path -> sha256 of the file's bytes, for every file under ``root``."""
    root = Path(root)
    out = {}
    for path in list_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in skip or "__pycache__" in path.relative_to(root).parts:
            continue
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def combined(digests: dict[str, str]) -> str:
    """One digest over (path, digest) pairs in path order."""
    h = hashlib.sha256()
    for rel in sorted(digests):
        h.update(f"{rel}\t{digests[rel]}\n".encode("utf-8"))
    return h.hexdigest()


def build(model_root: Path, code_root: Path = CODE_ROOT) -> dict:
    model = file_digests(model_root)
    code = file_digests(code_root, skip=frozenset({MANIFEST_NAME}))
    return {"model_files": model, "model_combined": combined(model),
            "code_files": code, "code_combined": combined(code)}


def dumps(manifest: dict) -> bytes:
    return (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")


def _diff_files(label: str, saved: dict[str, str], now: dict[str, str]) -> list[str]:
    out = []
    for rel in sorted(set(saved) | set(now)):
        if rel not in now:
            out.append(f"{label} {rel}: 清单里有，现在没有了")
        elif rel not in saved:
            out.append(f"{label} {rel}: 清单里没有，是新多出来的")
        elif saved[rel] != now[rel]:
            out.append(f"{label} {rel}: 内容变了（清单 {saved[rel]}，现在 {now[rel]}）")
    return out


def compare(saved: dict, now: dict) -> list[str]:
    """Empty when nothing changed; otherwise one line per changed file, model first."""
    return (_diff_files("模型文件", saved["model_files"], now["model_files"])
            + _diff_files("代码文件", saved["code_files"], now["code_files"]))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.manifest")
    ap.add_argument("model_root", type=Path)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", type=Path)
    group.add_argument("--check", type=Path)
    args = ap.parse_args(argv)
    now = build(args.model_root)
    if args.write:
        args.write.write_bytes(dumps(now))
        print(f"模型 {now['model_combined']}  代码 {now['code_combined']}")
        return 0
    changes = compare(json.loads(args.check.read_bytes()), now)
    if not changes:
        print(f"与清单对得上：模型 {now['model_combined']}  代码 {now['code_combined']}")
        return 0
    print("与清单对不上：")
    for line in changes:
        print(f"  {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
