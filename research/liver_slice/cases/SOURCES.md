# Sources — liver slice real-case set

Three real, open-access published case reports transcribed into the repo's v5-subset case
format. All values are taken verbatim from the articles' tables or explicit text. Nothing was
interpolated, converted, or estimated; bilirubin is kept in whatever unit the paper used.

Retrieved from Europe PMC (`https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`)
on 2026-08-21.

---

## 1. `DILI_NITROFURANTOIN_PMC13290635.json` — DILI (mixed pattern), nitrofurantoin

- **Title:** Acute Drug-Induced Liver Injury After Four Doses of Nitrofurantoin, as Evaluated for
  Causality Using the Updated RUCAM, With a Disproportionate Rise in AST — A Novel Case Report
- **Authors:** Sampat MH (Mahir H. Sampat), Department of Medicine / Renal Medicine, The Royal
  Wolverhampton NHS Trust, Wolverhampton, UK
- **Journal / year:** *Clinical Case Reports* 2026; 14(7): e73021. DOI 10.1002/ccr3.73021
- **PMCID:** PMC13290635 · **PMID:** 42359112
- **URL:** https://europepmc.org/article/PMC/PMC13290635
- **License (quoted from article):** "This is an open access article under the terms of the
  http://creativecommons.org/licenses/by/4.0/ License, which permits use, distribution and
  reproduction in any medium, provided the original work is properly cited." (CC BY 4.0)
- **Data quality:** Meets the bar. Table 1 ("A trend of liver function tests throughout the
  admission") gives ALT, ALP and bilirubin on **4 distinct days** (article Day 1/2/3/5 = day
  0/1/2/4), plus AST, GGT and INR on a subset. Two extra narrative-only values (ALT 200, AST 458)
  are recorded at day 3 with `day_approximate: true`. **Drug start and stop are both explicit:**
  nitrofurantoin started on admission (day 0, 4 x 50 mg doses total) and "was stopped" on the day
  following admission (day 1), so the series spans withdrawal (1 day before, 3 days after).
  Caveats: short pre-withdrawal window (single day-0 point); the narrative quotes "ALP 136 from
  170" which contradicts Table 1's Day 2 value of 187 (table used as primary); ultrasound day not
  explicitly stated. 52 y/o female, no chronic liver disease, extended liver screen negative.

## 2. `DILI_CAPMATINIB_PMC11834120.json` — DILI (hepatocellular-predominant), capmatinib

- **Title:** Severe Hepatotoxicity From Capmatinib: A Case Report and Therapeutic Approach
- **Authors:** Aiad M, Bhalala HJ, Bagshaw H, Starner S, Saha D
- **Journal / year:** *Cureus* 2025; 17(1): e77652. DOI 10.7759/cureus.77652
- **PMCID:** PMC11834120 · **PMID:** 39968425
- **URL:** https://europepmc.org/article/PMC/PMC11834120
- **License (quoted from article):** "This is an open access article distributed under the terms of
  the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use,
  distribution, and reproduction in any medium, provided the original author and source are
  credited." (CC BY 4.0)
- **Data quality:** Exceeds the bar. Two trend tables give ALT, AST, ALP and total bilirubin on
  **13 distinct timepoints** — Table 1 at capmatinib weeks 0/1/4/6/8/10 and Table 2 at NAC-start
  day 0/1/2/3 and weeks 2/4/6/8 (the Week 10 and Day 0 columns are the same timepoint with
  identical values, deduplicated to day 70). **Drug start and stop are both explicit:** capmatinib
  400 mg BID began at week 0 (day 0) and was "held" at week 8 (day 56); the series therefore has
  five pre-withdrawal and seven post-withdrawal timepoints. Caveat: all timepoints are week labels
  converted as day = 7 x week, so every observation is flagged `day_approximate: true`, and the
  stop day is week-granular. Confounders: metastatic NSCLC, prior carboplatin/paclitaxel/
  atezolizumab plus maintenance atezolizumab, and concurrent metformin — but no chronic liver
  disease. 60 y/o male.

## 3. `BILIARY_OBSTRUCTION_IGG4SC_PMC13149432.json` — extrahepatic biliary obstruction (benign distal CBD stricture)

- **Title:** Case Report: A steroid-sparing mechanical management of IgG4-related sclerosing
  cholangitis mimicking cholangiocarcinoma
- **Authors:** Liu Z, Wang A, Cao Y, Zhao X (Linyi People's Hospital)
- **Journal / year:** *Frontiers in Immunology* 2026; 17. DOI 10.3389/fimmu.2026.1803019
- **PMCID:** PMC13149432 · **PMID:** 42112333
- **URL:** https://europepmc.org/article/PMC/PMC13149432
- **License (quoted from article):** "This is an open-access article distributed under the terms of
  the Creative Commons Attribution License (CC BY). The use, distribution or reproduction in other
  forums is permitted, provided the original author(s) and the copyright owner(s) are credited and
  that the original publication in this journal is cited, in accordance with accepted academic
  practice." (CC BY 4.0)
- **Data quality:** Meets the bar, with one soft spot. The Table 1 timeline carries **calendar
  dates** for every event, so all days are exact. ALT, AST and ALP each appear on **3 distinct
  days** (day 0, 13, 2107); total bilirubin on **5 days** (0, 13, 19, 272, 2107), direct bilirubin
  on 4 and GGT on 4. **The drainage days are explicit:** seven ERCPs at days 9, 13, 65, ~95, 116
  and 272, with the first (15-Jun-2020, day 9) being the primary decompression — day 0 is
  pre-drainage and days 13/19 are post-drainage. Soft spot: a large gap in the ALT/ALP series
  between day 13 and the day-2107 follow-up — the article says liver enzymes had normalized by
  day 272 but publishes no numeric ALT/ALP for that visit, and no value was invented. The 4th–5th
  ERCPs are given only as a range (9–13 Sep 2020, recorded at day 95). Confounders flagged by the
  authors: coexisting gallbladder calculi, insulin-dependent T2DM; occult cholangiocarcinoma not
  excludable with absolute certainty. 65 y/o female, no chronic liver disease.

---

## Search notes

Roughly 45 open-access candidate articles were screened via the Europe PMC REST search and
full-text APIs (automated triage on table count, ALT/ALP/bilirubin mention density, day-token
count, and CC-license detection, followed by table extraction on the shortlist). Drug classes
searched for the DILI slice included isoniazid/anti-TB, nitrofurantoin, terbinafine, green-tea
and herbal extracts, statins, methotrexate, amiodarone and kinase inhibitors. Purely cholestatic
amoxicillin-clavulanate cases were avoided as instructed.

The binding constraint throughout was **serial ALP**: most case reports tabulate a single
admission panel, and among those with a trend table, ALP is the axis most often dropped. Cases
rejected for that reason (recorded here so the search is not repeated) include:

- PMC13065252 (TB peripancreatic lymphadenitis, extrinsic CBD compression, CC BY 4.0) — 4 dated
  timepoints for ALT and bilirubin but ALP on only 2; also no ERCP/drainage was performed at all.
- PMC13133071 (IgG4-SC, CC BY 4.0) — an excellent table with explicit "Days from admission" and
  "Days from surgery" across 6 days, but **no ALP column**.
- PMC12990441 (hemobilia from arterio-biliary fistula) — ALT/ALP on 4 days, bilirubin on only 2.
- PMC12161621 (HbSC disease with choledocholithiasis and cholangitis) — all three axes on 3
  timepoints, but labelled only "On Admission / During Admission / At Discharge" with **no days
  and no ERCP day**, plus hemolysis confounding bilirubin.
- PMC13016414 (radiation-induced biliary stenosis) — all three axes on 5 timepoints with the ERCP
  labelled, but month-granularity spacing and an HCC/underlying-liver-disease confounder.
- PMC13221175 (vanishing bile duct syndrome after choledocholithiasis removal) — 9 timepoints on
  all three axes, but the cholestasis is drug-induced (amoxicillin) rather than obstructive, so it
  does not represent extrahepatic obstruction.
- PMC13036348, PMC12006735, PMC12854539, PMC12579902, PMC12705858, PMC13282457, PMC12643652 —
  single admission panel or 2 timepoints only.

---

# Batch 2 (retrieved 2026-10-18) — DILI blind-test additions

Same transcription rules as above: values copied verbatim from tables or explicit text, nothing
interpolated, original units kept. Candidate pool: Europe PMC REST search
`("drug-induced liver injury" OR DILI OR hepatotoxicity) AND "case report" AND OPEN_ACCESS:y AND
FIRST_PDATE:[2024-01-01 TO 2026-12-31] AND ALT AND RUCAM` (196 hits; PMCIDs in
`research/blind_vs_llm/frozen/known_pmcids.txt` and the batch-1 PMCIDs excluded). 51 full texts
were downloaded and triaged; the priority criterion was that the patient was **still taking the
suspected drug at presentation, with at least one later draw also on the drug**.

## 4. `DILI_MEROPENEM_PMC12682336.json` — cholestatic DILI, meropenem (on drug after presentation)

- **Title:** Drug-Induced Liver Injury Secondary to Meropenem: Diagnostic Challenge and Therapeutic
  Role of Hemoadsorption
- **Authors:** Simões L, Sequeira M, Silva C, Monteiro C
- **Journal / year:** *Cureus* 2025; 17: e96206. DOI 10.7759/cureus.96206
- **PMCID:** PMC12682336 · **PMID:** 41362520
- **URL:** https://europepmc.org/article/PMC/PMC12682336
- **License (quoted from article):** "This is an open access article distributed under the terms of
  the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use,
  distribution, and reproduction in any medium, provided the original author and source are
  credited." (CC BY 4.0)
- **Why accepted:** Table 1 gives ALT/AST/ALP/GGT/total bilirubin/INR on **12 explicit admission
  days** (D0–D48). That is 10 timepoints from onset, plus 2 baseline panels before onset. **Meets
  the priority criterion:** meropenem ran from admission day 7 to day 20, the first abnormal panel
  is D12 (= day 0), and the D16 and D19 draws were taken while still on meropenem
  (start −5, stop +8). Imaging is explicit: US day 0, CT day 6, US day 14, none with biliary
  dilation. Biopsy showed intrahepatic cholestatic hepatitis. Caveats: an ICU polytrauma patient
  with sepsis, CVVHDF, two hemoadsorption courses and later ciprofloxacin. Prior empirical
  amoxicillin-clavulanate (dates not given) is a strong competing cholestatic culprit, and RUCAM
  was only "possible" (5). The narrative dates onset to admission day 11, but the first numeric
  abnormal values are from D12. Cholestasis kept getting worse after withdrawal.

## 5. `DILI_LIRAGLUTIDE_PMC12503594.json` — hepatocellular DILI, liraglutide (slow onset; on drug ~9 weeks after first abnormal LFT)

- **Title:** Liraglutide-Induced Liver Injury: A Case Report and Review
- **Authors:** Lai M, Hosking P, Sawhney R, Nicoll A
- **Journal / year:** *Case Reports in Gastroenterology* 2025; 19: 653. DOI 10.1159/000547634
- **PMCID:** PMC12503594 · **PMID:** 41064547
- **URL:** https://europepmc.org/article/PMC/PMC12503594
- **License (quoted from article):** "This article is licensed under the Creative Commons
  Attribution-NonCommercial 4.0 International License (CC BY-NC)
  (https://karger.com/Services/OpenAccessLicense). Usage and distribution for commercial purposes
  requires written permission." (CC BY-NC 4.0)
- **Why accepted:** Slow phenotype: first abnormal LFT after 8 weeks on the drug. **Meets the
  priority criterion:** exact start date 7 Feb 2024 and exact stop date 6 Jun 2024. The GP found
  ALT 606 in April 2024 (day 0), the drug was continued, and ALT peaked at 1,098 in May while
  still on liraglutide (start −56, stop +64). Table 1 gives ALT/AST/ALP/GGT/bilirubin in 8 month
  columns, including a Dec 2022 pre-exposure baseline. There are 7 post-presentation table points
  plus 1 text-only point, followed to normalization. RUCAM 8, expert panel, and a biopsy
  consistent with DILI. Caveats: lab days are **month-granular**. Non-April columns are placed on
  the 15th by convention and all flagged approximate. Whether the June draw was before or after
  the 6 June stop is not stated. The text's ALT 762 at "4 weeks after cessation" disagrees with
  the table's July 715; both are recorded. The ultrasound does not describe the bile ducts.

## 6. `DILI_AZITHROMYCIN_PMC13578465.json` — hepatocellular DILI, azithromycin (acute onset)

- **Title:** Azithromycin-induced hepatocellular liver injury in a healthy young male: A case report
- **Authors:** Alharbi G, AL-Rasheedi M, Goresh HK, et al.; Haider KH
- **Journal / year:** *IDCases* 2026; 46: e02747. DOI 10.1016/j.idcr.2026.e02747
- **PMCID:** PMC13578465 · **PMID:** 42750881
- **URL:** https://europepmc.org/article/PMC/PMC13578465
- **License (quoted from article):** "This is an open access article under the CC BY-NC-ND license
  (http://creativecommons.org/licenses/by-nc-nd/4.0/)." (CC BY-NC-ND 4.0)
- **Why accepted:** Acute phenotype: onset on day 3 of a 3-day course. Table 1 gives **8
  consecutive daily panels** (ALT/AST/ALP/total bilirubin daily, GGT and INR partial). RUCAM 6,
  probable. The drug was stopped at presentation (course already complete), so this case does
  **not** meet the priority criterion; it gives the acute/withdrawal contrast instead. Caveats:
  the start day is ambiguous (−3 vs −2; −2 recorded as approximate). There is no baseline, no
  post-discharge numbers, and no HEV/EBV/CMV/ceruloplasmin testing. Hematemesis, fever and CT
  lymphadenopathy are atypical features.

## Batch-2 rejected candidates (one line each)

- PMC13269733 (liraglutide, positive rechallenge, CC BY-NC) — on the drug at presentation, but
  rechallenge timing is only "after 8 weeks of LFT normalization", with no normalization date, so
  rechallenge days cannot be placed. It was held as a backup and replaced by PMC12503594, which has
  exact dates.
- PMC13543505 (anti-TB therapy, de-challenge/rechallenge, CC BY-NC) — ALT never above the lab ULN
  (40–68 U/L, ULN 56). The injury is mainly hyperbilirubinemia with a concurrent E. coli UTI, and
  the stop day is only implied.
- PMC13559025 (dimethyl fumarate, CC BY 4.0) — the serial ALT series is in a figure only; just 2–3
  numbers appear in the text.
- PMC13660653 (voriconazole, CC BY-NC-ND) — ALT was already 87 (≈2×ULN) before voriconazole, on
  prior itraconazole, and the drug was stopped the day the abnormality was found.
- PMC13085463 (selpercatinib, CC BY 4.0) — 8 daily panels, but the paper never says on which day
  selpercatinib was stopped.
- PMC12969496 (meropenem cholestasis, CC BY 4.0) — the first abnormal panel is on the same day
  the drug was stopped (day 6), so there are no on-drug draws after presentation.
- PMC13239250 (meropenem, CC BY-NC-ND) — only 4 undated columns ("started/stopped/discharged/
  outpatient").
- PMC12366199 (ceftriaxone, CC BY 4.0) — ALT was already 180 before ceftriaxone, with
  concurrent amiodarone as a confounder (not screened further).
- PMC11631161 (cefepime, CC BY 4.0) — two admissions; the first-admission injury was attributed
  to dehydration/urosepsis with simvastatin held. The index-admission table has only 3 days
  (not screened further).
- PMC13319400 (TMP-SMX, CC BY 4.0) — good daily table, but the drug was stopped before
  presentation, and an acute case (azithromycin) was already chosen.
- PMC13541743 (voriconazole, CC BY 4.0) — only 4 columns (before/initiation/peak/discharge), and
  the drug was switched for neutropenia.
- PMC11999898 (allopurinol, CC BY-NC) — only 3 timepoints (Day 1/7/50).
- PMC12932349 (statin myopathy + liver injury) — rhabdomyolysis confounds AST/ALT.
- PMC13395957 (disulfiram) — the drug was stopped at presentation (day 0), and slow-phenotype
  slot was already filled.
- PMC11693611 (minocycline in hepatitis B) — undated draw numbers and chronic HBV.
- PMC12764206 (abemaciclib) — a 5-patient series, not a single case.
- PMC11385431 (certolizumab), PMC12199078 (methyldopa), PMC12006492 (aromatase inhibitor),
  PMC12180419 (tamoxifen), PMC12285522 (ticagrelor), PMC12321452 (semaglutide), PMC12688582
  (empagliflozin), PMC12699284 (warfarin), PMC13441082 (losartan), PMC13517992 (duloxetine),
  PMC13621296 (amiodarone), PMC11316428 (savolitinib), PMC12732801 (ibrutinib), PMC13429225
  (atezolizumab + isoniazid), PMC13449720 (adebrelimab), PMC10995933 (anastrozole), PMC11403680
  (pirfenidone), PMC12479074 (ribociclib), PMC12651580 (trastuzumab deruxtecan), PMC12747812
  (vortioxetine), PMC12811976 (efavirenz, yearly granularity), PMC13043485 / PMC13465100
  (tirzepatide), PMC13493095 (albendazole), PMC12133138 (propafenone), PMC12568140
  (piperacillin-tazobactam, peak-only table), PMC11150051 (doxycycline), PMC13056232
  (ciprofloxacin, 2 post-exposure columns), PMC12569548 (fexuprazan, no LFT table) — fewer than 4
  dated ALT values, no lab table, or only admission/peak/discharge columns.
