"""Print one digest over everything v8 derives from a model directory (used by test_determinism)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from v8 import manifest
from v8.names import NameTable, Place
from v8.problems import render
from v8.yaml_load import YMap, YSeq, canonical_bytes, load_tree


def digest(root: Path) -> str:
    h = hashlib.sha256()
    for parser in ("auto", "python"):
        tree = load_tree(root, parser=parser)
        names = NameTable()
        for display in sorted(tree.docs):
            doc = tree.docs[display]
            h.update(display.encode() + b"\0" + (b"-" if doc is None else canonical_bytes(doc)))
            if isinstance(doc, YMap) and isinstance(doc.get("variables"), YSeq):
                for i, item in enumerate(doc["variables"]):
                    if isinstance(item, YMap):
                        names.add("variable", item.get("name"), Place(display, item.line, f"variables[{i}]"))
        h.update(render(tree.problems + names.problems()).encode())
        h.update(repr(sorted(names.index("variable").items())).encode())
    h.update(manifest.dumps(manifest.build(root)))
    return h.hexdigest()


if __name__ == "__main__":
    print(digest(Path(sys.argv[1])))
