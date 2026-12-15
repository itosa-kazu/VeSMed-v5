"""A person's background -> the walk's input timetable, shifts and events, each against hand arithmetic (约定 t3 §6.2, 6.3)."""
from __future__ import annotations

import math
import unittest

import numpy as np

from test_background_schema import model
from v8 import absent
from v8 import background as B
from v8.background_schema import Action
from v8.names import Place

H = 8766.0
REF, AGE = 20.0, 60.0
T = (AGE - REF) * H
LOADED = model().load_all()
BG, C = LOADED.background, LOADED.compiled

REPORTED = {
    "bg.sex_female": {"present": True},
    "bg.smoke": {"present": True, "segments": [{"start_age_years": 25.0, "end_age_years": 45.0, "intensity": 1.5},
                                               {"start_age_years": 50.0, "end_age_years": None, "intensity": 0.5}]},
    "bg.ckd": {"present": True, "duration_years": 8.0, "severity": 0.3},
    "bg.preg": {"present": True, "duration_h": 3000.0},
    "bg.old_mi": {"present": True, "years_ago": 50.0, "severity": -0.4},
    "bg.allergen": {"present": True, "hours_before_presentation": 5.0, "intensity": -0.2},
}


def person(reported=REPORTED, age=AGE, seed=0, who=0):
    items, found = B.draw(BG, REF, age, reported, seed, who)
    sch, more = B.schedule(BG, items, REF, age)
    return items, sch, found + more


class Timetable(unittest.TestCase):
    def test_six_kinds_by_hand(self):
        items, sch, found = person()
        self.assertEqual(found, [])
        w = sch.windows
        self.assertEqual(w["bg.sex_female"], [(0.0, T, 1.0)])                              # binary: from 20 on
        self.assertEqual(w["bg.smoke"], [(5 * H, 25 * H, 1.5), (30 * H, T, 0.5)])         # time_course
        self.assertEqual(w["bg.ckd"], [((AGE - 8.0 - REF) * H, T, math.exp(0.3))])        # chronic: exp(severity)
        self.assertEqual(w["bg.preg"], [(T - 3000.0, T, 1.0)])     # subacute, no severity in prior or report: 1.0
        self.assertEqual(w["bg.old_mi"], [(0.0, T, math.exp(-0.4))])   # past_event 50 years ago: max(20, 10) = 20
        self.assertEqual(w["bg.allergen"], [(T - 5.0, T, math.exp(-0.2))])                # recent_exposure
        self.assertEqual([(j.t, j.trigger, j.xi) for j in sch.jumps], [(0.0, "bg.old_mi", -0.4), (T - 5.0, "bg.allergen", -0.2)])
        self.assertEqual(sch.value("bg.smoke", 25 * H), 0.0)
        self.assertEqual(sch.value("bg.smoke", 25 * H - 1.0), 1.5)
        self.assertEqual(sch.value("bg.allergen", T), math.exp(-0.2))            # still on at presentation
        start = sch.inputs_at(C, 0.0)                                            # only what the fluxes read
        self.assertEqual(start, {"bg.smoke": 0.0})
        self.assertEqual([(ch.t, dict(ch.inputs)) for ch in sch.changes(C, 0.0, T)],
                         [(5 * H, {"bg.smoke": 1.5}), (25 * H, {"bg.smoke": 0.0}), (30 * H, {"bg.smoke": 0.5})])
        self.assertEqual(sch.changes(C, 5 * H, 30 * H)[0].t, 25 * H)            # strictly inside the segment

    def test_unreported_from_the_prior_and_the_clock(self):
        p = B.probability(BG.inputs["bg.smoke"].presence, lambda n: {"bg.age_years": 60.0, "bg.sex_female": 1.0}[n])
        self.assertAlmostEqual(p, 1.0 / (1.0 + math.exp(1.3)), places=15)   # -0.5 + 0.02 (60 - 50) - 1.0
        male = {"bg.sex_female": {"present": False}}
        self.assertFalse(any(person(male, who=k)[0]["bg.preg"].present for k in range(50)))   # gate: male p = 0
        a, b = person({}, seed=7, who=3), person({}, seed=7, who=3)
        self.assertEqual(a[0], b[0])
        # a reported item does not move the random numbers of the others
        c = person({"bg.ckd": {"present": True, "duration_years": 2.0}}, seed=7, who=3)
        self.assertEqual({k: v for k, v in a[0].items() if k != "bg.ckd"}, {k: v for k, v in c[0].items() if k != "bg.ckd"})
        self.assertEqual(c[0]["bg.ckd"].when, 2.0)
        self.assertEqual(c[0]["bg.ckd"].xi, a[0]["bg.ckd"].xi if a[0]["bg.ckd"].present else c[0]["bg.ckd"].xi)

    def test_reported_and_timing_problems(self):
        found = person({"bg.smok": {"present": True}, "bg.ckd": {"duration_years": 3.0},
                        "bg.old_mi": {"present": True, "hours_before_presentation": 3.0}})[2]
        text = "\n".join(p.text() for p in found)
        self.assertIn("bg.smok: 没有这个背景输入（最像：bg.smoke）", text)
        self.assertIn("bg.ckd: 报告了的背景要写 present", text)
        self.assertIn("bg.old_mi.hours_before_presentation: past_event 的背景没有这一项", text)
        found = person({"bg.ckd": {"present": True, "duration_years": -1.0}})[2]
        self.assertIn("duration_years = -1.0：时长 / 距今不能为负", "\n".join(p.text() for p in found))
        for age in (60.0, 15.0):   # t5c 6.2: a negative duration / time ago still stops, below the reference age too
            found = person({"bg.preg": {"present": True, "duration_h": -2.0},
                            "bg.allergen": {"present": True, "hours_before_presentation": -1.0}}, age=age)[2]
            text = "\n".join(p.text() for p in found)
            self.assertIn("bg.preg: duration_h = -2.0：时长 / 距今不能为负", text)
            self.assertIn("bg.allergen: hours_before_presentation = -1.0：时长 / 距今不能为负", text)

    def test_pack_years_folded_into_the_intensity(self):
        """t6c 6.4 第 2 条: segments first (pack_years beside them only kept); pack_years alone: 0 = present false,
        > 0 = the prior's span D, intensity = pack_years / D; present: true alone: all from the prior."""
        given = {"bg.smoke": {"present": True, "pack_years": 20.0}}
        items, sch, found = person(given, seed=7, who=3)
        self.assertEqual(found, [])
        plain = person({"bg.smoke": {"present": True}}, seed=7, who=3)[0]["bg.smoke"]
        (start, end, intensity), = items["bg.smoke"].segments
        (p_start, p_end, _), = plain.segments
        self.assertEqual((start, end), (p_start, p_end))                  # the span is the prior's
        self.assertAlmostEqual(intensity * ((AGE if end is None else end) - start), 20.0)
        self.assertEqual((items["bg.smoke"].carried, items["bg.smoke"].notes), ((("pack_years", 20.0),), ()))
        self.assertEqual(B.not_used(BG, given), [])                       # alone it is read
        self.assertFalse(person({"bg.smoke": {"present": True, "pack_years": 0}})[0]["bg.smoke"].present)
        both = {"bg.smoke": {"present": True, "pack_years": 99.0,
                             "segments": [{"start_age_years": 20.0, "end_age_years": 40.0, "intensity": 1.0},
                                          {"start_age_years": 50.0, "end_age_years": None, "intensity": 0.5}]}}
        self.assertEqual(person(both)[0]["bg.smoke"].segments, ((20.0, 40.0, 1.0), (50.0, None, 0.5)))
        self.assertEqual(B.not_used(BG, both, 64.0), [
            "bg.smoke.pack_years = 99.0：给了 segments，以 segments 为准；pack_years 只作元信息、不重复叠加（约定 t6c 6.4 第 2 条）"
            "；segments 积分 = 27"])
        self.assertIn("算不出", B.not_used(BG, both)[0])
        self.assertEqual(B.not_used(BG, REPORTED), [])
        text = "\n".join(p.text() for p in person({"bg.smoke": {"present": True, "pack_years": "x"},
                                                   "bg.ckd": {"present": True, "pack_years": 3.0}})[2])
        self.assertIn("bg.smoke.pack_years: 要一个有限的数，给的是 'x'", text)
        self.assertIn("bg.ckd.pack_years: chronic_condition 的背景没有这一项", text)
        text = "\n".join(p.text() for p in person({"bg.smoke": {"present": False, "pack_years": 3.0}})[2])
        self.assertIn("bg.smoke: 写了没有（present: false），又给了它的数", text)
        text = "\n".join(p.text() for p in person({"bg.smoke": {"present": True, "pack_years": -1.0}})[2])
        self.assertIn("bg.smoke.pack_years: 给的是 -1.0：约定 t6c 6.4 第 2 条只写了 pack_years == 0 和 > 0 两种", text)

    def test_pack_years_span_not_above_zero_takes_the_quarter_year(self):
        """t6c 6.4 第 2 条: a drawn D <= 0 is not let fold pack_years > 0 to nothing (0.25 years ending where it ends)."""
        inp = BG.inputs["bg.smoke"]
        z = {k: 0.0 for k, _ in inp.dists}
        z["start_age_years"] = 50.0                                       # a start far beyond the presentation age
        item, found = B.one_item(inp, {"present": True, "pack_years": 10.0}, lambda n: 0.0, 0.5, 1.0, z, 64.0, 0,
                                   BG.config)
        (start, end, intensity), = item.segments
        self.assertEqual((found, end, start), ([], None, 64.0 - BG.config.model["pack_years_min_span_years"]))
        self.assertAlmostEqual(intensity, 10.0 / 0.25)
        self.assertIn("跨度", item.notes[0])


class TimeCourseOwnFields(unittest.TestCase):
    """q6 第 4、6 条 (写法约定 t6d 6.4 第 2 条): start_age_years / currently_active / quit_duration_years, only without
    segments; what the case gives is taken, the rest drawn from the prior (pack_years and present: true alike); a
    span <= 0 keeps its end (an end <= 0 becomes min(age_t0, 0.25)) and starts 0.25 years earlier, not below 0."""

    def one(self, given, u_quit, age=64.0):
        inp = BG.inputs["bg.smoke"]
        z = {k: 0.0 for k, _ in inp.dists}
        item, found = B.one_item(inp, given, lambda n: 0.0, 0.5, u_quit, z, age, 0, BG.config)
        self.assertEqual(found, [])
        return item

    def test_given_fields_taken_the_rest_drawn(self):
        prior = self.one({"present": True}, 1.0).segments[0]                 # u_quit 1: the prior does not quit
        quit_prior = self.one({"present": True}, 0.0).segments[0]            # u_quit 0: the prior quits
        self.assertEqual(prior[1], None)
        self.assertIsNotNone(quit_prior[1])
        self.assertEqual(self.one({"present": True, "start_age_years": 30.0}, 1.0).segments,
                         ((30.0, None, prior[2]),))
        self.assertEqual(self.one({"present": True, "currently_active": True}, 0.0).segments, (prior,))
        self.assertEqual(self.one({"present": True, "currently_active": False}, 1.0).segments, (quit_prior,))
        self.assertEqual(self.one({"present": True, "quit_duration_years": 5.0}, 1.0).segments,
                         ((prior[0], 59.0, prior[2]),))
        self.assertEqual(self.one({"present": True, "currently_active": False, "quit_duration_years": 5.0}, 1.0).segments,
                         ((prior[0], 59.0, prior[2]),))
        got = self.one({"present": True, "pack_years": 20.0, "start_age_years": 30.0, "currently_active": True}, 0.0)
        self.assertEqual(got.segments, ((30.0, None, 20.0 / 34.0),))
        got = self.one({"present": True, "pack_years": 20.0, "start_age_years": 30.0, "quit_duration_years": 14.0}, 1.0)
        self.assertEqual(got.segments, ((30.0, 50.0, 1.0),))
        items, _, found = person({"bg.smoke": {"present": True, "start_age_years": 30.0, "quit_duration_years": 4.0}})
        self.assertEqual(found, [])
        self.assertEqual(items["bg.smoke"].segments[0][:2], (30.0, AGE - 4.0))

    def test_what_stops_by_name(self):
        seg = [{"start_age_years": 20.0, "end_age_years": None, "intensity": 1.0}]
        bad = {
            "bg.smoke": {"present": True, "segments": seg, "start_age_years": 30.0, "currently_active": True},
        }
        text = "\n".join(p.text() for p in person(bad)[2])
        self.assertIn("bg.smoke: start_age_years、currently_active 和 segments 同写", text)
        for given, words in (
                ({"present": True, "currently_active": True, "quit_duration_years": 3.0},
                 "bg.smoke: quit_duration_years 和 currently_active: true 同写"),
                ({"present": True, "start_age_years": -1.0}, "bg.smoke.start_age_years: 给的是 -1.0"),
                ({"present": True, "start_age_years": 61.0}, "bg.smoke.start_age_years: 给的是 61.0"),
                ({"present": True, "quit_duration_years": 0.0}, "bg.smoke.quit_duration_years: 给的是 0.0"),
                ({"present": True, "currently_active": "yes"}, "bg.smoke.currently_active: 要 true / false"),
                ({"present": True, "quit_duration_years": "x"}, "bg.smoke.quit_duration_years: 要一个有限的数")):
            text = "\n".join(p.text() for p in person({"bg.smoke": given})[2])
            self.assertIn(words, text, given)
        text = "\n".join(p.text() for p in person({"bg.ckd": {"present": True, "currently_active": True}})[2])
        self.assertIn("bg.ckd.currently_active: chronic_condition 的背景没有这一项", text)

    def test_a_span_not_above_zero_keeps_its_end_and_floors(self):
        got = self.one({"present": True, "pack_years": 10.0, "quit_duration_years": 70.0}, 1.0)   # end 64 - 70 < 0
        self.assertEqual(got.segments, ((0.0, 0.25, 40.0),))
        self.assertIn("跨度", got.notes[0])
        got = self.one({"present": True, "pack_years": 10.0, "start_age_years": 0.05, "quit_duration_years": 70.0}, 1.0,
                       age=0.1)
        self.assertEqual(got.segments, ((0.0, 0.1, 100.0),))
        got = self.one({"present": True, "pack_years": 10.0, "start_age_years": 50.0, "quit_duration_years": 20.0}, 1.0)
        self.assertEqual(got.segments, ((43.75, 44.0, 40.0),))


class BelowReferenceAge(unittest.TestCase):
    """t5c 6.2: the two cases that no longer stop."""

    def test_presentation_below_the_reference_age(self):
        age = 15.0
        t0 = (age - REF) * H
        items, sch, found = person(age=age)
        self.assertEqual(found, [])
        self.assertTrue(sch.young)
        self.assertEqual(sch.skipped, ["bg.ckd", "bg.old_mi", "bg.smoke"])     # not applied: the adult walk
        self.assertEqual(sch.t_start, t0 - 3000.0)                              # [min(t_ev), t0]
        w = sch.windows
        self.assertEqual(w["bg.preg"], [(t0 - 3000.0, t0, 1.0)])               # no 20.0 floor below 20
        self.assertEqual(w["bg.allergen"], [(t0 - 5.0, t0, math.exp(-0.2))])
        self.assertEqual(w["bg.sex_female"], [(t0 - 3000.0, t0, 1.0)])         # binary: 全程
        self.assertEqual((w["bg.ckd"], w["bg.old_mi"], w["bg.smoke"]), ([], [], []))
        self.assertEqual([(j.t, j.trigger) for j in sch.jumps], [(t0 - 5.0, "bg.allergen")])
        self.assertEqual((sch.at_reference("bg.sex_female"), sch.at_reference("bg.preg"),
                          sch.at_reference("bg.age_years")), (1.0, 0.0, REF))   # 6.3 第 3 条: source at 20
        self.assertEqual([(ch.t, dict(ch.inputs)) for ch in sch.changes(C, sch.t_start, t0)], [])   # no smoking read
        alone, sch, found = person({"bg.sex_female": {"present": True}, "bg.preg": {"present": False},
                                    "bg.allergen": {"present": False}}, age=age)
        self.assertEqual(found, [])
        self.assertEqual((sch.t_start, sch.jumps), (t0, []))                     # nothing short: no walk

    def test_a_treatment_before_presentation_opens_the_short_window_and_binary_follows(self):
        """约定 6.2 (a1 copy): below 20 the short window also covers treatments on before t0 (at most t0 - 168 h);
        binary items are 1.0 over the whole window."""
        from v8 import treatment as Tr
        age = 15.0
        t0 = (age - REF) * H
        _, sch, found = person({"bg.sex_female": {"present": True}, "bg.preg": {"present": False},
                                "bg.allergen": {"present": False}}, age=age)
        self.assertEqual((found, sch.t_start), ([], t0))
        Tr.into_schedule(sch, Tr.Plan(windows={"input.x": [(-90.0, math.inf, 1.0)]}), BG.config)
        self.assertEqual(sch.t_start, t0 - 90.0)
        self.assertEqual(sch.windows["bg.sex_female"], [(t0 - 90.0, t0, 1.0)])
        self.assertEqual(sch.windows["input.x"], [(t0 - 90.0, t0, 1.0)])
        _, sch, _ = person(age=age)                                              # preg opens it 3000 h back
        Tr.into_schedule(sch, Tr.Plan(windows={"input.x": [(-400.0, -1.0, 2.0)]}), BG.config)
        self.assertEqual(sch.t_start, t0 - 3000.0)                              # unchanged: 3000 > 168
        self.assertEqual(sch.windows["input.x"], [(t0 - 168.0, t0 - 1.0, 2.0)])  # the treatment itself: 168 h back
        self.assertEqual(sch.windows["bg.sex_female"], [(t0 - 3000.0, t0, 1.0)])

    def test_recent_exposure_before_the_reference_age_moves_to_it(self):
        age = 20.0001
        t0 = (age - REF) * H                                                     # 0.8766 h after the reference age
        items, sch, found = person({"bg.allergen": {"present": True, "hours_before_presentation": 5.0}}, age=age)
        self.assertEqual(found, [])
        self.assertEqual(sch.windows["bg.allergen"][0][:2], (0.0, t0))          # max(reference age, t_ev)
        self.assertEqual([(j.t, j.trigger) for j in sch.jumps if j.trigger == "bg.allergen"], [(0.0, "bg.allergen")])
        self.assertFalse(sch.young)
        self.assertEqual(sch.t_start, 0.0)


class Jumps(unittest.TestCase):
    def state(self, values):
        y, present, found = absent.initial_state(C, {"d.hb": values.get("d.hb", 14.0), "d.cap": 0.0,
                                                     "d.scar": values.get("d.scar", 0.1), "d.s": 0.0})
        self.assertEqual(found, [])
        return y, present

    def test_baseline_shifts_add_and_scale_exp(self):
        y, present = self.state({})
        found = B.apply_shifts(C, y, present, BG.shifts, lambda n: {"bg.sex_female": 1.0}[n])
        self.assertEqual(found, [])
        i = C.index()
        self.assertAlmostEqual(y[i["d.hb"]], 14.0 * math.exp(-0.1), places=14)    # scale_exp: x e^(w s)
        self.assertAlmostEqual(y[i["d.cap"]], 0.2, places=14)                      # add: stored + w s

    def test_five_event_ops(self):
        y, present = self.state({})
        i, xi = C.index(), 0.5
        place = Place("(test)", None, "")
        acts = (Action("d.scar", "approach_one", 0.2, "exp", 0.4, place), Action("d.hb", "subtract", 0.5, "none", 1.0, place),
                Action("d.load", "add", 1.0, "add", 2.0, place), Action("d.germ", "seed_log", 2.0, "add", 0.5, place),
                Action("d.hb", "scale_exp", -0.1, "exp", 1.0, place))
        found = B.apply_jump(C, y, present, B.Jump(3.0, "bg.x", xi, acts))
        self.assertEqual(found, [])
        d = 0.2 * math.exp(0.4 * xi)
        self.assertAlmostEqual(y[i["d.scar"]], 1.0 - 0.9 * math.exp(-d), places=14)
        self.assertAlmostEqual(y[i["d.hb"]], 13.5 * math.exp(-0.1 * math.exp(xi)), places=13)
        self.assertAlmostEqual(y[i["d.load"]], 1.0 + 2.0 * xi, places=14)
        self.assertTrue(present[i["d.germ"]])
        self.assertAlmostEqual(y[i["d.germ"]], 2.0 + 0.5 * xi, places=14)

    def test_event_problems_are_named(self):
        y, present = self.state({"d.hb": 0.2})
        place = Place("m.yaml", 9, "events[0].actions[0]")
        found = B.apply_jump(C, y, present, B.Jump(3.0, "bg.x", -2.0, (
            Action("d.hb", "subtract", 0.5, "none", 1.0, place), Action("d.scar", "approach_one", 0.1, "add", 1.0, place))))
        text = "\n".join(p.text() for p in found)
        self.assertIn("approach_one 的 Δ = -1.9 < 0（约定 7.2 要 Δ ≥ 0）", text)
        self.assertIn("t = 3 h bg.x 的 events 之后: d.hb = -0.3，出了定义域（不为负）", text)
        y, present = self.state({})
        found = B.apply_jump(C, y, present, B.Jump(1.0, "bg.x", 0.0, (Action("d.germ", "add", 1.0, "none", 1.0, place),)))
        self.assertIn("events[0].actions[0]: t = 1 h bg.x: d.germ 现在不在（absent），约定 7.2 说对 absent 的 log 格用 add "
                      "报错停下，激活要用 seed_log", found[0].text())

    def test_add_and_subtract_act_in_storage_and_seed_adds_amounts(self):
        """7.2: add / subtract are u ± Δ on log_capacity and on a log cell that is there; seed_log onto a cell
        that is there adds physical amounts (1.3)."""
        y, present = self.state({})
        i, place = C.index(), Place("(test)", None, "")
        cap0 = y[i["d.cap"]]
        present[i["d.germ"]], y[i["d.germ"]] = True, 0.7
        acts = (Action("d.cap", "add", 0.3, "exp", 0.5, place), Action("d.cap", "subtract", 0.1, "none", 1.0, place),
                Action("d.germ", "subtract", 0.2, "add", 1.0, place), Action("d.germ", "seed_log", 1.5, "none", 1.0, place))
        self.assertEqual(B.apply_jump(C, y, present, B.Jump(2.0, "bg.x", 0.4, acts)), [])
        self.assertAlmostEqual(y[i["d.cap"]], cap0 + 0.3 * math.exp(0.5 * 0.4) - 0.1, places=14)
        self.assertAlmostEqual(y[i["d.germ"]], math.log(math.exp(0.7 - (0.2 + 0.4)) + math.exp(1.5)), places=14)


if __name__ == "__main__":
    unittest.main()
