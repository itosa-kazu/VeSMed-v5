"""Small model directories for the flux / integration tests (fixtures only; no medical content)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import _config
from v8 import background_schema
from v8.flux_compile import load
from v8.names import Place

AXIS = "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n"


class Model:
    """Cells (with their population entry) plus mechanism files, written as the convention says."""

    def __init__(self) -> None:
        self.cells: list[str] = []
        self.pops: list[str] = []
        self.files: dict[str, str] = {}

    def cell(self, name: str, scale: str = "linear", category: str = "concentration", mean: float = 1.0,
             absent: bool = False, extinction: float | None = None) -> "Model":
        extra = ", absent_by_default: true" if absent else ""
        extra += "" if extinction is None else f", extinction_log: {extinction!r}"
        self.cells.append(f"  - {{name: {name}, name_ja: セル, name_en: Cell, unit: u, scale: {scale}, "
                          f"category: {category}{extra}}}\n")
        if not absent:
            self.pops.append(f"    - {{name: {name}, mean: {mean!r}, sd: 0.0}}\n")
        return self

    def mech(self, fluxes: str, written: list[str] | None, file: str = "mechanisms/m.yaml",
             head: str = "") -> "Model":
        text = "module_id: m\n" + head
        if written is not None:
            text += "variables_written:" + ("".join(f"\n  - {w}" for w in written) or " []") + "\n"
        self.files[file] = text + "fluxes:\n" + fluxes
        return self

    def bg(self, text: str, file: str = "background_mechanisms/b.yaml") -> "Model":
        """A background file, written as given (after a module_id line)."""
        self.files[file] = "module_id: b\n" + text
        return self

    def load_all(self):
        """Cells, population, fluxes and background, checked and compiled (background_schema.load)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            self.write(root)
            return background_schema.load(root)

    def write(self, root: Path) -> None:
        files = dict(self.files)
        files["patient_schema/cells.yaml"] = "module_id: cells\nvariables:\n" + "".join(self.cells)
        files["patient_schema/pop.yaml"] = ("population:\n  reference_age_years: 20.0\n  axes:\n" + AXIS +
                                            "  variables:\n" + ("".join(self.pops) or "    []\n"))
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(text.encode("utf-8"))
        _config.write(root)   # 约定 0.1: model_config.yaml (unless a test wrote its own)

    def load(self, inputs: list[str] | None = None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            self.write(root)
            given = None if inputs is None else {n: Place("(test)", None, "") for n in inputs}
            return load(root, inputs=given)


def problems(loaded) -> list[str]:
    return [p.text() for p in loaded.problems]
