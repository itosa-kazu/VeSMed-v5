# SOURCES — pneumonia group, round 2 (blind set, 2026-10-19)

Case-collection agent, group `pneumonia`, round 2. Every PMCID listed in `SOURCES_pneumonia.md`, `SOURCES_skin_cns_heart.md` and `SOURCES_biliary_urinary.md`, and every article already in `cases/`, was excluded before searching (241 PMCIDs). No file in `stories/`, `distillations/`, `research/liver_slice/`, `research/blind_vs_llm/`, `docs/` or `research_notes/` was opened. `engine.run_case`, `run_batch` and `eval_family` were not run. Case files were only loaded through `engine.adapter.load_case` for validation.

Search method: Europe PMC REST (`search` + `fullTextXML`), open access only. Queries used titles, abstracts and full text per target. I also used the `TABLE:` field to find tables with day-labelled columns ("day 1/3/5/7", "hospital day", "HD", "admission/discharge") that contain CRP, WBC or procalcitonin rows. About 3,150 full texts were downloaded. A script ranked them by (a) table rows of core items (temperature, WBC, CRP, procalcitonin, lactate, creatinine, SpO2) with three or more numeric cells and (b) the number of sentences that pair a day with a lab value. The top-ranked texts, plus any typical-looking titles, were read by hand. For PMC10265330 the antimicrobial timeline (Figure 2) was read from the PMC image, because the antibiotic start days are printed there and not in the text.

## Summary

| # | Target | Case file | Data bar | Main caveat |
|---|---|---|---|---|
| 1 | 細菌性肺炎（市中肺炎）/ bacterial CAP | `cases_blind2/PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154.json` | yes (CRP 5 points, WBC 4, creatinine 5, SpO2 3) | ICU because of new-onset 心房粗動 / atrial flutter (the paper's focus); no pathogen reported |
| 2 | マイコプラズマ肺炎 / Mycoplasma pneumonia | `cases_blind2/PNEUMONIA_MYCOPLASMA_ADOLESCENT_PMC10570831.json` | yes (WBC, CRP, procalcitonin, creatinine 4 points each) | macrolide-unresponsive course; 16-year-old; only 1 numeric temperature |
| 3 | インフルエンザ肺炎 / RSウイルス肺炎 (influenza or RSV pneumonia) | **not found** | — | every adult case with serial data was a complication, coinfection, special host or fatal ECMO case |
| 4 | ニューモシスチス肺炎 / Pneumocystis pneumonia | `cases_blind2/PNEUMONIA_PNEUMOCYSTIS_NONHIV_LYMPHOMA_PMC10265330.json` | yes (WBC 8, CRP 7, procalcitonin 5, creatinine 6, PaO2/FiO2 5; LDH 5, β-D-glucan 4) | severe: ARDS, NIV then intubation; adjunct caspofungin, clindamycin and steroids |
| 5 | レジオネラ肺炎 / Legionella pneumonia (optional) | `cases_blind2/PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817.json` | yes, barely (WBC 3, CRP 3; creatinine 2; temperature 1 numeric) | antibiotic start day inferred (day 0); few time points |

---

## Accepted cases

### 1. 細菌性肺炎（市中肺炎、右下葉大葉性）/ Bacterial community-acquired pneumonia — `PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154`

- **Title:** New-Onset Atrial Flutter in Pneumonia: A Systemic Inflammatory Response With Cardiac Implications
- **Authors:** Ismail M, Ismail N, Ambalath J
- **Journal / year:** Cureus 2025;17(2):e79609. doi:10.7759/cureus.79609
- **IDs:** PMC11948154 / PMID 40151738 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11948154/
- **License:** "This is an open access article distributed under the terms of the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use, distribution, and reproduction in any medium, provided the original author and source are credited."
- **Why typical:** The patient was a 60-year-old smoker with type 2 diabetes. He had five days of high fever, chills, dry cough, dyspnea and fatigue, and at presentation RR 30, SpO2 94 % on room air and bibasal crackles. CT showed a large right lower lobe consolidation with air bronchograms. CRP was 375 mg/L, WBC 12 × 10³/µL and sodium 123.6 mmol/L. On meropenem plus azithromycin, CRP fell 375 → 275 → 156 → 93.5 → 54.2 mg/L over four days and WBC normalized. He needed only 1–2 L/min of oxygen and was on room air by hospital day 4. New-onset atrial arrhythmia is a recognized common complication of hospitalized CAP (the authors cite 4–10 %).
- **Data quality:** Table 1 gives CRP, WBC (from hospital day 2), sodium, potassium, urea, creatinine and glucose for hospital days 1–5. The text adds day-0 ABG, albumin, D-dimer, coagulation and urine results, SpO2 on days 0/2/3 and a day-0 temperature. Antibiotics are given on admission (day 0, from the management section). Outpatient azithromycin and oseltamivir were prescribed on day −4.
- **Caveats:** ICU admission was for the arrhythmia, not for respiratory failure. No microbiology is reported. The day-0 temperature (36.6 °C) was measured after antipyretics. Potassium on day 0 is 3.5 in the text but 2.7 in the table. Urea (not BUN) is kept outside the vocabulary. The patient also had uncontrolled diabetes (glucose 515 mg/dL with ketonuria; DKA excluded by the authors). Discharge day is not given (follow-up to hospital day 5).

### 2. マイコプラズマ肺炎 / Mycoplasma pneumoniae pneumonia — `PNEUMONIA_MYCOPLASMA_ADOLESCENT_PMC10570831`

- **Title:** Case Report: Omadacycline in the treatment of macrolide-unresponsive Mycoplasma pneumoniae pneumonia in an adolescent patient
- **Authors:** Xu L, Fang C
- **Journal / year:** Frontiers in Cellular and Infection Microbiology 2023;13:1244398. doi:10.3389/fcimb.2023.1244398
- **IDs:** PMC10570831 / PMID 37842004 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10570831/
- **License:** "This is an open-access article distributed under the terms of the Creative Commons Attribution License (CC BY). The use, distribution or reproduction in other forums is permitted, provided the original author(s) and the copyright owner(s) are credited and that the original publication in this journal is cited, in accordance with accepted academic practice. No use, distribution or reproduction is permitted which does not comply with these terms."
- **Why typical:** A previously healthy 16-year-old boy had one week of high fever (max 40 °C) with chills, headache and a severe paroxysmal cough with scant sputum. He did not respond to cefaclor or ceftriaxone. WBC was normal (5.7) with CRP 48 mg/L and procalcitonin 0.09. There were no rales despite a right lower lobe consolidation, there was relative bradycardia (pulse 72 at 38.2 °C), and CK/LDH were mildly raised. The authors note that 5 of the 6 Japanese Respiratory Society criteria were met. BALF mNGS found M. pneumoniae. He became afebrile 3 days after the switch to a tetracycline (omadacycline) and was discharged on day 15.
- **Data quality:** Table 1 gives 4 time points (day 0, 3, ~7, 14) for WBC, neutrophil %, CRP, procalcitonin, ALT, AST, CK, LDH, D-dimer, BUN, creatinine, BNP and hs-troponin T. Antibiotic days are explicit: azithromycin day 0, piperacillin-sulbactam day 3, omadacycline day 4 (after the hospital day 5 mNGS result). There are CT scans on days −3, 3 and 14.
- **Caveats:** The course was macrolide-unresponsive (fever persisted 72 h on azithromycin) although the 23S rRNA sequence was wild-type. Serum M. pneumoniae IgM was negative on admission. Azithromycin was stopped on day 3 for suspected ototoxicity (tinnitus, hearing loss), so it is recorded in `exposures` with `stop_suspected_drug`; the transaminase rise on day 3 was not attributed. There is only one numeric temperature. The day-0 WBC is identical to the fever-clinic value from day −3. The D-dimer and troponin unit labels are wrong (see JSON). Murmur, meningeal, RUQ and CVA negatives come only from a global "No other significant abnormalities were observed". Oseltamivir was given empirically. The patient is an adolescent.

### 4. ニューモシスチス肺炎（非HIV）/ Pneumocystis pneumonia, non-HIV — `PNEUMONIA_PNEUMOCYSTIS_NONHIV_LYMPHOMA_PMC10265330`

- **Title:** Successful treatment of severe Pneumocystis jirovecii pneumonia in a diffuse large B-cell lymphoma patient after R-CHOP chemotherapy: A case report
- **Authors:** Xu Y, Li Z, Ouyang L, Su Y, Wang C
- **Journal / year:** SAGE Open Medical Case Reports 2023;11:2050313X231178050. doi:10.1177/2050313X231178050
- **IDs:** PMC10265330 / PMID 37325165 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10265330/
- **License:** "This article is distributed under the terms of the Creative Commons Attribution-NonCommercial 4.0 License (https://creativecommons.org/licenses/by-nc/4.0/) which permits non-commercial use, reproduction and distribution of the work without further permission provided the original work is attributed as specified on the SAGE and Open Access pages (https://us.sagepub.com/en-us/nam/open-access-at-sage)."
- **Why typical:** The patient was a 59-year-old man with びまん性大細胞型B細胞リンパ腫 / diffuse large B-cell lymphoma after five cycles of R-CHOP (rituximab plus prednisone), without prophylaxis, which is a textbook non-HIV risk setting. The course was subacute: mild cough with bilateral patchy shadows on admission, then daily fever up to 38.9 °C, then hypoxemia on day 7 (SpO2 90 % on room air) with diffuse bilateral ground-glass opacities. LDH was 536 U/L, serum β-D-glucan rose from 84.9 to 564.6 pg/mL, lymphocytes were 0.3 × 10⁹/L and CD4 was 189/µL. BALF mNGS found abundant P. jirovecii. LDH, β-D-glucan and oxygenation recovered on trimethoprim-sulfamethoxazole, and he had fully recovered at 2 months.
- **Data quality:** Table 1 has 8 time points (day 1 to day 26) for WBC, lymphocytes, CRP, procalcitonin, ALT, AST and creatinine, plus PaO2 and PaO2/FiO2 (5), LDH (5), β-D-glucan (4) and CD4 (2). TMP-SMX started on day 7 (explicit in the text). The other antimicrobial days come from Figure 2.
- **Caveats:** This is the severe end of the spectrum: ARDS, NIV then intubation (article days 11–16) and an ICU stay. The paper's point is triple therapy (TMP-SMX + caspofungin + clindamycin) with methylprednisolone. The illness began during an elective readmission for PET-CT. The CRP unit is printed as mg/dL (the values are mg/L). The β-D-glucan reference range is printed as "60–100". The 38.9 °C fever is placed at day 4 (approximate). The methylprednisolone start day is not given.
- **Alternates (usable but weaker):** PMC11742741 case 1 (36-year-old woman, breast cancer chemotherapy, HFNC on the ward, WBC/creatinine at 4 points, temperature/SpO2 narrative). It was not chosen because LDH and serum β-D-glucan are not reported (only a BALF G test), TMP-SMX was given at 0.48 g tid, S. aureus was co-detected and methylprednisolone and IVIG were given from day 1. PMC8311846 (17-year-old kidney transplant recipient, WBC/CRP at 4 points, TMP-SMX on day 2) was not chosen because the authors call it unusual (onset more than 1 year after transplant), it gives no LDH or β-D-glucan, and renal function is given as eGFR only.

### 5. レジオネラ肺炎 / Legionella pneumonia (second case) — `PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817`

- **Title:** Characteristics of Legionnaires' Disease Cases Hospitalized at a Specialized Infectious Disease Hospital, 2023–2024, with a Focus on Clusters Associated with Travel to a Spa Resort
- **Authors:** Vișan C, Filip G, Vasile C, et al.
- **Journal / year:** Microorganisms 2026;14(4):935. doi:10.3390/microorganisms14040935
- **IDs:** PMC13118817 / PMID 42075329 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC13118817/
- **License:** "Licensee MDPI, Basel, Switzerland. This article is an open access article distributed under the terms and conditions of the Creative Commons Attribution (CC BY) license."
- **Why typical:** This is the adult index patient (Case 1) of a father–son spa cluster. A 51-year-old man was exposed to thermal-bath and sauna aerosols. Fever and GI symptoms began 3 days after he returned, followed by headache, chills, myalgia, vomiting, loose stools and dry cough. His chest X-ray was normal on illness day 4. On admission (illness day 6) he had right-predominant reticulonodular and alveolar opacities with basal rales, WBC 14.2 with neutrophilia, CRP 178 → 204 mg/L, hepatic cytolysis, microscopic hematuria and fibrinogen 963 mg/dL. The L. pneumophila serogroup 1 urinary antigen was positive and the A-DROP score moderate. He was managed on the ward, was afebrile within 24 h on ampicillin-sulbactam + doxycycline, and was discharged on day 8. This is the textbook Legionnaires' picture with common extrapulmonary involvement.
- **Data quality:** Appendix Table A1 gives 3 time points (hospital days 1/4/8 = day 0/3/7) for CRP, WBC, differential, platelets, fibrinogen and INR, and 2 points for creatinine, AST, ALT, GGT and "BUN" (urea). There is one numeric temperature, plus "afebrile after 24 h". The antibiotic day is not explicitly dated (recorded as day 0, approximate).
- **Caveats:** It only just meets the data bar (two items with 3 points). The "BUN" row has a urea reference range and is kept outside the vocabulary. A "PCT %" row is plateletcrit, not procalcitonin, and was not recorded. "Nephritis" is a clinical label based on hematuria. Heart rate is printed as a range (midpoint recorded). The article is a case series; only the adult index patient was structured.
- **Alternate:** PMC11148271 (Front Cell Infect Microbiol 2024, omadacycline for レジオネラ肺炎 / Legionella pneumonia; CC BY) has a daily table (Tmax, WBC, CRP, procalcitonin, IL-6, ALT/AST and creatinine at 9 time points). It was not chosen because the case is severe: shock, 急性腎障害 / acute kidney injury needing CRRT, delirium and ICU care, and the diagnosis rested on blood mNGS with 4 reads.

---

## 3. インフルエンザ肺炎 / RSウイルス肺炎 (influenza or RSV pneumonia, adult) — NOT FOUND

About 1,650 influenza/RSV records (counted with overlap between six queries) were searched (title, abstract and full-text queries, `TABLE:` day-column queries, and Japanese-journal and case-series wording) and about 20 full texts were read or triaged by hand. Adult influenza or RSV pneumonia reports with serial labs fall into three groups. The first is bacterial coinfection or superinfection (MRSA, MSSA, GAS, Mycoplasma, Chlamydia psittaci, Legionella), which is the paper's point. The second is special hosts (renal transplant, hemodialysis, pregnancy, hematologic malignancy). The third is extreme severity (ECMO, PMX hemoperfusion, fatal cases) or another complication (myocarditis, encephalopathy, organizing pneumonia, DAH, thrombosis). The few uncomplicated adult cases report labs at one or two time points. No atypical case was substituted. Possible next steps for the coordinator: accept a severe primary influenza pneumonia with ARDS (e.g. PMC4469141 case 1, PMX-treated; or PMC12256080, which has 2 lab points and MRSA); accept an immunosuppressed host (PMC4421526, H1N1 in renal transplant recipients, narrative day-level CRP/temperature/creatinine); or look for individual-patient data in non-case-report sources.

---

## Rejected candidates (one line each)

### Bacterial CAP / aspiration (細菌性肺炎・誤嚥性肺炎)
- PMC13627917 — bilateral bronchopneumonia with "paradoxical" hypoxemic deterioration after meropenem; diagnostic-trap framing, CRP 2 values, nodular/GGO bronchopneumonia.
- PMC9356543 — vancomycin-induced fever and neutropenia in complicated CAP; drug-reaction focus (title/triage).
- PMC11537182 — CAP with AKI complicated by rhabdomyolysis; complication focus (title/triage).
- PMC10163968 — pneumococcal bacteremia with AKI and transient ADAMTS13 deficiency; complication focus (title).
- PMC9871572 — pneumococcal pneumonia with diffuse centrilobular nodules; atypical imaging (title).
- PMC10224678 — severe MSSA CAP treated in ICU; severe, non-typical pathogen (title).
- PMC12800898 — necrotizing CAP with bilateral empyema (Fusobacterium); complicated (title).
- PMC12254898 — aspiration pneumonia with repeated Rothia aeria isolation; rare pathogen, diagnostic challenge (title).
- PMC13561555 — aspiration pneumonia with herpes simplex encephalitis; concurrent rare condition (title).
- PMC12415102 — six pathogens by mNGS in an immunocompromised ICU patient; atypical host (title).
- PMC11298455, PMC13289662, PMC10598660, PMC9304875 — Chlamydia abortus / C. psittaci severe CAP; zebra pathogens (title).
- PMC9018926 — Aeromonas CAP with septic shock in CLL; zebra pathogen, atypical host (title).

### Mycoplasma / Chlamydophila (マイコプラズマ肺炎・クラミドフィラ肺炎)
- PMC13111761 — 5-year-old with M. pneumoniae hepatic dysfunction; child, extrapulmonary focus.
- PMC12414137 — fulminant macrolide-resistant M. pneumoniae pneumonia in a young adult; severe (title/triage).
- PMC12638272 — refractory M. pneumoniae pneumonia with extrapulmonary manifestations (title/triage).
- PMC11566845 — tigecycline plus bronchoscopic interventions for macrolide-unresponsive MP; refractory, pediatric (title).
- PMC6286767 — influenza B and M. pneumoniae coinfection in an adult; coinfection.
- PMC12594244 — jaundice in a returning traveler as a rare MP manifestation (title).
- PMC11058217, PMC11077204 — MP myocarditis (title).
- PMC12925641, PMC13009773, PMC12576347 — MP cold agglutinin / autoimmune hemolysis (title).
- PMC12708170, PMC11182671, PMC11184871, PMC12847317 — MP with stroke, thrombosis, embolism (title).
- PMC8189807 — MP ARDS misinterpreted as SARS-CoV-2 (title).
- PMC3718233, PMC9526174 — Chlamydia pneumoniae with erythema multiforme / IgA vasculitis (title).
- PMC7752583 — MERS encephalopathy with MP (title).

### Influenza / RSV (インフルエンザ肺炎・RSウイルス肺炎)
- PMC12124409 — three ventilated influenza A cases (Japan 2024–25); admission labs only.
- PMC12256080 — influenza A ARDS in a healthy adult with MRSA superinfection; 2 lab time points, still ventilated at 1 month.
- PMC12402706 — palivizumab for severe RSV in 2 immunocompetent adults; narrative only, off-label therapy, Mycoplasma co-detected in case 2.
- PMC4421526 — 2009 H1N1 in 3 renal transplant recipients; immunosuppressed host, CRP partly figure-only.
- PMC4469141 — PMX hemoperfusion for H1N1 ARDS (2 cases, one fatal); extreme severity, nonstandard therapy.
- PMC5474644 — influenza B with S. aureus toxic shock, fatal on ECMO (teaching case).
- PMC8488548 — viral-pneumonia lung-ultrasound cases; not CC (WHO COVID-19 PMC OA subset), not influenza.
- PMC12307254 — severe influenza A pneumonia in a hemodialysis patient, steroid pulse; special host (triage).
- PMC10098425 — influenza misdiagnosis with a "confusing clinical course"; diagnostic trap (title).
- PMC11476596, PMC12103259, PMC12241819, PMC12141967 — bacterial superinfection after influenza (title).
- PMC5558726, PMC8006149, PMC11799698, PMC11260806 — secondary organizing pneumonia after influenza/RSV (title).
- PMC6501731, PMC8357518, PMC6582236 — influenza pneumonia with DAH, splenic rupture, thrombosis (title).
- PMC12191276, PMC13533659, PMC11388272, PMC7688446 — influenza with MRSA/MSSA/GAS necrotizing pneumonia (title).

### Pneumocystis (ニューモシスチス肺炎)
- PMC12583889 — PCP on long-term low-dose prednisolone; one lab set (LDH normal), course figure-only.
- PMC12046659 — PCP after febrile neutropenia in colorectal cancer chemotherapy; no microbiological confirmation, values figure-only, death.
- PMC8971075 — PCP on MTX/prednisone; stress cardiomyopathy, intubation, PCR negative, sparse labs.
- PMC11742741 — two non-HIV PCP cases; alternate (see above).
- PMC8311846 — PCP in a 17-year-old kidney transplant recipient; alternate (see above).
- PMC10946418 — TMP-SMX myelotoxicity in presumed PCP; unconfirmed PCP, pulmonary embolism, death.
- PMC12085976 — PCP in MTX pancytopenia; fatal, diagnostic-challenge framing.
- PMC12310852 — PCP with cirrhosis-associated immune dysfunction; atypical host, fatal.
- PMC10035997 — hemodialysis pANCA-positive patient with severe PCP; fatal, figure-only course.
- PMC5415924 — idiopathic CD4 lymphocytopenia with PCP and coinfections; rare host.
- PMC12571116 — HIV/TB critically ill patient; prophylaxis pharmacokinetics paper.
- PMC10545318 — PCP after anti-GBM disease immunosuppression; complex renal course.
- PMC8893678, PMC11040520, PMC10894044, PMC12145197, PMC10860319, PMC12854943, PMC8851181, PMC10713372, PMC4222099, PMC9508861 — admission labs only or no serial data.
- PMC13505318, PMC9372200, PMC10683233, PMC10829312, PMC9968954 — case series or cohorts with aggregated data only.
- PMC13430793, PMC8545637 — PCP-associated IRIS; complication focus (title/triage).
- PMC8672649, PMC7565862, PMC8486466, PMC8904891 — PCP with COVID-19 or CVID; coinfection or atypical host (title/triage).

### Legionella (レジオネラ肺炎)
- PMC11148271 — omadacycline for severe Legionella pneumonia with shock, CRRT and delirium; alternate (see above).
- PMC13227250, PMC11799771, PMC13448188, PMC11749207 — severe/MOF or co-infected Legionella pneumonia (title/triage).
- PMC12257651, PMC13196905, PMC10405870, PMC6825490 — Legionella with severe AKI or rhabdomyolysis (title).
- PMC11192066 — "An Atypical Presentation of Legionnaires' Disease" (title).
- PMC12669938 — Legionella after lung-cancer surgery, diagnosed on repeat testing (title).
- PMC10641205, PMC11661902 — diagnostic-test (Ribotest) focus (title).
- PMC12621486 — L. pneumophila serogroup 6 after bathtub drowning (title).
- PMC10181810, PMC5141308, PMC10440192, PMC8388320 — Legionella hepatitis, pulmonary-renal syndrome, TTP, myocarditis (title).
- PMC11272502, PMC12874445, PMC12225650, PMC11882538 — L. longbeachae / L. maceachernii / L. micdadei; non-pneumophila species (title).
