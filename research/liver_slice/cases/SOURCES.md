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
