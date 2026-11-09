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
