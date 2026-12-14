"""约定 7.2 (t5d): ``disease.time_since_onset_h`` and ``disease.intensity`` are shown only to the disease's own
``fluxes`` and ``on_onset``.  Every other place that reads a name stops by name (file:line, the name, 约定 7.2):
propensity, public mechanisms/ (fluxes, derived, small networks), observations/, treatments/, the background
files, and another instance's bound name in a disease file.  Fixtures are toy files (``toy.*`` / ``a.*``); every
number is arbitrary."""
from __future__ import annotations

import unittest

from _model import Model
from test_disease import TOY_A, load, texts, toy_model
from v8 import observe

WORDS = "是病程局部量（约定 7.2：只向该病自身的 fluxes 与 on_onset 暴露）"


def found(m: Model) -> list[str]:
    return texts(load(m))


class Locals(unittest.TestCase):
    def has(self, got: list[str], want: str) -> None:
        self.assertTrue(any(want in g for g in got), got)

    def test_own_fluxes_read_them(self):
        text = TOY_A.replace("fluxes:\n", "fluxes:\n  - {target: toy.load, role: production, source: disease.intensity, "
                             "kernel: linear, weight: 1.0, gates: [{var: disease.time_since_onset_h, "
                             "transform: sigmoid, midpoint: 2.0, slope: 1.0}]}\n")
        m = toy_model()
        m.files["diseases/a.yaml"] = text
        self.assertEqual(found(m), [])

    def test_propensity(self):
        m = toy_model()
        m.files["diseases/a.yaml"] = TOY_A.replace("{var: toy.x, kernel", "{var: disease.time_since_onset_h, kernel")
        self.has(found(m), "model/diseases/a.yaml:8: [toy_a] propensity.terms[0].var: disease.time_since_onset_h "
                           "是起病后的局部量；propensity 只读病人权重 P(t)，即格（约定 7 propensity 注、7.1、7.2）")

    def test_mechanism_flux(self):
        m = toy_model().mech("  - {target: toy.x, role: production, source: disease.intensity, kernel: linear, "
                             "weight: 1.0}\n", ["toy.x"], file="mechanisms/n.yaml")
        self.has(found(m), f"model/mechanisms/n.yaml:5: fluxes[0].source: disease.intensity {WORDS}，"
                           "公共 mechanisms/ 里不得读")

    def test_mechanism_derived(self):
        m = toy_model()
        m.files["mechanisms/d.yaml"] = ("module_id: d\nderived:\n  - name: toy.q\n    name_ja: 量\n    name_en: Q\n"
                                        "    unit: u\n    expr: \"toy.x * disease.time_since_onset_h\"\n")
        self.has(found(m), f"disease.time_since_onset_h {WORDS}，公共 mechanisms/ 里不得读")
        self.has(found(m), "model/mechanisms/d.yaml:")

    def test_mechanism_small_network(self):
        m = toy_model()
        m.files["mechanisms/nn.yaml"] = (
            "module_id: nn\nvariables_written: [toy.x]\nneural_blocks:\n  - block_id: nn_q\n    inputs:\n"
            "      - {var: disease.intensity, transform: linear}\n    outputs:\n      - {var: toy.x, as: rate_per_h}\n"
            "    layers:\n      - {weights: [[0.5]], bias: [0.0], activation: linear}\n")
        self.has(found(m), f"model/mechanisms/nn.yaml:6: neural_blocks[0].inputs[0].var: disease.intensity {WORDS}，"
                           "公共 mechanisms/ 里不得读")

    def test_treatment_file(self):
        m = toy_model()
        m.files["treatments/t.yaml"] = (
            "module_id: tx\ntreatments:\n  - {treatment_id: drug_a, name_ja: 薬A, name_en: Drug A, mode: continuous, "
            "default_route: iv}\nvariables_written: [toy.x]\nfluxes:\n  - {target: toy.x, role: production, "
            "source: input.drug_a, kernel: linear, weight: 0.5, gates: [{var: disease.intensity, transform: linear}]}\n")
        self.has(found(m), f"model/treatments/t.yaml:6: fluxes[0].gates[0].var: disease.intensity {WORDS}，"
                           "treatments/ 里不得读")

    def test_background_file(self):
        m = toy_model()
        m.bg("background_inputs:\n  - {name: bg.f, name_ja: 女性, name_en: Female, kind: binary, "
             "prior: {link: constant, probability: 0.5}}\nvariables_written: [toy.x]\nbaseline_shifts:\n"
             "  - {target: toy.x, source: disease.intensity, op: add, weight: 0.1}\n")
        self.has(found(m), f"model/background_mechanisms/b.yaml:6: baseline_shifts[0].source: disease.intensity "
                           f"{WORDS}，背景文件（background_mechanisms/）里不得读")

    def test_observation(self):
        m = toy_model()
        m.files["observations/o.yaml"] = (
            "module_id: obs\nobservations:\n  - observation_id: c\n    name_ja: 量\n    name_en: Q\n"
            "    kind: continuous\n    unit: u\n    reads: disease.time_since_onset_h\n"
            "    noise: {family: normal, on: linear, scale: 1}\n")
        loaded = m.load()
        got = [p.text() for p in observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes).problems]
        self.has(got, f"model/observations/o.yaml:8: observations[0].reads: disease.time_since_onset_h {WORDS}，"
                      "observations/ 里不得读")

    def test_another_instance_in_a_disease_file(self):
        """The bound name of an instance (``disease.intensity[label]``, what the program makes of the local name)
        written in a disease file: not this instance's own local name."""
        m = toy_model()
        m.files["diseases/a.yaml"] = TOY_A.replace("source: toy.load", "source: \"disease.intensity[b]\"")
        self.has(found(m), f"model/diseases/a.yaml:15: [toy_a] fluxes[0].source: disease.intensity[b] {WORDS}，"
                           "病文件只读本实例的（不带 [实例名]）")


if __name__ == "__main__":
    unittest.main()
