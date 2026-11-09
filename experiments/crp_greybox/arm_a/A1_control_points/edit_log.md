# A1_control_points edit log

每条改动一个 json 块，由 arm_a/loop.py 的 append_edit_log 追加；字段：round, form (control_points | nn), box, target, before, after, reason, logged_at；换形时另有 form_change_reason。


```json
{
 "round": 1,
 "form": "control_points",
 "box": "disease_bacterial_pneumonia",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.005
 },
 "after": {
  "push_h240": 0.0
 },
 "reason": "treated pneumonia has no IL-6 drive left by day 10; the 0.005 tail is held forever after 240 h and z1 scaled it into a false 19 mg/L floor while observed CRP went back to 0.2-2 mg/L",
 "cases": [
  "CRP_BACTERIAL_PNEUMONIA_PMC11668538",
  "CRP_BACTERIAL_PNEUMONIA_PMC13227250"
 ],
 "metric_before": 1.357,
 "metric_after": 1.404,
 "ci95_after": [
  1.138,
  1.684
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 1.18,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.241,
  "influenza_covid19": 1.33
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:53:28+00:00"
}
```

```json
{
 "round": 2,
 "form": "control_points",
 "box": "disease_bacterial_pneumonia",
 "target": [
  "push_h48",
  "push_h72",
  "push_h96",
  "push_h120",
  "push_h168",
  "push_h240"
 ],
 "before": {
  "push_h48": 0.3,
  "push_h72": 0.14,
  "push_h96": 0.07,
  "push_h120": 0.035,
  "push_h168": 0.015,
  "push_h240": 0.0
 },
 "after": {
  "push_h48": 0.36,
  "push_h72": 0.22,
  "push_h96": 0.14,
  "push_h120": 0.09,
  "push_h168": 0.04,
  "push_h240": 0.01
 },
 "reason": "v001 showed the post-peak fall was too fast: treated pneumonias in practice fall with a CRP half-life of about 30-100 h (e.g. 523 -> 222 mg/L over 120 h; 160 -> 73 -> 12 over 168 h), not the 20-25 h the v000 push implied; push now halves about every 40-48 h after the peak (antibiotic response is gradual, focus resolves over days)",
 "cases": [
  "CRP_BACTERIAL_PNEUMONIA_PMC11799771",
  "CRP_BACTERIAL_PNEUMONIA_PMC13227250",
  "CRP_BACTERIAL_PNEUMONIA_PMC10224678",
  "CRP_BACTERIAL_PNEUMONIA_PMC5216147"
 ],
 "metric_before": 1.404,
 "metric_after": 1.387,
 "ci95_after": [
  1.094,
  1.704
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 1.18,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.179,
  "influenza_covid19": 1.33
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:54:36+00:00"
}
```

```json
{
 "round": 3,
 "form": "control_points",
 "box": "disease_bacterial_pneumonia",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.01
 },
 "after": {
  "push_h240": 0.0
 },
 "reason": "keep the slower day-2-to-7 fall from v002 but end the drive by day 10: the value at 240 h is held for ever, and a held 0.01 scaled by z1 put a 26 mg/L floor under cases whose CRP returned to 0.2-9 mg/L by day 13-86",
 "cases": [
  "CRP_BACTERIAL_PNEUMONIA_PMC11668538",
  "CRP_BACTERIAL_PNEUMONIA_PMC11799771",
  "CRP_BACTERIAL_PNEUMONIA_PMC13227250"
 ],
 "metric_before": 1.387,
 "metric_after": 1.381,
 "ci95_after": [
  1.113,
  1.663
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 1.18,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.158,
  "influenza_covid19": 1.33
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:55:02+00:00"
}
```

```json
{
 "round": 4,
 "form": "control_points",
 "box": "disease_acute_pyelonephritis",
 "target": [
  "push_h72",
  "push_h96",
  "push_h120",
  "push_h168",
  "push_h240"
 ],
 "before": {
  "push_h72": 0.2,
  "push_h96": 0.12,
  "push_h120": 0.07,
  "push_h168": 0.03,
  "push_h240": 0.01
 },
 "after": {
  "push_h72": 0.3,
  "push_h96": 0.25,
  "push_h120": 0.2,
  "push_h168": 0.15,
  "push_h240": 0.1
 },
 "reason": "3 of 4 practice pyelonephritis courses are complicated (renal abscess, drainage, obstruction) and CRP stays at 60-280 mg/L for 1-3 weeks; the v000 fall (push halving daily) predicted 8-40 mg/L where 60-170 was seen; a parenchymal focus that needs drainage keeps driving IL-6 for days, so push now stays at about a third of peak through day 7 and holds 0.1",
 "cases": [
  "CRP_ACUTE_PYELONEPHRITIS_PMC10602843",
  "CRP_ACUTE_PYELONEPHRITIS_PMC12580336",
  "CRP_ACUTE_PYELONEPHRITIS_PMC12584081"
 ],
 "metric_before": 1.381,
 "metric_after": 1.29,
 "ci95_after": [
  1.003,
  1.593
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.585,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.158,
  "influenza_covid19": 1.33
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:55:36+00:00"
}
```

```json
{
 "round": 5,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "push_h36",
  "push_h48",
  "push_h72",
  "push_h96",
  "push_h120",
  "push_h168",
  "push_h240"
 ],
 "before": {
  "push_h36": 0.17,
  "push_h48": 0.17,
  "push_h72": 0.16,
  "push_h96": 0.15,
  "push_h120": 0.13,
  "push_h168": 0.08,
  "push_h240": 0.02
 },
 "after": {
  "push_h36": 0.12,
  "push_h48": 0.13,
  "push_h72": 0.14,
  "push_h96": 0.15,
  "push_h120": 0.16,
  "push_h168": 0.13,
  "push_h240": 0.0
 },
 "reason": "6 of 7 practice cases under this key are COVID-19 that present on day 7-12 with CRP 80-230 mg/L and then fall to near normal within 1-2 weeks; COVID-19 IL-6 rises through the first week (inflammatory phase) and ends by about day 10 in treated patients, so push now builds to day 5 and is gone by 240 h instead of peaking at 36-48 h and holding 0.02 for ever (the held tail made every late presenter a flat line at the first CRP value)",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7279948",
  "CRP_INFLUENZA_COVID19_PMC7362677",
  "CRP_INFLUENZA_COVID19_PMC7725631",
  "CRP_INFLUENZA_COVID19_PMC7559384"
 ],
 "metric_before": 1.29,
 "metric_after": 1.34,
 "ci95_after": [
  1.015,
  1.686
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.585,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.158,
  "influenza_covid19": 1.517
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:56:26+00:00"
}
```

```json
{
 "round": 6,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.0
 },
 "after": {
  "push_h240": 0.015
 },
 "reason": "v005 sent CRP to 1-2 mg/L after day 10, but severe COVID-19 patients stay at 5-30 mg/L for a week or more after the peak (residual lung inflammation); push 0.015 at severity 0.5 is a convalescent CRP of about 10 mg/L at severity 0.9 with z = 0 (0.015 x 3^0.8 x 11 / k)",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7725631",
  "CRP_INFLUENZA_COVID19_PMC7279948",
  "CRP_INFLUENZA_COVID19_PMC4700760"
 ],
 "metric_before": 1.34,
 "metric_after": 1.292,
 "ci95_after": [
  1.014,
  1.583
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.585,
  "adult_onset_still": 1.723,
  "bacterial_pneumonia": 1.158,
  "influenza_covid19": 1.337
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:57:06+00:00"
}
```

```json
{
 "round": 7,
 "form": "control_points",
 "box": "liver",
 "target": [
  "z_push_amplitude_log_sd"
 ],
 "before": {
  "z_push_amplitude_log_sd": 0.8
 },
 "after": {
  "z_push_amplitude_log_sd": 1.0
 },
 "reason": "z1 sits at the grid edge (+-2.5 to +-3) in 6 of 26 practice cases, i.e. patients whose drive is 10x off the reference curve are common (mild COVID-19 at 2 mg/L, AOSD at 30 vs 150 mg/L); widening one SD from e^0.8 to e^1.0 lets the frozen z grid reach them without changing the curve shapes",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7308141",
  "CRP_INFLUENZA_COVID19_PMC7279948",
  "CRP_ADULT_ONSET_STILL_PMC13271067",
  "CRP_ADULT_ONSET_STILL_PMC4307634",
  "CRP_BACTERIAL_PNEUMONIA_PMC10224678"
 ],
 "metric_before": 1.292,
 "metric_after": 1.285,
 "ci95_after": [
  1.006,
  1.575
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.73,
  "bacterial_pneumonia": 1.155,
  "influenza_covid19": 1.31
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:57:33+00:00"
}
```

```json
{
 "round": 8,
 "form": "control_points",
 "box": "disease_bacterial_pneumonia",
 "target": [
  "push_h48",
  "push_h72",
  "push_h96",
  "push_h120",
  "push_h168"
 ],
 "before": {
  "push_h48": 0.36,
  "push_h72": 0.22,
  "push_h96": 0.14,
  "push_h120": 0.09,
  "push_h168": 0.04
 },
 "after": {
  "push_h48": 0.5,
  "push_h72": 0.42,
  "push_h96": 0.3,
  "push_h120": 0.2,
  "push_h168": 0.08
 },
 "reason": "practice pneumonias are still rising or at peak on day 3-6 after symptom onset (203 -> 271 at 48-72 h; 231 -> 301 at 48-84 h; 430 -> 524 at 72-144 h) and z1 was positive in all 7 cases: U3's 36-50 h peak describes a one-off stimulus, but a pneumonia keeps growing until antibiotics, which start at presentation on day 2-5; push now holds its peak to 48 h and falls from day 3, accepting a soft U3 peak-time miss",
 "cases": [
  "CRP_BACTERIAL_PNEUMONIA_PMC5216147",
  "CRP_BACTERIAL_PNEUMONIA_PMC11537182",
  "CRP_BACTERIAL_PNEUMONIA_PMC11799771",
  "CRP_BACTERIAL_PNEUMONIA_PMC13227250"
 ],
 "metric_before": 1.285,
 "metric_after": 1.299,
 "ci95_after": [
  1.026,
  1.586
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.73,
  "bacterial_pneumonia": 1.206,
  "influenza_covid19": 1.31
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:58:33+00:00"
}
```

```json
{
 "round": 9,
 "form": "control_points",
 "box": "disease_bacterial_pneumonia",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.0
 },
 "after": {
  "push_h240": 0.005
 },
 "reason": "with the later fall from v008, a zero drive after day 10 predicted 1 mg/L where three severe cases were still at 10-100 mg/L on day 13-29 (pneumonia resolution takes weeks, radiographic clearing longer); back to v000's mechanism-only residual 0.005 (about 3 mg/L above basal at z = 0)",
 "cases": [
  "CRP_BACTERIAL_PNEUMONIA_PMC10224678",
  "CRP_BACTERIAL_PNEUMONIA_PMC11799771",
  "CRP_BACTERIAL_PNEUMONIA_PMC13227250"
 ],
 "metric_before": 1.299,
 "metric_after": 1.229,
 "ci95_after": [
  0.954,
  1.526
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.73,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.31
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:58:57+00:00"
}
```

```json
{
 "round": 10,
 "form": "control_points",
 "box": "liver",
 "target": [
  "block_residual_at_full"
 ],
 "before": {
  "block_residual_at_full": 0.03
 },
 "after": {
  "block_residual_at_full": 0.08
 },
 "reason": "after tocilizumab the three COVID-19 cases fall with a CRP half-life of about 24-30 h (153 -> 121 -> 78 -> 46 -> 28; 160 -> 144 -> 47), slower than the pure 19 h clearance that residual 0.03 forces; literature spans 0-18% residual rise (Nagai 2019 PMID 30132358 about 1.3%; Hirao 2009 PMID 18519424 4/22 patients rose up to about 18%), so 0.08 is inside it and still under the U8 hard limit 0.10",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7725631",
  "CRP_INFLUENZA_COVID19_PMC7559384",
  "CRP_INFLUENZA_COVID19_PMC7675634"
 ],
 "metric_before": 1.229,
 "metric_after": 1.226,
 "ci95_after": [
  0.953,
  1.526
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.767,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.255
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T11:59:22+00:00"
}
```

```json
{
 "round": 11,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "brake_h24",
  "brake_h36",
  "brake_h48",
  "brake_h72",
  "brake_h96"
 ],
 "before": {
  "brake_h24": 0.8,
  "brake_h36": 0.7,
  "brake_h48": 0.6,
  "brake_h72": 0.4,
  "brake_h96": 0.25
 },
 "after": {
  "brake_h24": 0.6,
  "brake_h36": 0.5,
  "brake_h48": 0.4,
  "brake_h72": 0.25,
  "brake_h96": 0.15
 },
 "reason": "6 of 7 cases are COVID-19, mostly severe; severe COVID-19 has a blunted and short type-I interferon response (Hadjadj J, et al. Science 2020;369:718-24, PMID 32661059), so the IFN-alpha-like brake is lowered from day 1 and gone by day 5 instead of staying at 0.6-0.8 through day 2; early CRP under the box was low against 74-90 mg/L seen on day 1-6",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7675634",
  "CRP_INFLUENZA_COVID19_PMC4700760"
 ],
 "metric_before": 1.226,
 "metric_after": 1.225,
 "ci95_after": [
  0.951,
  1.526
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.767,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.252
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:00:37+00:00"
}
```

```json
{
 "round": 12,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "brake_h24",
  "brake_h36",
  "brake_h48",
  "brake_h72",
  "brake_h96"
 ],
 "before": {
  "brake_h24": 0.6,
  "brake_h36": 0.5,
  "brake_h48": 0.4,
  "brake_h72": 0.25,
  "brake_h96": 0.15
 },
 "after": {
  "brake_h24": 0.8,
  "brake_h36": 0.7,
  "brake_h48": 0.6,
  "brake_h72": 0.4,
  "brake_h96": 0.25
 },
 "reason": "revert v011: the weaker brake gained 0.001 on the practice metric (noise) and pushed the severity-0.5 viral peak to 43 mg/L, out of U4's 10-40 band; the influenza half of this key still needs the early IFN-alpha brake",
 "cases": [],
 "metric_before": 1.225,
 "metric_after": 1.226,
 "ci95_after": [
  0.953,
  1.526
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.767,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.255
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:01:22+00:00"
}
```

```json
{
 "round": 13,
 "form": "control_points",
 "box": "disease_adult_onset_still",
 "target": [
  "severity_peak_gain"
 ],
 "before": {
  "severity_peak_gain": 1.6
 },
 "after": {
  "severity_peak_gain": 1.0
 },
 "reason": "in the 7 practice AOSD cases with z fitted, the more severe ones (rubric A3-A4: MAS, DIC, organ failure) have the lower fitted z1 (-2.2, -2.1 at 0.75-0.8; +0.8, +0.9 at 0.55-0.6): AOSD severity in this rubric is mostly MAS / organ involvement, which is IFN-gamma / IL-18 driven rather than IL-6 driven, so severity should not raise the CRP drive; gain set to 1 (no severity effect)",
 "cases": [
  "CRP_ADULT_ONSET_STILL_PMC13271067",
  "CRP_ADULT_ONSET_STILL_PMC4307634",
  "CRP_ADULT_ONSET_STILL_PMC13632789",
  "CRP_ADULT_ONSET_STILL_PMC5919867"
 ],
 "metric_before": 1.226,
 "metric_after": 1.22,
 "ci95_after": [
  0.95,
  1.517
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.255
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:01:38+00:00"
}
```

```json
{
 "round": 14,
 "form": "control_points",
 "box": "disease_acute_pyelonephritis",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.1
 },
 "after": {
  "push_h240": 0.06
 },
 "reason": "the held 0.1 after day 10 kept the drained renal abscess case at 99 mg/L through day 49 while CRP drifted down to 29 and 7 mg/L; an abscess that has been drained resolves over weeks, so the long-run drive is lowered to 0.06 (still well above the uncomplicated-pneumonia residual)",
 "cases": [
  "CRP_ACUTE_PYELONEPHRITIS_PMC10602843"
 ],
 "metric_before": 1.22,
 "metric_after": 1.233,
 "ci95_after": [
  0.972,
  1.522
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.665,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.255
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:02:02+00:00"
}
```

```json
{
 "round": 15,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "push_h168"
 ],
 "before": {
  "push_h168": 0.13
 },
 "after": {
  "push_h168": 0.1
 },
 "reason": "the milder COVID-19 cases end their drive in the second week (79 mg/L on day 9-10 down to 2 mg/L by day 17; 145 to 5 mg/L between day 7 and 10); push at day 7 lowered 0.13 -> 0.10 so the day 7-10 fall is steeper before the 0.015 convalescent tail",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7362677",
  "CRP_INFLUENZA_COVID19_PMC7675634"
 ],
 "metric_before": 1.233,
 "metric_after": 1.235,
 "ci95_after": [
  0.968,
  1.528
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.665,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.262
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:02:15+00:00"
}
```

```json
{
 "round": 16,
 "form": "control_points",
 "box": "disease_acute_pyelonephritis",
 "target": [
  "push_h240"
 ],
 "before": {
  "push_h240": 0.06
 },
 "after": {
  "push_h240": 0.1
 },
 "reason": "revert v014: lowering the held drive also lowered the pchip curve between day 7 and 10 and cost the three slow cases more than it gained on the one long tail (pyelonephritis 0.581 -> 0.665)",
 "cases": [
  "CRP_ACUTE_PYELONEPHRITIS_PMC12580336",
  "CRP_ACUTE_PYELONEPHRITIS_PMC12584081",
  "CRP_ACUTE_PYELONEPHRITIS_PMC10602843"
 ],
 "metric_before": 1.235,
 "metric_after": 1.222,
 "ci95_after": [
  0.943,
  1.53
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.262
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:02:39+00:00"
}
```

```json
{
 "round": 17,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "push_h168"
 ],
 "before": {
  "push_h168": 0.1
 },
 "after": {
  "push_h168": 0.13
 },
 "reason": "revert v015: the steeper day 7-10 fall helped neither mild case (the held tail after 240 h dominates them) and cost the severe late presenters (influenza/COVID-19 1.255 -> 1.262)",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7362677",
  "CRP_INFLUENZA_COVID19_PMC7725631"
 ],
 "metric_before": 1.222,
 "metric_after": 1.22,
 "ci95_after": [
  0.95,
  1.517
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.255
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:02:52+00:00"
}
```

```json
{
 "round": 18,
 "form": "control_points",
 "box": "disease_influenza_covid19",
 "target": [
  "severity_peak_gain"
 ],
 "before": {
  "severity_peak_gain": 3.0
 },
 "after": {
  "severity_peak_gain": 3.5
 },
 "reason": "all four severe (0.8-0.95) COVID-19 cases fit with positive z1 (+0.6 to +2.3), i.e. the box under-draws severe viral pneumonia, whose CRP is routinely 100-250 mg/L in the inflammatory phase; gain 3.0 -> 3.5 raises severity-1.0 push by about 17% and leaves severity 0.5 (U4) untouched",
 "cases": [
  "CRP_INFLUENZA_COVID19_PMC7279948",
  "CRP_INFLUENZA_COVID19_PMC7559384",
  "CRP_INFLUENZA_COVID19_PMC7675634",
  "CRP_INFLUENZA_COVID19_PMC7725631"
 ],
 "metric_before": 1.22,
 "metric_after": 1.219,
 "ci95_after": [
  0.948,
  1.517
 ],
 "by_diagnosis_after": {
  "acute_pyelonephritis": 0.581,
  "adult_onset_still": 1.749,
  "bacterial_pneumonia": 0.946,
  "influenza_covid19": 1.252
 },
 "hard_tests_exit_code": 0,
 "logged_at": "2026-11-09T12:03:22+00:00"
}
```

```json
{
 "round": "note-after-v018",
 "form": "control_points",
 "box": "all disease boxes",
 "target": "form (not switched)",
 "before": "control_points",
 "after": "control_points",
 "reason": "loop stopped: v014-v018 are five consecutive rounds without a practice gain of 0.005 or more over v013 (1.220); final = v013",
 "form_change_reason": "Recorded, not acted on (this batch does not run A2). Curve the control-point form cannot draw: for a patient first seen late (first CRP at or after 240 h: 9 of 26 practice cases = 6 AOSD, 1 pneumonia, 2 COVID-19) every disease box is flat after 240 h by construction (boxes.py holds the last grid value), and z1 only rescales it, so the prediction after the first two points is a flat line at their level, while the real course falls after admission because treatment starts. Chain: (1) flat predictions for late presenters <- (2) the box clock is hours since onset and the grid ends at 240 h <- (3) the disease box has no treatment / presentation input, so the time of the fall is not knowable from its inputs (FACTS.md item 4 already lists this). Layer 3 is a design decision (CEO brief 2026-11-09 and foreman 15:49 box design: h takes only time and severity). An nn box would fix layer 2 (it can draw beyond 240 h) but not layer 3, so switching to A2 would not draw this curve either; the fix sits in the box inputs, which is the CEO's call.",
 "logged_at": "2026-11-09T12:04:37+00:00"
}
```
