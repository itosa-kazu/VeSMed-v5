# SOURCES — group `biliary_urinary` (2026-10-19)

Search tool: Europe PMC REST (`search` + `fullTextXML`), open-access + CC licence only. Queries were run by title, abstract and full text, then every hit was scored automatically for day-level lab tables, day mentions, lab mentions and temperature mentions, and the top-ranked full texts were read by hand. About 3,000 Europe PMC records (with overlap between queries) were scored in total across the five targets. The full texts actually read are listed below.

Result: 3 of 5 targets have an accepted case. Targets 1 and 2 have **no usable typical case** (see the "Not found" section). I did not swap in an atypical case without saying so.

| # | Target | Accepted case | Status |
|---|---|---|---|
| 1 | 急性腎盂腎炎（単純性）/ acute uncomplicated pyelonephritis | — | **not found** (16 full texts read) |
| 2 | 閉塞性腎盂腎炎・膿腎症 / obstructive pyelonephritis with hydronephrosis | — | **not found** (14 full texts read) |
| 3 | 急性胆管炎（総胆管結石）/ acute cholangitis, choledocholithiasis | `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | accepted, with caveats |
| 4 | 急性胆管炎（2例目）/ acute cholangitis, second case, different cause | `CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413` | accepted, with caveats |
| 5 | 急性胆嚢炎 / acute calculous cholecystitis | `CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169` | accepted; gallstones not reported |

---

## Accepted cases

### 3. `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` — 急性胆管炎（総胆管結石）/ acute cholangitis due to choledocholithiasis

- **Title:** Extended-Spectrum Beta-Lactamase Escherichia coli-Associated Acute Cholangitis: Uncommon Patient Characteristics and Clinical Implications
- **Authors:** Qasim A, Lee S, Alemam A, Khaja M, Dev A
- **Journal / year:** Cureus 2024;16(2):e54533. doi:10.7759/cureus.54533
- **IDs:** PMC10956482 / PMID 38516487 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10956482/
- **License:** "This is an open access article distributed under the terms of the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use, distribution, and reproduction in any medium, provided the original author and source are credited."
- **Why typical:** 76-year-old woman with a complete Charcot triad (fever 103 °F, right upper quadrant tenderness, scleral icterus), leukocytosis, a cholestatic-plus-hepatocellular enzyme rise, AKI and INR 1.5 (moderate-to-severe grade). MRCP shows a 6 mm common bile duct stone. Urgent ERCP with a plastic stent is followed by a prompt fall in bilirubin, transaminases, INR and creatinine. *Escherichia coli* bacteremia, the commonest organism. The "uncommon" in the title refers to ESBL production without the usual risk factors, not to the clinical course.
- **Data quality:** Table 1 has 23 analytes on hospital days 1/3/5/10, i.e. day 0/2/4/9 (WBC, creatinine and bilirubin 4 points each, lactate 3 points). Vitals only at presentation. Antibiotics are dated (day 0); ERCP and the meropenem switch are dated approximately.
- **Caveats:** Post-ERCP pancreatitis (lipase 1,495 U/L on day 2) and a second WBC peak (36 k/µL on day 4, with altered mental status and an ICU transfer) overlap the cholangitis course. Only one temperature. The ERCP day is approximate (the day after the "day two" MRCP is not stated; recorded as day 1). The day-0 ultrasound showed no duct dilation (CBD 6.2 mm). Discharge day is not given.

### 4. `CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413` — 急性胆管炎（胆嚢摘出後の総胆管胆泥、中等症）/ acute cholangitis, second case (post-cholecystectomy CBD sludge, grade II)

- **Title:** When Current Severity Overrides Reassuring Findings: TG18-Guided Biliary Drainage in ERCP-Confirmed Purulent Cholangitis
- **Authors:** Taha HM, Taha KH
- **Journal / year:** Clinical Case Reports 2026;14(10):e73674. doi:10.1002/ccr3.73674
- **IDs:** PMC13633413 / PMID 42829516 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC13633413/
- **License:** "This is an open access article under the terms of the http://creativecommons.org/licenses/by/4.0/ License, which permits use, distribution and reproduction in any medium, provided the original work is properly cited."
- **Why typical:** A teaching case on Tokyo Guidelines 2018 severity-driven management, not a rare entity. 42-year-old man with a complete Charcot triad, WBC 14.2, CRP > 100 mg/L, cholestatic/hepatocellular enzyme rise, mild intrahepatic duct dilation and distal CBD filling defects on CT. Fever persists on piperacillin-tazobactam (38.9 → 38.5 → 38.3 °C) until ERCP on day 3, which finds purulent bile and sludge. Fever is gone within 24 h, and all markers normalize by month 3. A documented normal baseline 7 days earlier pins the onset.
- **Data quality:** Excellent. Table 1 covers day −7, 0, 2, 5, "7–8" and month 3 for 15 analytes. Daily temperature runs day 0–2, then a qualitative afebrile record (day 4 approximate, day 6). Antibiotic and ERCP days are explicit; discharge on day 6.
- **Caveats:** The cause is CBD sludge after cholecystectomy, not a dominant stone (the authors cannot exclude microlithiasis or a passed stone), so it is used as the "different cause" cholangitis. The peaks are extreme: total bilirubin 26 mg/dL one week after a normal value, ALT 1,020 U/L and amylase 4,830 U/L. The authors cannot exclude concurrent mild biliary pancreatitis or hypoxic hepatopathy. Drainage was delayed by resources, and blood and bile cultures were negative. No original images are published (the archive could not be retrieved; the ERCP figure is a schematic). The article is very recent (October 2026). Day 0 CRP is censored (> 100 mg/L).

### 5. `CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169` — 急性胆嚢炎 / acute cholecystitis (calculous status not reported)

- **Title:** Signal Intensity of Superb Microvascular Imaging Correlates with the Severity of Acute Cholecystitis
- **Authors:** Tomizawa M, Shinozaki F, Motoyoshi Y, Sugiyama T, Yamamoto S, Ishige N
- **Journal / year:** Case Reports in Gastroenterology 2016;10(2):452–458. doi:10.1159/000446765
- **IDs:** PMC5043169 / PMID 27721732 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5043169/
- **License:** "This article is licensed under the Creative Commons Attribution-NonCommercial-4.0 International License (CC BY-NC) (http://www.karger.com/Services/OpenAccessLicense). Usage and distribution for commercial purposes requires written permission."
- **Why typical:** 84-year-old man, 3 days of right upper abdominal pain, WBC 11.4 and CRP 15.3 mg/dL, a distended gallbladder with wall thickening and a sonographic Murphy sign, no cholestasis, mild (Tokyo Guidelines) grade. Cefazolin from day 0 fails by day 2 (38.7 °C, WBC 15.6, CRP 19.6, a thicker wall with a sonolucent layer). PTGBD on day 2 brings defervescence the next day, normalization by day 9 and discharge on day 16. This is the textbook pathway; the paper's point is a Doppler technique, not the disease course.
- **Data quality:** Table 1 at days 0, 2 (PTGBD), 9 and 16 (WBC, CRP, Hb, platelets, bilirubin, ALP, AST, ALT, GGT). Temperature on days 2 and 3 only. Antibiotic and drainage days are explicit.
- **Caveats:** **Gallstones are never mentioned** (no stone, sludge or cystic-duct calculus), so the calculous label of target 5 is not verified. I accepted it because none of the 6 other cholecystitis full texts I read was both typical and data-complete (about 360 cholecystitis records were scored). Admission temperature is not reported, and no cultures are reported. Units: T-Bil is labelled "g/dl" (a typo for mg/dL), platelets are ×10⁴/µL (converted), and the ALP reference is JSCC 115–359.

---

## Not found

### 1. 急性腎盂腎炎（単純性）/ acute uncomplicated pyelonephritis — no usable typical case

16 full texts were read (listed below) and about 800 records were scored automatically. Published single cases of uncomplicated pyelonephritis almost always exist because something else is unusual: a rare or resistant organism, an anatomical anomaly, pregnancy or the postpartum period, renal infarction or hematoma, AKI needing dialysis, an incidental tumour, or septic emboli. The few typical ones report labs at a single time point.

The closest candidate was **PMC9082870** (J Med Case Rep 2022, "Early diagnosis of sepsis using an E-health application…": 86-year-old woman, *E. coli* acute pyelonephritis with bacteremia and sepsis, cefotaxime plus amikacin). It **fails the data bar**: only creatinine has 3 or more dated values. Temperature and lactate have 2 each, and the vital-sign curves are figure-only. It was not structured.

### 2. 閉塞性腎盂腎炎・膿腎症 / obstructive pyelonephritis with ureteral stone — no usable typical case

14 full texts were read and about 1,000 records were scored. Ureteral-stone urosepsis cases treated by stent or nephrostomy are reported either as single-time-point vignettes (POCUS series, quiz images, ED cases) or for an atypical point: an obstructing tumour, pregnancy, pheochromocytoma, bilateral stones in a ventilator-dependent host, a diagnostic trap, drug neurotoxicity, urinothorax or a calyceal rupture. None had 3 dated points for two of the required variables.

---

## Rejected candidates (one line each)

### Target 1 — acute pyelonephritis (full texts read)
- PMC5343142 (JMM Case Rep 2017, novel ST *E. coli*) — infected renal cyst needing drainage; single-time-point labs.
- PMC7388663 (J Gen Fam Med 2020, ESBL oral-antibiotic case series) — cancer-centre patients; no day-level data.
- PMC10951936 (Cureus 2024, APN and incidental diagnosis) — ciprofloxacin failure; GIST; single time point.
- PMC10224773 (Cureus 2023, VUR after cystitis/APN) — infant.
- PMC6312905 (Infect Chemother 2018, ciprofloxacin failure) — treatment-failure theme; ESBL; course in figure only.
- PMC13476155 (Cureus 2026, mother–infant dyad) — postpartum mother, no CVA tenderness, single time point.
- PMC9082870 (J Med Case Rep 2022, E-health early warning) — closest typical case; fails data bar (see above).
- PMC11330189 (Cureus 2024, four AmpC *E. coli* cases) — admission/discharge values only; mixed sites.
- PMC13097013 (Radiol Case Rep 2026, DWI in APN, 2 cases) — imaging-focused; single time point; biliary dilation confounder.
- PMC9365028 (Cureus 2022, bilateral APN with AKI needing hemodialysis) — HIV, creatinine 8.7, dialysis; atypical.
- PMC8645171 (Clin Case Rep 2021, *S. saprophyticus* bacteremia) — rare/resistant organism; stones.
- PMC8147929 (Antibiotics 2021, XDR ESBL *E. coli*) — resistant organism, ceftriaxone failure, no lab series.
- PMC9375650 (Am J Case Rep 2022, pregnant, septic shock, DJ stents) — pregnancy, 30-day prodrome, 2 lab time points.
- PMC7872795 (Intern Med 2021, severe AKI with kidney enlargement) — NSAID exposure, oliguric AKI, kidney biopsy; atypical.
- PMC13370282 (Front Med 2026, uremia after APN) — anuric AKI from acute tubulointerstitial nephritis, steroids; atypical.
- PMC4278017 (J Korean Med Sci 2015, megalocytic interstitial nephritis) — oliguric AKI, biopsy, steroids; atypical.
- Title-level exclusions: PMC8461981, PMC9960629, PMC10746031, PMC9233159, PMC3465865 (rare organisms: *Enterococcus hirae*, *Trueperella*, *Aerococcus*/*Actinotignum*, *Lactobacillus*); PMC10097463, PMC12767990 (septic pulmonary embolism); PMC13621730, PMC13044470, PMC13218712, PMC7053676 (ovarian vein thrombosis / postpartum); PMC13125564 (interstitial nephritis); PMC6994777 (FDG-PET in PUO); PMC12893232 (acalculous cholecystitis "pitfall"); PMC10948085 (aortic dissection mimic); PMC4351339 (intrathoracic kidney); PMC5134285 (hereditary spherocytosis).

### Target 2 — obstructive pyelonephritis (full texts read)
- PMC6286750 (Case Rep Urol 2018, early stone manipulation, 3 cases) — no serial labs.
- PMC12043385 (Case Rep Urol 2025, recurrent urosepsis after stent removal) — post-procedural; no serial data.
- PMC12921375 (Cureus 2026, enterococcal bacteremia despite normal urinalysis) — diagnostic-trap framing; serial values figure-only; inactive initial antibiotic.
- PMC8958141 (Cureus 2022, COVID-era diagnostic bias) — diagnostic trap.
- PMC8633641 (Oxf Med Case Rep 2021, PMX + hydrocortisone) — obstruction by urothelial carcinoma.
- PMC9375650 (Am J Case Rep 2022) — pregnancy; renal calyceal stones; 2 time points.
- PMC8947949 (Cureus 2022, bilateral infected stones) — ventilator-dependent anoxic-encephalopathy host, bilateral obstruction, *Proteus*; only creatinine serial.
- PMC10710362 (Case Rep Urol 2023, "A peculiar cause of shock") — pheochromocytoma and xanthogranulomatous pyelonephritis.
- PMC9010570 (Clin Case Rep 2022, obstructive hydronephrosis with urosepsis) — image quiz; UPJ stricture; no data.
- PMC12487450 (Int J Emerg Med 2025, POCUS case series) — atypical presentations; single time point.
- PMC12889321 (Ann Med Surg 2026) — cefepime neurotoxicity, VP shunt.
- PMC10198442 (Cureus 2023, bedside flexible-cystoscopy stent) — single time point.
- PMC12744309 (Cureus 2025, immunosuppression masking bilateral obstruction) — lung-transplant recipient; normal inflammatory markers; bilateral stones.
- PMC11796485 (Cureus 2025, calyceal rupture from 3-mm stone) — rupture/extravasation; not infection-driven.
- Title-level exclusions: PMC4222681 (septic DIC with renal thrombotic microangiopathy), PMC13387751 (urinothorax), PMC10308315 / PMC11026726 / PMC12658564 / PMC4106088 (giant pyonephrosis), PMC10418134 (HLH), PMC8893220 (endocarditis), PMC10634491 (*Bifidobacterium*), PMC6363659 (candidemia), PMC9007638 (purpura fulminans), PMC7718516 (ECMO), PMC9891393 (vasopressor limb ischemia), PMC13454360 / PMC13659180 / PMC8068418 / PMC10127100 / PMC8147865 (non-stone obstruction).

### Targets 3 and 4 — acute cholangitis (full texts read)
- PMC5827904 (Gastroenterology Res 2018, case series) — admission labs only; deterioration/death after EST.
- PMC10264089 (Cureus 2023, AKI in ICU) — malignant biliary obstruction; comfort care.
- PMC8921956 (Case Rep Gastroenterol 2022, clogged stent) — concurrent acute cholecystitis; admission labs only.
- PMC5851175 (Case Rep Gastrointest Med 2018, bedside ERCP) — only 2 time points; cardiac arrest.
- PMC6478986 (Intern Med 2019, thrombomodulin ± antithrombin) — cohort study, not a case.
- PMC9096897 (Am J Case Rep 2022, *C. perfringens* + *E. coli* AOSC) — co-infection focus; drained by PTGBD, not ERCP.
- Title-level exclusions: rare organisms — PMC11637790, PMC12398406, PMC8712209 (*Vibrio*); PMC9254564, PMC10823317 (*Edwardsiella*); PMC8710384 (*Campylobacter*); PMC13133955 (*S. cristatus*); PMC12186757 (viridans strep, "rare"); PMC13458174 (*Weissella*); PMC9171735 (*Pandoraea*). Atypical hosts or anatomy — PMC12161621 (HbSC), PMC12643782 (immune hemolysis), PMC12183433 (emphysematous cholangitis), Lemmel / Mirizzi / clip-migration / post-bariatric / Caroli titles, PMC13033484 (sustained abnormal labs after ERCP), PMC12790446 (chest-pain diagnostic pitfalls).

### Target 5 — acute cholecystitis (full texts read)
- PMC12267291 (Front Med 2025, PTGD for severe AC) — 2 time points; PTGD day not stated.
- PMC6691430 (J Family Med Prim Care 2019, home management) — conservative only, no drainage or surgery; sparse labs.
- PMC2827163 (J Med Case Rep 2009, *Enterobacter cloacae*) — pericholecystic abscess; narrative admission labs only.
- PMC10656800 (SAGE Open Med Case Rep 2023, ENBD) — gallbladder perforation with bile peritonitis.
- PMC12017295 (Cureus 2025, Phrygian cap) — afebrile; concurrent choledocholithiasis with ERCP; post-ERCP pancreatitis; no WBC/CRP series.
- PMC8921956 (above) — cholangitis plus cholecystitis.
- Title-level exclusions: PMC9249057, PMC8837830 (Cope sign bradycardia); PMC10348392, PMC10166365, PMC8397884 (synchronous appendicitis); PMC12619526 (with acute MI/heart failure); PMC9871290 (fatal *S. aureus*); PMC11004864 (hypervirulent *Klebsiella*, portal vein); PMC8772462, PMC9114223, PMC2729472 (ceftriaxone-related); PMC13150379 (chest-pain presentation); PMC10598889 (after hip fracture); PMC6023843 (with pancreatitis, conservative); PMC13252931, PMC11559320, PMC13286624 (perforated/gangrenous); PMC12094919, PMC10578025, PMC9610366, PMC10593693 (rare organisms).

---

## Outside-vocabulary findings kept (not scored)

- `murphy_sign` — sonographic Murphy sign (PMC5043169: present, also mapped to `right_upper_quadrant_tenderness`; PMC10956482: absent).
- `gallbladder_distension` — distended gallbladder on ultrasound (PMC5043169).
- `gallbladder_wall_sonolucent_layer` — sonolucent layer in a thickened wall (PMC5043169, day 2).
- `gallbladder_wall_doppler_flow_smi` — pulsatory wall flow on Superb Microvascular Imaging (PMC5043169).
- `pericholecystic_abscess` — absent (PMC5043169).
- `gallstones_on_imaging` — cholelithiasis on ultrasound (PMC10956482).
- `common_bile_duct_stone_on_imaging` — 6 mm CBD filling defect on MRCP (PMC10956482).
- `common_bile_duct_filling_defect_on_imaging` — hyperattenuating sludge-type filling defects on CT (PMC13633413).
- `prior_cholecystectomy` — cholecystectomy 2 years earlier (PMC13633413).
