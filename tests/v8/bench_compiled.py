"""The design bench's fake system (bench_v8.py, no medical content) written as model files, then read,
checked, compiled and walked by v8: 50 years chronic + 7 days acute.  Prints seconds; sets no pass mark.

Shape kept from bench_v8: 45 % log cells, 10 % 0-to-1 cells, 45 % signed cells; time constants log-uniform
3 minutes .. 23 years, 5 % nearly fixed (1e6 h); about 4 fluxes per cell with 0-2 sigmoid gates; a
target_equilibrium per cell (30 % gated); 1 % of the log cells are absent loads, seeded at year 50, cleared
by three immune fluxes and, from 24 h on, by a treatment input; an exposure input pushes 3 % of the slow
cells from year 18 to 50.

With --algebra (batch 3; drawn from a second random stream, so the system without it is byte-for-byte the
same as before): one small network per 45 cells as in bench_v8 (24 inputs through tanh, two hidden layers
silu / tanh of width 16, 8 rate_per_h outputs onto signed or log cells, scaled by 0.2 / tau of the cell
they write); one derived quantity per 20 cells (formulas over 2-4 cells, every third also reading an
earlier derived quantity, every fifth a product form), read by one extra flux each (weight up to 0.2 / tau)
and by 4 inputs of every network.

python tests/v8/bench_compiled.py N [--seed 0] [--solver lu|gmres] [--jacobian difference|analytic]
                                    [--algebra] [--keep DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from v8 import absent, integrate  # noqa: E402
from v8.flux_compile import HOURS_PER_YEAR, load  # noqa: E402
from v8.integrate import Change  # noqa: E402


def g(v: float) -> str:
    return repr(float(v))


def write_model(root: Path, n: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    kind = rng.choice(3, size=n, p=[0.45, 0.10, 0.45])            # 0 log, 1 fraction, 2 signed
    tau = np.exp(rng.uniform(np.log(0.05), np.log(2e5), n))
    tau[rng.random(n) < 0.05] = 1e6
    base = np.where(kind == 0, np.exp(rng.normal(0, 4, n)),
                    np.where(kind == 1, rng.uniform(0.1, 0.9, n), rng.normal(0, 0.3, n)))
    logs = np.flatnonzero(kind == 0)
    loads = rng.choice(logs, size=max(3, n // 100), replace=False)
    is_load = np.zeros(n, bool)
    is_load[loads] = True
    name = [f"b{i % 11}.c{i:05d}" for i in range(n)]
    stored = np.where(kind == 0, np.log(np.abs(base)), base)

    def signal(j: int) -> float:          # bench_v8 reads ln(x/base) for log cells, x otherwise
        return stored[j] if kind[j] == 0 else 0.0

    def gate(j: int) -> str:
        return (f"{{var: {name[j]}, transform: sigmoid, midpoint: {g(signal(j) + rng.normal(0, 0.7))}, "
                f"slope: {g(np.exp(rng.normal(0.3, 0.3)) * (1 if rng.random() < 0.5 else -1))}}}")

    cells, pops, fluxes = [], [], []
    for i in range(n):
        scale, cat = (("log", "load" if is_load[i] else "concentration"), ("linear", "fraction"),
                      ("signed", "balance"))[kind[i]]
        extra = f", absent_by_default: true, extinction_log: {g(stored[i] - 25.0)}" if is_load[i] else ""
        cells.append(f"  - {{name: {name[i]}, name_ja: セル, name_en: Cell, unit: u, scale: {scale}, "
                     f"category: {cat}{extra}}}\n")
        if not is_load[i]:
            pops.append(f"    - {{name: {name[i]}, mean: {g(stored[i])}, sd: 0.0}}\n")
            gates = f", gates: [{gate(int(rng.integers(0, n)))}]" if rng.random() < 0.3 else ""
            space = ", space: physical" if kind[i] == 0 else ""
            fluxes.append(f"  - {{target: {name[i]}, role: target_equilibrium, tau_h: {g(tau[i])}, "
                          f"base: {g(base[i])}{space}{gates}}}\n")
    for _ in range(4 * n):
        t = int(rng.integers(0, n))
        if is_load[t]:
            continue
        src = (t + 11 * int(rng.integers(-40, 41))) % n if rng.random() < 0.8 else int(rng.integers(0, n))
        src = (src + 11) % n if src == t else src
        k = 1.0 / tau[t] * rng.uniform(0.05, 0.3) / 4
        ka, kc = np.exp(rng.normal(0, 0.3)), signal(src) + rng.normal(0, 0.5)
        if kind[t] == 2:
            kern = ("linear", "softplus", "sigmoid", "tanh")[int(rng.integers(0, 4))]
        else:
            kern = ("softplus", "sigmoid")[int(rng.integers(0, 2))]
        params = {"linear": f"center: {g(kc)}, scale: {g(ka)}", "softplus": f"threshold: {g(kc)}, slope: {g(ka)}",
                  "sigmoid": f"midpoint: {g(kc)}, slope: {g(ka)}", "tanh": f"center: {g(kc)}, scale: {g(ka)}"}[kern]
        gl = [gate(int(rng.integers(0, n))) for _ in range(int(rng.integers(0, 3)))]
        produce = rng.random() < 0.6
        if kind[t] == 0:
            role, w, space = ("production", k * base[t], ", space: physical") if produce else ("clearance", k, "")
        elif kind[t] == 1:
            role, w, space = ("production" if produce else "clearance"), k, ""
            gl.append(f"{{var: {name[t]}, transform: {'one_minus' if produce else 'linear'}}}")
        else:
            role, w, space = "signed_rate", k * (1 if produce else -1), ""
        gates = f", gates: [{', '.join(gl)}]" if gl else ""
        fluxes.append(f"  - {{target: {name[t]}, role: {role}, source: {name[src]}, kernel: {kern}, {params}, "
                      f"weight: {g(w)}{space}{gates}}}\n")
    for j in loads:
        fluxes.append(f"  - {{target: {name[j]}, role: signed_rate, weight: {g(rng.uniform(0.1, 0.4))}}}\n")
        for _ in range(3):
            s = int(rng.integers(0, n))
            fluxes.append(f"  - {{target: {name[j]}, role: clearance, source: {name[s]}, kernel: sigmoid, "
                          f"midpoint: {g(signal(s))}, slope: 1.0, weight: {g(rng.uniform(0.02, 0.08))}}}\n")
        fluxes.append(f"  - {{target: {name[j]}, role: clearance, weight: {g(rng.uniform(0.2, 0.6))}, "
                      f"gates: [{{var: input.bench_abx, transform: linear}}]}}\n")
    slow = np.flatnonzero((tau > 1000) & ~is_load)
    for j in rng.choice(slow, size=max(3, len(slow) * 3 // 100), replace=False):
        k = rng.uniform(1e-5, 5e-5) if tau[j] >= 1e6 else rng.uniform(0.5, 3.0) / tau[j]
        if kind[j] == 0:
            fluxes.append(f"  - {{target: {name[j]}, role: production, weight: {g(k * base[j])}, space: physical, "
                          f"gates: [{{var: bg.bench_exposure, transform: linear}}]}}\n")
        elif kind[j] == 1:
            fluxes.append(f"  - {{target: {name[j]}, role: production, weight: {g(k)}, gates: [{{var: "
                          f"bg.bench_exposure, transform: linear}}, {{var: {name[j]}, transform: one_minus}}]}}\n")
        else:
            fluxes.append(f"  - {{target: {name[j]}, role: signed_rate, weight: {g(k)}, "
                          f"gates: [{{var: bg.bench_exposure, transform: linear}}]}}\n")
    written = sorted(set(name[i] for i in range(n)))
    files = {
        "patient_schema/cells.yaml": "module_id: bench_cells\nvariables:\n" + "".join(cells),
        "patient_schema/population.yaml": ("population:\n  reference_age_years: 20.0\n  axes:\n"
                                           "    - {axis_id: ax_bench, name_ja: 軸, name_en: Axis}\n  variables:\n"
                                           + "".join(pops)),
        "mechanisms/bench.yaml": ("module_id: bench_mech\nvariables_written:\n" + "".join(f"  - {w}\n" for w in written)
                                  + "fluxes:\n" + "".join(fluxes)),
        "background_mechanisms/bench_inputs.yaml": ("background_inputs:\n  - {name: bg.bench_exposure, name_ja: 曝露, "
                                                    "name_en: Exposure}\n"),
        "treatments/bench_treatment.yaml": "treatments:\n  - {treatment_id: bench_abx, name_ja: 治療, name_en: Treatment}\n",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))
    return {"start": {name[i]: float(stored[i]) for i in range(n) if not is_load[i]},
            "seeds": {name[j]: float(stored[j] - 3.0) for j in loads}, "files_bytes": sum(len(t) for t in files.values())}


def write_algebra(root: Path, n: int, seed: int) -> None:
    """Derived quantities and small networks on top of the bench system (second random stream)."""
    rng = np.random.default_rng(seed + 1_000_003)
    cells_text = (root / "patient_schema" / "cells.yaml").read_text(encoding="utf-8")
    rows = [line for line in cells_text.splitlines() if line.startswith("  - {name: ")]
    name = [r.split("name: ")[1].split(",")[0] for r in rows]
    scale = [r.split("scale: ")[1].split(",")[0] for r in rows]
    is_load = ["absent_by_default" in r for r in rows]
    free = [i for i in range(n) if not is_load[i] and scale[i] in ("signed", "log")]
    plain = [i for i in range(n) if not is_load[i]]
    tau = {}   # each cell's own time constant, from its target_equilibrium (as bench_v8 scales by k = 1/tau)
    for line in (root / "mechanisms" / "bench.yaml").read_text(encoding="utf-8").splitlines():
        if "role: target_equilibrium" in line:
            tau[line.split("target: ")[1].split(",")[0]] = float(line.split("tau_h: ")[1].split(",")[0])
    mean = {}
    for line in (root / "patient_schema" / "population.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("    - {name: "):
            mean[line.split("name: ")[1].split(",")[0]] = float(line.split("mean: ")[1].split(",")[0])
    derived, fluxes, written = [], [], set()
    for d in range(max(2, n // 20)):
        picks = [name[i] for i in rng.choice(plain, size=int(rng.integers(2, 5)), replace=False)]
        if d % 5 == 4:
            body = "product: [" + ", ".join(f"{{var: {v}, transform: sigmoid, midpoint: {g(mean[v])}, slope: 1.0}}"
                                             for v in picks) + "]"
        else:
            terms = [f"{g(rng.normal(0, 0.5))} * tanh({v} - {g(mean[v])})" for v in picks]
            if d % 3 == 2:
                terms.append(f"0.5 * b.d{d - 1:04d}")
            body = 'expr: "' + " + ".join(terms) + '"'
        derived.append(f"  - {{name: b.d{d:04d}, name_ja: 量, name_en: Quantity, unit: u, {body}}}\n")
    n_derived = len(derived)
    signed = [i for i in free if scale[i] == "signed"]
    for d in range(n_derived):
        t = name[int(rng.choice(signed))]
        written.add(t)
        fluxes.append(f"  - {{target: {t}, role: signed_rate, source: b.d{d:04d}, kernel: tanh, "
                      f"weight: {g(rng.uniform(-0.2, 0.2) / tau[t])}}}\n")
    blocks = []
    h = 16
    for b in range(max(4, n // 45)):
        ins = [name[i] for i in rng.choice(plain, size=20, replace=False)]
        ins_d = [f"b.d{int(k):04d}" for k in rng.choice(n_derived, size=4, replace=n_derived < 4)]
        outs = [int(i) for i in rng.choice(free, size=8, replace=False)]
        lines = [f"  - block_id: nn_{b:03d}\n    inputs:\n"]
        lines += [f"      - {{var: {v}, transform: tanh, center: {g(mean[v])}}}\n" for v in ins]
        lines += [f"      - {{var: {v}, transform: tanh}}\n" for v in ins_d]
        lines.append("    outputs:\n")
        lines += [f"      - {{var: {name[i]}, as: rate_per_h}}\n" for i in outs]
        written.update(name[i] for i in outs)
        tau_out = np.array([tau[name[i]] for i in outs])
        mats = [(rng.normal(0, 1, (h, 24)) / np.sqrt(24), rng.normal(0, 0.1, h), "silu"),
                (rng.normal(0, 1, (h, h)) / np.sqrt(h), rng.normal(0, 0.1, h), "tanh"),
                (rng.normal(0, 1, (8, h)) / np.sqrt(h) * 0.2 / tau_out[:, None], np.zeros(8), "linear")]
        lines.append("    layers:\n")
        for W, bias, act in mats:
            lines.append("      - weights: [" + ", ".join("[" + ", ".join(g(x) for x in row) + "]" for row in W) + "]\n")
            lines.append("        bias: [" + ", ".join(g(x) for x in bias) + "]\n")
            lines.append(f"        activation: {act}\n")
        blocks.append("".join(lines))
    text = ("module_id: bench_algebra\nvariables_written:\n" + "".join(f"  - {w}\n" for w in sorted(written))
            + "derived:\n" + "".join(derived) + "fluxes:\n" + "".join(fluxes) + "neural_blocks:\n" + "".join(blocks))
    (root / "mechanisms" / "bench_algebra.yaml").write_bytes(text.encode("utf-8"))


def course(root: Path, n: int, seed: int, solver: str, jacobian: str = "difference", with_algebra: bool = False) -> dict:
    t0 = time.perf_counter()
    info = write_model(root, n, seed)
    if with_algebra:
        write_algebra(root, n, seed)
    t1 = time.perf_counter()
    loaded = load(root)
    t2 = time.perf_counter()
    if loaded.problems:
        return {"problems": [p.text() for p in loaded.problems[:20]], "n_problems": len(loaded.problems)}
    c = loaded.compiled
    y, present, found = absent.initial_state(c, info["start"])
    assert not found, found
    year = HOURS_PER_YEAR
    r1 = integrate.run(c, y, present, 0.0, 50 * year, inputs0={"bg.bench_exposure": 0.0, "input.bench_abx": 0.0},
                       changes=(Change(18 * year, inputs={"bg.bench_exposure": 1.0}),), solver=solver, jacobian=jacobian)
    t3 = time.perf_counter()
    out = {"N": n, "solver": solver, "jacobian": jacobian, "algebra": with_algebra,
           "derived": len(c.derived), "blocks": sum(nd.kind == "block" for nd in c.algebra.nodes) if c.algebra else 0,
           "fluxes": int(len(c.x_role)), "factors": int(len(c.f_curve)),
           "jacobian_nonzeros": int(len(c.jac_rows)), "yaml_bytes": info["files_bytes"],
           "write_s": round(t1 - t0, 2), "read_check_compile_s": round(t2 - t1, 2),
           "chronic_s": round(t3 - t2, 2), "chronic_stats": r1.stats,
           "chronic_stopped": [p.text() for p in r1.stopped[:5]]}
    if r1.stopped:
        return out
    y2 = np.where(r1.present_end, r1.y_end, 0.0)
    tc = 50 * year
    r2 = integrate.run(c, y2, r1.present_end, tc, tc + 168.0,
                       inputs0={"bg.bench_exposure": 0.0, "input.bench_abx": 0.0},
                       changes=(Change(tc, seeds=info["seeds"]), Change(tc + 24.0, inputs={"input.bench_abx": 1.0})),
                       solver=solver, jacobian=jacobian)
    t4 = time.perf_counter()
    out.update({"acute_s": round(t4 - t3, 2), "acute_stats": r2.stats, "acute_stopped": [p.text() for p in r2.stopped[:5]],
                "switches": len(r2.switches), "final_finite": bool(np.all(np.isfinite(r2.y_end[r2.present_end])))})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("N", type=int)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--solver", default="lu")
    ap.add_argument("--jacobian", default="difference")
    ap.add_argument("--algebra", action="store_true")
    ap.add_argument("--keep", default=None)
    a = ap.parse_args()
    if a.keep:
        result = course(Path(a.keep), a.N, a.seed, a.solver, a.jacobian, a.algebra)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            result = course(Path(tmp) / "model", a.N, a.seed, a.solver, a.jacobian, a.algebra)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
