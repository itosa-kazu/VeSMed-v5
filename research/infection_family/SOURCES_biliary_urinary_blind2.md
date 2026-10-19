# SOURCES — group `biliary_urinary`, round 2 (blind set, 2026-10-19)

Search tool: Europe PMC REST (`search`, `resultType=core`, then `fullTextXML`), `OPEN_ACCESS:y` and a CC licence only. Every PMCID listed in the round-1 SOURCES files (all groups) and every file in `cases/` was skipped. About 9,900 distinct Europe PMC records were retrieved with 40 queries. Then 5,100 full texts (with overlap) were scored automatically for day-level lab tables, dated numeric mentions of temperature/WBC/CRP/procalcitonin/creatinine/lactate, and target words. The top-ranked ones, plus every plausible title, were read by hand (listed below).

Ways the net was widened this round (as asked):
- Article-type-free full-text queries ("year-old" + disease + "hospital day"/"day 3" + lab names), so case reports not tagged as such were included.
- Teaching-case, stewardship-vignette, pharmacokinetic/TDM, oral step-down, OPAT/telemedicine, POCUS and biomarker-kinetics papers.
- Journal-targeted queries: IJU Case Reports, Acute Medicine & Surgery, DEN Open, Clin J Gastroenterol, Surgical Case Reports, J Surg Case Rep, Int J Surg Case Rep, Internal Medicine, J Gen Fam Med, J Rural Med, IDCases, J Pharm Health Care Sci, Antibiotics, J Infect Chemother.
- Table-shape queries ("day 1" AND "day 3" AND "day 5/7" + disease + CRP/WBC), which find day-by-day lab tables in any article type.
- Adjacent-topic papers whose patient might be textbook: imaging technique (CEUS, Doppler, scintigraphy), marker (CA19-9), drug adverse event (ceftriaxone pseudolithiasis or encephalopathy), and rare-organism reports whose clinical course could be ordinary.

**Result: 1 of 4 targets meets the data bar, and it has host caveats. A second target is filled only below the data bar. Targets 2 and 3 have no usable case.**

| # | Target | Case | Status |
|---|---|---|---|
| 1 | 急性腎盂腎炎（非閉塞性）/ acute pyelonephritis without obstruction | `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | accepted, **atypical host** (solitary kidney after nephroureterectomy); second case not found |
| 2 | 閉塞性腎盂腎炎 / obstructive pyelonephritis (stone, stent or nephrostomy) | — | **not found** |
| 3 | 急性胆管炎 / acute cholangitis (new) | — | **not found** |
| 4 | 急性胆嚢炎 / acute calculous cholecystitis (new) | `CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644` | accepted **BELOW THE DATA BAR**; atypical host (obesity, NASH cirrhosis) |

---

## Accepted cases

### 1. `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` — 急性腎盂腎炎（非閉塞性、大腸菌菌血症）/ acute pyelonephritis without obstruction, Escherichia coli bacteremia

- **Title:** A Case Report of Left Pyelonephritis With Low-Grade Contralateral Vesicoureteral Reflux After Robot-Assisted Right Nephroureterectomy
- **Authors:** Kusano S, Tobu S, Yukimoto M, Matsushita K, Maeda A, Kakinoki Y, Kakinoki H, Kawasaki M, Noguchi M (Saga University, Japan)
- **Journal / year:** IJU Case Reports 2026;9(5) (published 17 Aug 2026). doi:10.1002/iju5.70251
- **IDs:** PMC13482164 / PMID 42614510 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC13482164/
- **License:** "This is an open access article under the terms of the http://creativecommons.org/licenses/by/4.0/ License, which permits use, distribution and reproduction in any medium, provided the original work is properly cited."
- **Why accepted:** The infection course is textbook. A 73-year-old woman had fever and malaise (day −4), then cloudy urine and left flank discomfort (day −3), and left costovertebral angle tenderness on admission. WBC was 25.2 ×10⁹/L, CRP 200 mg/L and creatinine 1.52 mg/dL. Non-ESBL *Escherichia coli* grew in both blood and urine, and CT showed no hydronephrosis. She was cured with antibiotics alone (ceftriaxone, then cefazolin, then oral fosfomycin; 15 days in total). WBC normalised by day 2–4 and CRP fell to 50 mg/L by day 4. No obstruction relief or drainage was needed.
- **Why it is not a clean typical case:** The host is unusual, and that is why the paper exists. She had a solitary kidney 16 days after right robot-assisted radical nephroureterectomy for urothelial carcinoma (after neoadjuvant gemcitabine plus cisplatin), and a urethral catheter until POD 7. CT showed an acute focal bacterial nephritis (wedge-shaped) pattern, and grade 1 contralateral VUR was seen on day 5 and resolved spontaneously. By definition this is "complicated" pyelonephritis. It is the only candidate among roughly 15 full texts that has both a pyelonephritis course without obstruction and 3 or more dated points.
- **Data quality:** Table 1 gives readmission days 0/1/2/4 and a POD-120 follow-up: WBC 5 points, creatinine 5, CRP 3. There are no vital signs and no temperatures (fever appears only as a symptom), and no urinalysis values (no pyuria count). The antibiotic start day is inferred from a 15-day course ending on POD 30, which gives day 0.
- **Caveats:** The creatinine baseline shifted after the nephrectomy (0.77–0.85 mg/dL before surgery, 1.16 mg/dL at POD 120), so the AKI is mild against the new baseline. Table 1 rows from before the illness (outpatient, preoperative and POD 1, which reflect the surgery) are kept unscored in `pre_illness_labs`.

### 4. `CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644` — 急性結石性胆嚢炎 / acute calculous cholecystitis — **BELOW THE DATA BAR**

- **Title:** An obese patient with acute cholecystitis, nonalcoholic steatohepatitis and cirrhosis: A case report
- **Authors:** Zuiki T, Ohki J, Horiuchi T, Lefor AK, Shirakata F, Hirota Y, Hirota N (Japan)
- **Journal / year:** International Journal of Surgery Case Reports 2020;67:45–50. doi:10.1016/j.ijscr.2020.01.028
- **IDs:** PMC6997644 / PMID 32007863 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6997644/
- **License:** "This is an open access article under the CC BY license (http://creativecommons.org/licenses/by/4.0/)."
- **Why typical (disease course):** Severe abdominal pain, with right upper quadrant rebound tenderness and a positive Murphy sign. US and MRI showed multiple gallstones, a distended gallbladder (104 × 53 mm) and a 6 mm wall. WBC rose from 5.25 to 10.65 ×10⁹/L and CRP from 2.3 to 45 mg/L between day 0 and day 1. A 39.5 °C fever developed despite antibiotics. Laparoscopic cholecystostomy on day 2 was followed by defervescence on day 4, and interval subtotal cholecystectomy was done on day 92. The paper's point is managing obesity and cirrhosis before interval surgery, not the cholecystitis course.
- **Why below the bar:** WBC, CRP and creatinine have only 2 dated points each (day 0 and day 1). Temperature has 1 numeric value (day approximate) plus a qualitative "afebrile" on day 4, which the loader cannot parse. No labs are reported after the drainage. It was accepted only because none of the 15 cholecystitis full texts read this round was both typical and data-complete (see rejected list), as the instructions allow.
- **Caveats:** Host is atypical: BMI 39, NASH cirrhosis found during this admission (irregular liver surface, splenomegaly, platelets about 110–120 ×10⁹/L, INR 1.31), and TG18 grade III because of hypoxemia (PaO₂ 50 torr, SaO₂ 87.9 % on day 1, FiO₂ not stated). The initial antibiotic is not named and its start day is assumed (day 0); cefoperazone-sulbactam is named only around the drainage. Symptom onset is not stated. ALP method is presumably JSCC (reference not printed).

---

## Not found

### 1 (second case). 急性腎盂腎炎（非閉塞性）/ acute pyelonephritis without obstruction — no further usable case

Same picture as round 1. Typical pyelonephritis is published only as a single-time-point vignette (POCUS, imaging, ED teaching), as a cohort or trial without individual courses, or as a case whose point is something atypical (AFBN with negative cultures, DKA, septic cardiomyopathy, rare organisms, renal vein thrombosis, hematoma, anatomical anomalies, pregnancy). The best below-bar candidate, PMC6820168 patient 2, is culture-negative AFBN with only 2 CRP values, so it was not structured.

### 2. 閉塞性腎盂腎炎 / obstructive pyelonephritis — no usable typical case

About 1,000 records were retrieved and 975 full texts scored, with Western ("infected obstructed kidney", "obstructing ureteral stone", "emergent decompression") and Japanese ("obstructive pyelonephritis", PMX/thrombomodulin) vocabulary. Stone-related obstructive urosepsis reports are either cohorts (septic-shock predictors, nomograms, decompression timing), single-time-point images, or cases built around a complication: sepsis-induced coagulopathy with pseudoaneurysm after PCN, VA-ECMO, septic cardiomyopathy, Takotsubo, hyperammonemia, duodenal injury from PCN, bilateral obstruction on dialysis, or non-stone obstruction (prolapse, hernia, tumour, catheter). None had 3 dated points for two core variables together with a stated stent or nephrostomy day.

### 3. 急性胆管炎 / acute cholangitis (new case) — no usable typical case

About 2,000 biliary full texts were scored. The cholangitis reports are dominated by malignant, post-surgical-anatomy (choledochojejunostomy, Billroth II, Roux-en-Y), immune-checkpoint, IgG4, eosinophilic, parasitic, rare-organism or complication-focused cases. The few textbook Charcot-triad presentations with choledocholithiasis (for example PMC2631492, Lactococcus) give only admission labs and no ERCP day. One candidate with serial labs (PMC7231816) has concomitant acute gangrenous cholecystitis, so it is a cholangitis + cholecystitis overlap, and it has no temperatures and mislabelled units. It was rejected for the same reason round 1 rejected PMC8921956.

---

## Rejected candidates (one line each; full texts read unless marked "title")

### Target 1 — acute pyelonephritis
- PMC6820168 (Can J Kidney Health Dis 2019, AFBN two cases) — patient 2 typical-looking but culture-negative AFBN; CRP 2 points, WBC/T 1 point; ESBL patient 1 single time point.
- PMC13279169 (Radiol Case Rep 2026, AFBN by CEUS) — admission labs only; diagnosis-technique paper.
- PMC11543303 (JMA J 2024, AFBN fetal position) — image vignette, no labs.
- PMC10968913 (periportal edema in APN, MDPI) — single time point; imaging-sign paper.
- PMC5215196 (renal sonopalpation, 4 ED cases) — single time point each.
- PMC9635810 (UTI-associated septic cardiomyopathy) — DKA, intubation, septic cardiomyopathy; atypical.
- PMC13157875 (Cureus 2026, antibiotic allergy, renal infection and DKA) — DKA and recurrent infection; 2 lab points.
- PMC13482164 — accepted (see above).
- PMC10661281 (2023, precision-medicine APN management) — hypothetical case example, not a real patient.
- PMC7399849 (stewardship review with 13 clinical examples) — one-sentence catheter urosepsis vignette; no data.
- PMC6416675 (cefoxitin for ESBL UTI) — case series without individual courses.
- PMC7823373 (Antibiotics 2021, FQ MIC and APN outcome) — cohort.
- PMC9118732 (pivmecillinam step-down trial) — trial, no individual data.
- PMC8513358 (presepsin in UTI) — cohort.
- PMC10713371 (Intern Med 2023, ceftriaxone pseudolithiasis, 2 cases) — underlying infection was pneumonia, not APN.
- Title-level: PMC12618100 (renal vein thrombosis), PMC10920403 / PMC7201669 / PMC6613477 (scrub typhus APN), PMC9874170 (AFBN negative pyuria), PMC12701845 (AFBN with toxic rash), PMC13085019 (AFBN with MERS), PMC13571836 (ITP in medullary sponge kidney), PMC8710189 (crossed fused ectopia), PMC11502730 / PMC13197880 (Wunderlich), PMC12323149 (Candida), PMC3951960 (MERS), PMC12396406 / PMC11649334 (hematoma), PMC12046936 (subacute thyroiditis), PMC13423195 (postpartum), PMC10587731 (enterococcal pyuria), PMC12947869 (quadriplegia), PMC13006164 (graft), emphysematous / xanthogranulomatous titles (many).

### Target 2 — obstructive pyelonephritis
- PMC11131197 (BMC Urol 2024, coagulopathy after PCN) — bilateral stones, CKD on haemodialysis, Enterococcus, pseudoaneurysm bleeding; atypical.
- PMC10914545 (pyelonephritis from complete uterine prolapse) — bilateral non-stone obstruction relieved by vaginal ring and catheter; WBC 2 points only.
- PMC8365400 (Clin Case Rep 2021, "Is it just an obstructive pyelonephritis?") — follicular lymphoma compression; image vignette.
- PMC10749808 (Intern Med 2023, duplicated ureter with calculi) — anatomical anomaly; image vignette.
- PMC11922156 (Arch Clin Cases 2025, E. faecium ureterolithiasis) — elective URS in a high-risk patient; no acute data.
- Title-level: PMC9807351 (VA-ECMO for septic cardiomyopathy), PMC12981643 (LV dysfunction reversal after PCN, bilateral stones), PMC6125799 (hyperammonemic encephalopathy), PMC7377657 (Takotsubo), PMC10439669 (post-splenectomy OPSI), PMC8741385 (duodenal injury during PCN), PMC12500404 (catheter-induced obstruction), PMC12661154 (crossed ectopia, postpartum), PMC7117853 (false-positive pregnancy test), PMC12212930 (renal pelvis cancer), PMC10256872 (fungus ball), PMC11296431 / PMC7066822 / PMC11279065 / PMC11832297 / PMC13335030 / PMC12288258 (cohorts), PMC5690798 (laparoscopic ureterolithotomy series).

### Target 3 — acute cholangitis
- PMC2631492 (Lactococcus cholangitis) — textbook Charcot triad with CBD stone, but admission labs only and no ERCP day.
- PMC3124318 (nasobiliary tube complication) — complication-focused; single time point.
- PMC7231816 (destructive cholecystitis + choledocholithiasis) — cholecystitis/cholangitis overlap; no temperature; µmol/L values labelled mg/dL.
- PMC11239259 (CA19-9 with cholecystitis and CBD stone) — afebrile, painless; marker paper.
- PMC5075560 (crowned dens syndrome after ERCP) — second fever from pseudogout dominates the course.
- PMC5178075 (cefuroxime liver injury after ERCP) — no cholangitis (afebrile, normal inflammatory markers).
- PMC8161626 (Cronobacter) — cirrhosis with TIPS, drained by cholecystostomy, no CBD stone.
- PMC11362765 (Micrococcus lylae), PMC5337472 (Neisseria subflava, cholangiocarcinoma), PMC11518605 (Kluyvera, post-Whipple metastatic cancer), PMC6365812 (Kluyvera, cholangiocarcinoma stent) — rare organisms plus malignant or post-surgical hosts.
- PMC13328934 (two benign biliary strictures) — painless jaundice, no cholangitis.
- PMC11322515 (bedside cholangioscopy, 30 patients) — aggregate data only.
- PMC13445689 (LLM vs experts in cholangitis) — board-question vignettes, synthetic.
- PMC12476881 (recurrent choledocholithiasis after failed ERCPs), PMC4788912 (Crigler-Najjar) — atypical; single time point.
- Title-level: PMC12681327 / PMC11390286 / PMC8202549 / PMC10937101 (checkpoint-inhibitor cholangitis), PMC12378366 (HIV cholangiopathy), PMC8638779 (murine typhus), PMC7861067 (ascariasis), PMC10824232 (melioidosis), PMC12721365 (endotoxin/adipose, AOSC), PMC13626796 (aneurysm rupture), PMC12350749 (factor V deficiency, cancer), PMC6027841 / PMC3661971 (thrombomodulin DIC studies), PMC7245684 / PMC10860495 (biomarker studies), PMC12918533 (multicentre study).

### Target 4 — acute cholecystitis
- PMC6997644 — accepted below the data bar (see above).
- PMC6708993 (robotic cholecystectomy, 3 cases) — case 3 typical calculous empyema but WBC 2 points, temperature 1; cases 1–2 gangrenous or perforated.
- PMC4446664 ("old man gallbladder syndrome") — gangrenous; temperature 2 points, WBC 1 numeric value plus qualitative ones.
- PMC8429281 (Intern Med, ETGBD after Billroth II) — typical calculous AC but admission labs only; PTGBD day not exact.
- PMC8733902 (septic shock as first presentation) — acalculous perforated gangrenous cholecystitis with abscess; admission labs only.
- PMC8159301 (elevated hemidiaphragm, 2 cases) — perforation with liver abscess (case 1), acalculous (case 2).
- PMC7231816 — overlap with choledocholithiasis/cholangitis (see target 3).
- PMC11239259 — afebrile, painless; CBD stone.
- PMC12702827 (Dig Endosc 2025, EUS-GBD in a 93-year-old) — recurrent cholecystitis after PTGBD dislodgement; one CRP value.
- PMC10258093 (Intern Med 2023, TG18 misjudgment in older patients) — retrospective study.
- PMC12008993 (Cureus 2025, cholecystitis in cirrhosis) — decompensated Child B cirrhosis, afebrile, normal WBC.
- PMC12683906 (gangrenous cholecystitis with DKA) — DKA, no leukocytosis, negative Murphy sign.
- PMC13008822 (cholecystitis after spinal cord injury) — trauma host; admission labs only.
- PMC7414827 (severe gallbladder empyema) — epigastric-only presentation, negative Murphy sign; single time point.
- PMC8161626 — see target 3.
- Title-level: PMC13121280 (scrub typhus), PMC7654559 (after colonoscopy), PMC10218476 / PMC12414525 / PMC13423777 / PMC5109577 (acalculous), PMC13557047 / PMC11260594 (volvulus), PMC13401463 / PMC8639425 / PMC12720330 / PMC11981353 (hemorrhagic), PMC10276982 / PMC11193026 (xanthogranulomatous), PMC10688239 / PMC7733147 (emphysematous), PMC12857235 (after endoscopic gallbladder stenting), PMC13406631 (LVAD), PMC12711414 (acquired hemophilia), PMC11441718 (decompensated cirrhosis), PMC12999374 (Shewanella), PMC11294982 (leptospirosis), PMC13395544 (Japanese spotted fever), PMC12783863 (synchronous appendicitis), PMC9229936 (liver abscess).

---

## Outside-vocabulary findings kept (not scored)

- `cloudy_urine` — cloudy urine reported as a symptom (PMC13482164, day −3).
- `renal_wedge_shaped_hypoenhancement_on_ct` — wedge-shaped hypoenhancing areas, acute focal bacterial nephritis pattern (PMC13482164, day 0).
- `vesicoureteral_reflux_on_cystography` — grade 1 VUR on day 5, resolved by about day 36 (PMC13482164).
- `solitary_kidney_after_nephroureterectomy` — host context (PMC13482164).
- `murphy_sign` — clinical Murphy sign positive (PMC6997644; also mapped to `right_upper_quadrant_tenderness`).
- `gallstones_on_imaging` — multiple gallstones on US/MRI (PMC6997644).
- `gallbladder_distension` — 104 × 53 mm gallbladder (PMC6997644).
- `irregular_liver_surface_on_imaging` — cirrhotic liver contour on CT (PMC6997644).
- `obesity` — BMI 39 kg/m² (PMC6997644).
- `serum_total_cholesterol`, `serum_cholinesterase` — routine Japanese chemistry panel items (PMC6997644).
