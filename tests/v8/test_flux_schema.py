"""Flux field checks (约定 2, 2.1–2.4): one test per kind of problem, plus what a clean file reads as."""
from __future__ import annotations

import unittest

from _model import Model, problems


def base() -> Model:
    return (Model().cell("d.x").cell("d.y", scale="log", category="load", mean=0.0)
            .cell("d.f", category="fraction", mean=0.5).cell("d.s", scale="signed", category="balance", mean=0.0))


def check(fluxes: str, written: list[str] | None, inputs=None, model: Model | None = None, **kw):
    loaded = (model or base()).mech(fluxes, written, **kw).load(inputs)
    return loaded, problems(loaded)


class Clean(unittest.TestCase):
    def test_every_role_reads_with_the_convention_defaults(self):
        loaded, found = check("""\
  - {target: d.x, role: production, source: d.s, kernel: softplus, weight: 0.5}
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 0.05,
     gates: [{var: d.y, transform: exp, scale: -1.0}]}
  - {target: d.y, role: clearance, weight: 0.1}
  - {target: d.s, role: signed_rate, source: d.x, kernel: tanh, weight: -2.0, rate_unit: per_year}
  - role: transfer
    from: d.x
    to: d.y
    kernel: linear
    weight: 0.2
    space: physical
  - target: d.f
    role: target_equilibrium
    base_from: d.f
    tau_h: {base: 4.0, gates: [{var: d.x, transform: inv_ratio_to_ref, ref: 100.0}]}
    gates:
      - vars: [{var: d.x, weight: 0.5}, {var: d.s, transform: exp}]
        transform: hill
        K: 1.0
        n: 2.0
    add_terms:
      - {var: d.s, transform: linear, weight: 0.1}
      - {var: d.x, gates: [{var: d.f, transform: one_minus}]}
""", ["d.x", "d.y", "d.s", "d.f"])
        self.assertEqual(found, [])
        fx = loaded.fluxes.fluxes
        self.assertEqual([x.role for x in fx], ["production", "clearance", "clearance", "signed_rate", "transfer",
                                                "target_equilibrium"])
        self.assertEqual((fx[0].space, fx[0].per_year, fx[3].per_year), ("native", False, True))
        transfer = fx[4]
        self.assertEqual((transfer.from_, transfer.to, transfer.stoichiometry, transfer.space),
                         ("d.x", "d.y", 1.0, "physical"))
        self.assertEqual(transfer.kernel.parts[0].name, "d.x")   # source defaults to from (2.1.5)
        self.assertIsNone(fx[2].kernel)                           # no source: kernel(input) = 1.0
        eq = fx[5]
        self.assertEqual((eq.tau_base, len(eq.tau_gates), eq.base_from.name, len(eq.add_terms)), (4.0, 1, "d.f", 2))
        # 约定 2.1 第 4 条: transform defaults to linear (identity), weight to 1.0, gates are optional
        bare = eq.add_terms[1]
        self.assertEqual((bare.curve, bare.params[:3], bare.weight, len(bare.gates)), ("linear", (0.0, 1.0, 0.0), 1.0, 1))
        self.assertIn("d.f", [p.name for p in eq.reads()])
        self.assertEqual([(p.name, p.weight, p.curve) for p in eq.gates[0].parts],
                         [("d.x", 0.5, None), ("d.s", 1.0, "exp")])

    def test_outside_inputs_and_later_sections(self):
        head = ("background_inputs:\n  - {name: bg.smoke, name_ja: 喫煙, name_en: Smoking}\n"
                "treatments:\n  - {treatment_id: drug_a, name_ja: 薬A, name_en: Drug A}\n"
                "derived:\n  - {name: d.sum, name_ja: 和, name_en: Sum, unit: u, expr: \"d.x + d.s\"}\n")
        loaded, found = check("""\
  - {target: d.x, role: production, source: bg.smoke, kernel: linear, weight: 1.0,
     gates: [{var: bg.age_years, transform: linear}, {var: input.drug_a, transform: linear}]}
  - {target: d.s, role: signed_rate, source: d.sum, kernel: linear, weight: 1.0}
""", ["d.x", "d.s"], head=head)
        self.assertEqual(found, [])
        self.assertEqual(sorted(loaded.fluxes.inputs), ["bg.age_years", "bg.smoke", "input.drug_a"])
        self.assertEqual(len(loaded.fluxes.later), 1)
        text = "\n".join(loaded.not_checked)
        self.assertIn("background_inputs, treatments", text)
        self.assertNotIn("derived", text)                  # batch 3 reads derived quantities
        self.assertNotIn("这一批不编译", text)
        self.assertEqual(loaded.compiled.derived, ("d.sum",))

    def test_a_summand_may_carry_its_own_when_absent(self):
        # 约定 1.3 (t5b):「每一个 absent 分量仅将该分量自身的贡献记为 0.0（或该分量自定的 when_absent）」
        loaded, found = check("  - {target: d.x, role: production, weight: 1.0, gates: [{vars: [{var: d.y, "
                              "when_absent: 0.25}, {var: d.s}], transform: linear}]}\n", ["d.x"])
        self.assertEqual(found, [])
        parts = loaded.fluxes.fluxes[0].gates[0].parts
        self.assertEqual([p.when_absent for p in parts], [0.25, None])
        self.assertEqual(sorted(loaded.compiled.p_absent.tolist()), [0.0, 0.25])

    def test_treatment_files_compiled_observation_files_recognised(self):
        # 约定 8 (t5c): a treatments file declares module_id, treatments, variables_written and fluxes only; its
        # fluxes are checked and compiled like a mechanism file's (batch 5).  9: observations, recognised here and
        # checked by observe.py (batch 4), so neither is listed as not checked.
        m = base()
        m.files["treatments/t.yaml"] = ("module_id: tx\ntreatments:\n  - {treatment_id: drug_a}\n"
                                        "variables_written: [d.x]\n"
                                        "fluxes:\n  - {target: d.x, role: production, source: input.drug_a, "
                                        "kernel: linear, weight: 1.0}\n")
        m.files["observations/o.yaml"] = "module_id: obs\nobservations:\n  - {observation_id: a}\n"
        loaded, found = check("  - {target: d.s, role: signed_rate, source: input.drug_a, kernel: linear, weight: 1.0}\n",
                              ["d.s"], model=m)
        self.assertEqual(found, [])
        self.assertEqual(sorted(x.place.file for x in loaded.fluxes.fluxes),
                         ["model/mechanisms/m.yaml", "model/treatments/t.yaml"])   # both compiled
        self.assertEqual(loaded.compiled.inputs, ("input.drug_a",))
        text = "\n".join(loaded.not_checked)
        self.assertNotIn("model/treatments/t.yaml", text)              # treatments: treatment_schema reads it
        self.assertNotIn("model/observations/o.yaml", text)            # observations: observe.py reads it
        m.files["treatments/t.yaml"] += "variables:\n  - {name: rx.a}\n"
        m.files["observations/o.yaml"] += "observation: []\n"
        _, found = check("  - {target: d.s, role: signed_rate, weight: 1.0}\n", ["d.s"], model=m)
        self.assertTrue(any("treatments/t.yaml:7: variables: treatments/ 的文件里认不出的顶层段 'variables'（约定 8" in f
                            for f in found), found)
        self.assertTrue(any("observations/o.yaml:4: observation: observations/ 的文件里认不出的顶层段 'observation'"
                            "（约定 9：这类文件只写 module_id、observations）（最像：observations）" in f for f in found), found)

    def test_module_id_only_documents(self):
        # 约定 1 注 (t3): recognised, no check on what it holds.
        m = base().mech("  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 0.1}\n", ["d.x"])
        m.files["mechanisms/m.yaml"] = m.files["mechanisms/m.yaml"].replace("module_id: m", "module_id: 12")
        self.assertEqual(problems(m.load()), [])

    def test_disease_file_is_left_to_its_batch(self):
        loaded, found = check("  - {target: d.x, role: production, weight: 1.0, source: disease.intensity, "
                              "kernel: linear}\n", None, file="diseases/p.yaml", head="disease_id: p\n")
        self.assertEqual(found, [])
        self.assertTrue(any(line.startswith("model/diseases/p.yaml: module_id, disease_id, fluxes")
                            for line in loaded.not_checked), loaded.not_checked)


class Problems(unittest.TestCase):
    def one(self, fluxes: str, written=("d.x",), want: str = "", **kw):
        _, found = check(fluxes, list(written) if written is not None else None, **kw)
        self.assertTrue(any(want in line for line in found), found)
        return found

    def test_golden_line(self):
        found = self.one("  - {target: d.x, role: clearance, source: d.x, kernel: linear, wieght: 0.1}\n",
                         want="wieght")
        self.assertIn("model/mechanisms/m.yaml:5: fluxes[0].wieght: 认不出的字段 'wieght'（最像：weight）", found)
        self.assertIn("model/mechanisms/m.yaml:5: fluxes[0]: 缺 weight", found)

    def test_role_kernel_and_parameters(self):
        self.one("  - {target: d.x, role: prodution, weight: 1.0}\n", want="（最像：production）")
        self.one("  - {target: d.x, role: production, source: d.s, kernel: hil, weight: 1.0}\n",
                 want="不在约定 2.3 曲线表里：文字 'hil'（最像：hill）")
        found = self.one("  - {target: d.x, role: production, source: d.x, kernel: hill, n: 2, weight: 1.0}\n",
                         want="kernel: hill 要写 K（约定 2.3 没给默认值）")
        self.assertFalse(any("认不出" in line for line in found), found)
        self.one("  - {target: d.x, role: production, source: d.x, kernel: hill, K: 0, n: 2, weight: 1.0}\n",
                 want="hill 的 K 要 > 0")
        self.one("  - {target: d.x, role: production, source: d.x, kernel: linear, K: 1.0, weight: 1.0}\n",
                 want="认不出的字段 'K'")
        self.one("  - {target: d.x, role: production, weight: 1.0, kernel: linear}\n",
                 want="写了 kernel 却没有 source")
        self.one("  - {target: d.x, role: production, source: d.x, kernel: linear, weight: '1/24'}\n",
                 want="要一个有限的数，读到的是文字 '1/24'")
        self.one("  - {target: d.x, role: production, source: d.x, kernel: linear, weight: 1.0, space: phys}\n",
                 want="要写 native / physical 之一")

    def test_names(self):
        self.one("  - {target: d.x, role: production, source: d.xx, kernel: linear, weight: 1.0}\n",
                 want="fluxes[0].source: 名字 d.xx 不存在（最像：d.x）")
        self.one("  - {target: bg.age_years, role: production, weight: 1.0}\n", written=(),
                 want="bg.age_years 是输入（从格以外给的值），通路只能写到格")
        self.one("  - {target: d.x, role: production, sources: [{var: d.x}], source: d.x, kernel: linear, "
                 "weight: 1.0}\n", want="source 和 sources 只能写一个")
        self.one("  - {target: d.x, role: production, weight: 1.0, gates: [{transform: hill, K: 1, n: 1}]}\n",
                 want="gates[0]: 缺 var（或 vars）")

    def test_variables_written(self):
        self.one("  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n", written=(),
                 want="写到了 d.x，它不在本文件的 variables_written 里")
        self.one("  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n",
                 written=("d.x", "d.s"), want="列了 d.s，本文件却没有通路写它")
        self.one("  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n",
                 written=None, want="有 fluxes 却缺 variables_written")
        m = base()   # 约定 2.4 (t5b): a file with neural_blocks needs variables_written too
        m.files["mechanisms/n.yaml"] = "module_id: n\nneural_blocks: []\n"
        self.assertTrue(any("n.yaml:2: variables_written: 有 neural_blocks 却缺 variables_written（约定 2.4）" in f
                            for f in problems(m.load())), problems(m.load()))

    def test_target_equilibrium(self):
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: 1.0, base: 1.0, base_from: d.s}\n",
                 want="base 和 base_from 要写且只写一个")
        self.one("  - {target: d.x, role: target_equilibrium, base: 1.0}\n", want="缺 tau_h")
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: 0.0, base: 1.0}\n", want="时间常数要 > 0")
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: {base: 2.0, gate: []}, base: 1.0}\n",
                 want="认不出的字段 'gate'（最像：gates）")
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: 1.0, base: 1.0, "
                 "add_terms: [{var: d.s, kernel: linear}]}\n",
                 want="add_terms[0].kernel: 认不出的字段 'kernel'")
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: 1.0, base: 1.0, add_terms: [{weight: 2.0}]}\n",
                 want="add_terms[0]: 缺 var（或 vars）")
        self.one("  - {target: d.x, role: target_equilibrium, tau_h: 1.0, base: 1.0, "
                 "add_terms: [{var: d.s, transform: hill, K: 1.0}]}\n", want="transform: hill 要写 n")

    def test_boundaries_of_convention_2_4(self):
        self.one("  - {target: d.x, role: clearance, weight: 1.0}\n",
                 want="clearance 往 d.x（concentration）减，在 d.x = 0 时不为 0")
        self.one("  - {target: d.x, role: clearance, source: d.x, kernel: softplus, weight: 1.0}\n",
                 want="在 d.x = 0 时不为 0")
        self.one("  - {target: d.f, role: production, weight: 1.0}\n", written=("d.f",),
                 want="production 往 d.f（fraction）加，在 d.f = 1 时不为 0")
        self.one("  - {target: d.x, role: production, source: d.s, kernel: linear, weight: -1.0}\n",
                 want="production 的 weight 为负")
        self.one("  - {role: transfer, from: d.x, to: d.f, kernel: linear, weight: 1.0}\n", written=("d.x", "d.f"),
                 want="transfer 往 d.f（fraction）加，在 d.f = 1 时不为 0")
        for st in ("0.0", "-1.0"):   # 约定 1.3、2.1 第 5 条 (t6): stoichiometry > 0, <= 0 报错
            self.one(f"  - {{role: transfer, from: d.x, to: d.y, kernel: linear, weight: 1.0, stoichiometry: {st}}}\n",
                     written=("d.x", "d.y"),
                     want=f"fluxes[0].stoichiometry: transfer 的 stoichiometry 要 > 0，读到的是 {float(st)!r}（约定 1.3、2.1 第 5 条）")
        _, found = check("""\
  - {target: d.f, role: production, weight: 1.0, gates: [{var: d.f, transform: one_minus}]}
  - {target: d.f, role: clearance, weight: 1.0, gates: [{var: d.f, transform: hill, K: 0.5, n: 1.0}]}
  - {target: d.x, role: clearance, source: d.x, kernel: power, exponent: 2.0, weight: 1.0}
  - {target: d.y, role: clearance, weight: 1.0}
""", ["d.f", "d.x", "d.y"])
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
