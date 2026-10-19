# SOURCES — group `skin_cns_heart`, round 2 (blind set, 2026-10-19)

Targets:
1. 蜂窩織炎・丹毒 / cellulitis or erysipelas of a limb, 2 cases (priority)
2. 壊死性軟部組織感染症 / necrotizing soft-tissue infection, 1 new case
3. 急性細菌性髄膜炎 / acute bacterial meningitis in an adult, 1 new case
4. 感染性心内膜炎 / infective endocarditis: 1 acute 黄色ブドウ球菌 / Staphylococcus aureus case and 1 subacute 口腔内レンサ球菌 / viridans-group streptococcal case

Isolation: only `CASE_SPEC.md`, the three round-1 `SOURCES_*.md` files, the file names in `cases/`, `vocab/core_vocab.json` and `engine/schema.py` were read. No file under `stories/`, `distillations/`, `research/liver_slice/`, `research/blind_vs_llm/`, `docs/` or `research_notes/` was opened, and `engine.run_case`, `engine.run_batch` and `engine.eval_family` were not run. Every PMCID listed in the round-1 SOURCES files, and every article already in `cases/`, was excluded automatically from all searches.

Search method: Europe PMC REST search with section-level fields (`CASE:`, `TABLE:`, `TITLE:`, `ABSTRACT:`), open access only. Example queries: case section mentions cellulitis plus a table containing CRP; title endocarditis plus a viridans species in the case section plus a table with "day" columns; meningitis plus CSF plus day-labelled lab tables. About 2,300 full texts were downloaded and ranked automatically by lab-table rows and day-labelled columns, and the top-ranked and typical-looking texts were read by hand. For cellulitis the net was widened beyond case reports, as instructed: drug-reaction, pharmacokinetic/TDM and OPAT papers; hospital-at-home and home-care reports; POCUS and ultrasound papers; teaching cases; Japanese-indexed journals (Intern Med, J Gen Fam Med, IDCases, J Dermatol, Clin Case Rep, J Med Case Rep, BMC Infect Dis); and case series with per-patient tables.

Result: **3 cases accepted** (NSTI, meningitis, acute S. aureus endocarditis). **Cellulitis (both slots) and subacute viridans streptococcal endocarditis: not filled** (see "Targets not filled").

| # | Target | Case file | Data bar | Main caveat |
|---|---|---|---|---|
| 2 | 壊死性軟部組織感染症 / NSTI | `cases_blind2/NSTI_GROUP_A_STREP_HAND_PMC12451225.json` | met (WBC, CRP, procalcitonin, creatinine at 3 points) | 17-year-old; STSS/ARDS; no temperature |
| 3 | 急性細菌性髄膜炎 / bacterial meningitis | `cases_blind2/BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562.json` | met (WBC 4, CRP 4, creatinine 5; CSF 2) | Listeria, not pneumococcal; LP on day 1 after ceftriaxone + dexamethasone |
| 4a | 感染性心内膜炎（急性・黄色ブドウ球菌）/ acute S. aureus IE | `cases_blind2/INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560.json` | met (CRP, WBC, creatinine at 5 points) | MRSA (community-associated); valve-surgery day approximate |
| 1 | 蜂窩織炎・丹毒 / cellulitis | — | — | not found (24 full texts read) |
| 4b | 感染性心内膜炎（亜急性・口腔内レンサ球菌）/ subacute VGS IE | — | — | not found (15 VGS full texts read, plus 14 other endocarditis texts) |

---

## Accepted cases

### 2. 壊死性軟部組織感染症 / Necrotizing soft-tissue infection — `NSTI_GROUP_A_STREP_HAND_PMC12451225`

- **Title**: Severe Necrotizing Fasciitis Following Minor Neglected Left-Hand Wound Complicated With Toxic Shock Syndrome and Multiorgan Failure: A Case Report and Literature Review
- **Authors**: Hassanien A, Sewify K, Alshaer A, Gomaa W, Shararibo M
- **Journal / year**: Cureus 2025;17(8):e90537. doi:10.7759/cureus.90537
- **PMCID / PMID / URL**: PMC12451225 / 40988783 / https://pmc.ncbi.nlm.nih.gov/articles/PMC12451225/
- **License (quoted)**: "This is an open access article distributed under the terms of the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use, distribution, and reproduction in any medium, provided the original author and source are credited."
- **Why typical**: A previously healthy young man had textbook type II (monomicrobial) A群レンサ球菌 / group A streptococcal necrotizing fasciitis of a limb after a minor hand wound. It was first called cellulitis at a regional hospital, then progressed to dusky, discoloured, swollen skin with septic shock. 劇症型溶血性レンサ球菌感染症 / streptococcal toxic shock syndrome, the common severe complication of this disease, explains the ARDS, ejection fraction 35 %, coagulopathy and transaminase rise. Management was urgent fasciotomy and debridement on arrival, daily re-debridement for 5 days, broad antibiotics de-escalated to ampicillin, and IVIG. Recovery came with extubation on day 5. A different site (upper limb) and patient from the round-1 groin/thigh NSTI.
- **Data quality**: Table 1 gives day 1/3/6 (day 0/2/5) values for WBC 43.3 → 18 → 12, procalcitonin 26.4 → 2 → 0.28, CRP 293 → 247 → 79 mg/L, INR, PTT, AST, ALT, creatinine and BUN. P/F ratio was 97 on admission and > 300 on day 5. Debridement day (0) is explicit, and antibiotics started at the referring hospital (about day -1).
- **Caveats**: 17 years old. Temperature is never reported. The text gives liver enzymes ALT 123 / AST 132, against 89 / 81 in Table 1 Day 1; the table values were used. Five other students "reported similar symptoms" (possible GAS cluster). Imaging for soft-tissue gas was not reported. The re-debridement days (1–4) are inferred from "daily ... for five days". The day-5 P/F ratio is censored (> 300), and the adapter does not parse censored strings.

### 3. 急性細菌性髄膜炎 / Acute bacterial meningitis (adult) — `BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562`

- **Title**: Rapid CSF Molecular Diagnosis of Listeria monocytogenes Meningoencephalitis in an Elderly Immunocompetent Patient: A Case Report
- **Authors**: Andrejkovits Á, Ladó R, Pop A, Coșeriu R, Vintilă C, Man A, Văsieșiu A, Gîrbovan E
- **Journal / year**: Diagnostics (Basel) 2026;16(19):3162. doi:10.3390/diagnostics16193162
- **PMCID / PMID / URL**: PMC13664562 / not yet assigned / https://pmc.ncbi.nlm.nih.gov/articles/PMC13664562/
- **License (quoted)**: "Licensee MDPI, Basel, Switzerland. This article is an open access article distributed under the terms and conditions of the Creative Commons Attribution (CC BY) license."
- **Why typical**: リステリア髄膜炎 / Listeria monocytogenes meningitis in a 76-year-old man without known immunosuppression, the classic over-50 adult pathogen. He had 3 days of fever, chills, headache, nausea, vomiting and malaise. On the ward there was neck stiffness with mild Kernig signs, T 38.7 °C, WBC 10.8 with 93 % neutrophils and CRP 165 → 220 mg/L. The CSF showed 320 cells/µL (55 % neutrophils, 45 % lymphocytes), protein 158.6 mg/dL and glucose 28 mg/dL (serum 105), the typical Listeria picture. Empirical ceftriaxone was given (the classic gap), then ampicillin plus gentamicin after a CSF PCR hit, with culture confirmation. He defervesced by hospital day 3, CRP fell to 1.1 mg/L, the follow-up CSF showed 68 cells, and he was discharged on hospital day 18. The paper's point is the diagnostic test, not an unusual course.
- **Data quality**: Table 1 gives WBC/differential at 4 time points, CRP at 4, creatinine at 5, and ESR and fibrinogen at 2 (days 0/1/4/9/17). Table 2 gives CSF on day 1 and day 15. Antibiotic days are explicit: ceftriaxone day 0, vancomycin day 1, ampicillin + gentamicin day 2. Temperature has one number; the later points are qualitative ("Afebrile").
- **Caveats**: Listeria, not 肺炎球菌 / pneumococcus or 髄膜炎菌 / meningococcus (Listeria was allowed by the target list). Meningeal signs were negative in the emergency department and positive on the ward the same day. The LP was delayed to hospital day 2 (anticoagulation), after ceftriaxone and dexamethasone. Brainstem-type features (gait instability, positive Romberg, hiccups) point to a meningoencephalitis component; MRI was normal apart from chronic microvascular lesions. Dexamethasone may shape the WBC/CRP course. No opening pressure. No PMID yet.
- **Alternates (usable data, not chosen)**: PMC12335352 (Cureus 2025, Listeria meningitis in a 79-year-old man: blood labs on illness days 5/9/28, CSF at 3 points). Not chosen because ceftriaxone and piperacillin-tazobactam were started at another hospital, day 0 is ambiguous, and he had seizures; the paper is about diagnosis after prior antibiotics. PMC13291073 (Front Med Technol 2026, Listeria meningitis with daily WBC/CRP/PCT for 11 days). Not chosen because of a concurrent COPD exacerbation and heart failure, no meningeal signs, CSF of only 120 cells, and diagnosis by mNGS.

### 4a. 感染性心内膜炎（急性・黄色ブドウ球菌）/ Acute Staphylococcus aureus infective endocarditis — `INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560`

- **Title**: From Cough to Multi-Organ Embolis: A Rare Case of MRSA-Induced Infective Endocarditis With Successful Surgical Management
- **Authors**: Nairat M, Abdul-Hafez HA, Darwazah AK, Alaqra A, Zuhud J, Abu Baker M, Sawalha AMA
- **Journal / year**: Clinical Case Reports 2025;13(12):e71646. doi:10.1002/ccr3.71646
- **PMCID / PMID / URL**: PMC12685560 / 41376832 / https://pmc.ncbi.nlm.nih.gov/articles/PMC12685560/
- **License (quoted)**: "This is an open access article under the terms of the http://creativecommons.org/licenses/by-nc-nd/4.0/ License, which permits use and distribution in any medium, provided the original work is properly cited, the use is non-commercial and no modifications or adaptations are made."
- **Why typical**: Classic acute left-sided 黄色ブドウ球菌 / S. aureus native-valve endocarditis with a skin portal (a penetrating toe wound with purulent discharge) and a 10-day fever history. On admission he had T 39.1 °C, HR 120, a new apical pansystolic murmur, splinter haemorrhages, Osler nodes and Janeway lesions, persistent bacteraemia, and a mitral mass with severe regurgitation. Septic shock followed within an hour, with embolism to brain, spleen and kidney, and he had urgent mitral valve replacement for leaflet destruction, perforation and vegetations on both leaflets. CRP fell 280 → 30 mg/L afterwards. The "rare" in the title refers to community-associated MRSA in a person who does not inject drugs, not to the clinical course.
- **Data quality**: Table 1 gives values on hospital days 1/2/10/15/16 (day 0/1/9/14/15): CRP, WBC, creatinine, Hb and K at 5 points; platelets, Na, BUN, AST and ALT at 4; INR at 4. Antibiotic start is explicit (day 0). The surgery day is not stated (between day 1 and day 9; recorded as day 2, approximate).
- **Caveats**: MRSA rather than MSSA. The echo reports conflict: TTE showed a mass, TEE "no visible vegetations", the abstract says "large vegetations", and surgery found vegetations; both echo records are kept. The Table 1 unit labels are wrong (CRP "10^3/L", creatinine "mEq/L"). Hb is 8.6 g/dL in the text and 10.1 g/dL in the table. A 2-week cough with lobar consolidation (MRSA pneumonia or emboli) overlaps the course. The day-0 negatives for crackles, RUQ tenderness, neck stiffness and mental status come from "the rest of the systemic examination was unremarkable". Only one temperature value.

---

## Targets not filled

### 1. 蜂窩織炎・丹毒 / Cellulitis or erysipelas of a limb — no usable case (24 full texts read)

No typical adult limb cellulitis or erysipelas treated with antibiotics alone was found with day-level labs. I also found none with even 2 dated numeric points for the core labs, so the "below the data bar" fallback could not be used either: every typical candidate had a single lab set on admission plus qualitative follow-up ("CRP gradually reduced", "afebrile"). This round's widened sources, all fruitless, were drug-reaction and TDM papers (vancomycin flushing, vancomycin haemolysis, linezolid lactic acidosis, cefazolin/ceftriaxone reactions), hospital-at-home reports, POCUS and thermal imaging, teaching cases, Japanese-indexed journals, streptococcal-bacteraemia reports (GAS, GBS, GCS/GGS, SDSE), and case series with per-patient tables. Open-access cellulitis reports fall into the same groups as in round 1: zebra pathogens, mimics, complications that are the paper's point, and atypical sites or hosts. The closest typical ones (PMC4480806 arm/chest cellulitis on lymphoedema; PMC7119151 leg erysipelas after bypass with GGS bacteraemia; PMC7218289 recurrent GBS arm cellulitis) each have one lab time point per episode. Suggested coordinator options: take individual-patient data from a trial supplement or a cohort's figure-free appendix, or accept a non-PMC open source.

### 4b. 感染性心内膜炎（亜急性・口腔内レンサ球菌）/ Subacute viridans streptococcal endocarditis — no usable case

15 full texts of viridans-group streptococcal endocarditis were read by hand, after automatic ranking of about 300 VGS endocarditis full texts. Typical subacute cases (weeks of fever, murmur, oral source) are written up with a single admission lab table and qualitative follow-up. The best typical one, **PMC7813535** (Cureus 2020, Streptococcus gordonii mitral IE after vigorous flossing: 3 weeks of nightly fever, CRP 14 mg/dL, ESR 95, penicillin G + gentamicin, cultures cleared on hospital day 3), has labs at presentation only. Cases with serial tables were complication- or host-driven: agranulocytosis on ceftriaxone, glomerulonephritis with ANCA, meningitis presentation, haemodialysis, or prosthetic valves. Note: PMC13644715 (S. mitis IE with ceftriaxone-induced agranulocytosis) was checked as a round-1-style "drug event late in the course" case, but its IE phase has only admission values plus "decreasing inflammatory markers".

---

## Rejected candidates (full text read; one line each)

### Cellulitis / erysipelas
- PMC7507150 — "55-year old woman with erysipelas" (Postepy Dermatol Alergol 2020): facial erysipelas with Kartagener syndrome; no serial labs.
- PMC4480806 — cellulitis on post-mastectomy lymphoedema (arm, chest, back); one lab set; discharged hospital day 5.
- PMC12919994 — facial erysipelas in pregnancy (CMAJ 2026); face, afebrile, one lab set.
- PMC13135850 — vancomycin flushing syndrome; leg cellulitis re-labelled as MRSA hospital-acquired pneumonia sepsis; drug-reaction focus.
- PMC9359971 — recurrent group G streptococcal bacteraemia; the index episode is pneumonia/COPD, not cellulitis.
- PMC5567966 — retrospective cohort of cellulitis in older people; aggregates only.
- PMC7119151 — leg erysipelas after femoro-tibial bypass with SDSE bacteraemia (image report); one lab set.
- PMC10173545 — thermal imaging cohort; aggregates only.
- PMC9811058 — hospital-at-home sepsis; urinary source, not cellulitis.
- PMC8897660 — POCUS of lower-limb erythema; necrotizing fasciitis with amputation, no labs.
- PMC12073849 — leg erysipelas treated with acupuncture only (no antibiotics); no labs.
- PMC11452250 — erysipelas during COVID-19 (letter); no labs.
- PMC7245975 — erysipelas on a mastectomy scar (chest wall); one lab set.
- PMC11847517 — SDSE invasive infection with COVID-19, no skin focus; fatal on day 1.
- PMC7738281 — persistent S. pyogenes forearm infection with TSS in a 14-year-old; paediatric; admission labs only.
- PMC12959119 — vancomycin immune haemolytic anaemia; MRSA hardware infection, not cellulitis.
- PMC13643893 — HLH after severe leg erysipelas with EBV reactivation; complication focus; no dated values.
- PMC12541667 — abdominal-wall erysipelas; atypical site; one numeric lab set.
- PMC7218289 — recurrent GBS arm cellulitis on lymphoedema; one lab set per episode; genomic focus.
- PMC5642131 — ceftriaxone for MSSA bacteraemia case series; the cellulitis cases have no lab values.
- PMC6944825 — acute oesophageal necrosis after inguinal cellulitis with abscess (drained); one lab set.
- PMC12777370 — afebrile recurrent polymicrobial cellulitis with linezolid lactic acidosis; atypical.
- PMC12532424 — "obscure skin infection" of a lymphoedematous thigh pannus; antibiotics stopped on day 3; atypical course.
- PMC7854318 — SDSD septic shock with arm swelling; death on day 0; one lab set.

### Necrotizing soft-tissue infection
- PMC13500888 — GAS NSTI rapid-antigen case series (3 cases); admission labs only.
- PMC12522013 — GAS NSTI rapid-antigen case series (3 cases); admission labs only.
- PMC13589848 — GAS NF of the leg in Indonesia; only creatinine has 3 points (WBC 2, temperature 1).
- PMC12964327 — "NF camouflaging as cellulitis"; polymicrobial type I NF in a person who injects drugs; baseline labs only.
- PMC12511119 — GAS NSTI rescued with VA-ECMO and CRRT; extreme course; narrative values only.
- PMC12159648 — gas-forming MSSA NF after DKA with pyomyositis and septic arthritis; multi-visit complex course.
- PMC9351906 — household transmission of GAS NF (shoulder/arm); admission labs only.
- PMC7781785 — spontaneous chest-wall NF treated first as anaphylaxis; admission labs only.
- PMC11259388 — NF of the hand after a plant injury in a cachectic host; admission labs only.
- PMC11398856 — NF of the leg treated with continuous local antibiotic perfusion (technique paper); admission labs only.
- PMC11451477 — NF/myositis with STSS (emm22 genomics) and HUS; admission labs only.
- PMC12508784 — CA-MRSA NSTI in a 13-year-old; paediatric; one lab set.
- PMC2174498 — "Surviving STSS" (2007); S. mitis bacteraemia, no surgery, NF not confirmed.
- PMC12624155 — STSS treated with IVIG; source a skin ulcer behind the ear, no NSTI or surgery.
- PMC12414524 — STSS; no NSTI.
- PMC11015911 — critical STSS from pneumonia/empyema; no NSTI.
- PMC10267757 — GAS leg NF in a Japanese man (image report); no labs.

### Acute bacterial meningitis (adult)
- PMC9679341 — two healthy adults with pneumococcal meningitis / subdural abscess; blood labs at one time point; brain lesions ("exceptional").
- PMC8921837 — Listeria meningitis presenting with diplopia/ptosis, afebrile, no meningeal signs; atypical.
- PMC12335352 — Listeria meningitis after prior antibiotics (FilmArray); alternate (see above).
- PMC13291073 — Listeria meningitis with COPD exacerbation (mNGS); alternate (see above).
- PMC8864598 — pneumococcal meningitis starting on day 9 of a COVID-19 admission, after tocilizumab and dexamethasone; nosocomial, atypical.
- PMC11422092 — Listeria meningitis in a 25-year-old on immunosuppressants (adult Still's disease, prior TB); immunocompromised host.

### Infective endocarditis
- PMC13644715 — S. mitis IE with ceftriaxone agranulocytosis; IE phase has admission values only; drug-event focus.
- PMC9366033 — viridans IE presenting with headache and Osler nodes; one lab time point.
- PMC11886804 — S. oralis IE as FUO (Japan); one lab time point; surgery day 19.
- PMC6735553 — S. mitis IE found at autopsy; died on day 1.
- PMC12168878 — MSSA aortic IE with stroke and discitis; one lab set.
- PMC10146384 — MSSA IE from septic prepatellar bursitis; one lab set.
- PMC11260278 — MSSA IE after laser hair removal; one lab set.
- PMC13091489 — two IE cases with spondylodiscitis; Klebsiella/Pseudomonas and S. lugdunensis/Morganella, not target organisms.
- PMC13102272 — S. salivarius bacteraemia/IE presenting as meningitis; one CBC.
- PMC10436997 — MRSA mitral IE readmitted with prosthetic-knee infection and daptomycin eosinophilic pneumonia; complicated.
- PMC2390575 — S. aureus mitral IE in atopic dermatitis; one lab set, qualitative follow-up.
- PMC6443909 — S. aureus aortic IE diagnosed by cardiac CT (abscess, VF, heart block); narrative only.
- PMC12919353 — MSSA IE in a patient on chemotherapy for breast cancer; immunocompromised host.
- PMC12513862 — nafcillin hypokalaemia; MSSA vertebral osteomyelitis/epidural abscess, not IE.
- PMC12151523 — ceftriaxone thrombocytopenia; pancreatitis, not IE.
- PMC12920043 — cefazolin coagulopathy; MSSA bacteraemia/pneumonia in CKD; IE not shown.
- PMC10756951 — IE presenting as rhabdomyolysis and muscle abscess; afebrile, no murmur; atypical.
- PMC10551061 — pneumococcal mitral IE in a 4-year-old; paediatric.
- PMC12478497 — S. mutans IE presenting as NSTEMI (coronary embolism); atypical; one lab set.
- PMC7813535 — S. gordonii IE after flossing; typical subacute VGS but labs at presentation only (see 4b).
- PMC6822879 — IE "masked by narrow focus thinking"; 6-month missed course; diagnostic-error focus.
- PMC8055607 — penicillin-resistant S. mitis/oralis IE; resistance focus; one lab set.
- PMC11375587 — Cu-DOTATATE PET IE case series; prosthetic valve; imaging focus.
- PMC11157464 — subacute S. viridans aortic IE with weight loss and splenic infarct; one lab set.
- PMC11000852 — S. mitis tricuspid IE in a person who injects drugs, with thrombocytopenia; right-sided.
- PMC13450983 — S. cristatus IE with crescentic GN and PR3-ANCA; GN focus; course in a figure.
- PMC5438014 — S. mutans IE with immune-complex GN and plasmapheresis; GN focus.
- PMC4259083 — MSSA tricuspid IE with GN mimicking C3 glomerulopathy; right-sided; GN focus.
- PMC10996068 — S. gordonii IE case series (3 cases) with genomics; no serial labs.
- PMC12685560 was accepted (4a); no other acute S. aureus candidate had serial tables.

### Title-level rejects (not opened; reason)
- Cellulitis: orbital/periorbital/facial/cervicofacial/odontogenic; mimics (Sweet syndrome, Wells syndrome, lymphoma, stasis dermatitis, vasculitis, gout/pseudogout, erythema nodosum, calciphylaxis, carcinoma erysipeloides); zebra organisms (Pseudomonas, Shewanella, Vibrio, Aeromonas, Myroides, Helicobacter cinaedi, Campylobacter, Capnocytophaga, Pasteurella, Haematospirillum, Tissierella, Sphingobacterium, Edwardsiella, melioidosis, fungi, mycobacteria); paediatric and neonatal.
- NSTI: Fournier/perineal/cervical/breast/abdominal-wall/retroperitoneal sites; post-procedural; Vibrio/Aeromonas/Klebsiella/Clostridium/fungal; neutropenic or transplant hosts.
- Meningitis: neonatal/paediatric; post-neurosurgical; CSF leak/recurrent; Haemophilus, S. suis, GBS, Gram-negative, fungal, TB; complication-focused (vasculitis, cerebral venous sinus thrombosis, ventriculitis, hearing loss).
- Endocarditis: prosthetic valve/device/TAVI; right-sided or injection-drug-use; congenital heart disease; zebra organisms (S. sinensis, S. equi, Abiotrophia, Gemella, Aerococcus, HACEK, Bartonella, Coxiella); complication-focused (mycotic aneurysm, haemorrhage, GN/ANCA, Gerbode defect).

---

## Outside-vocabulary findings kept (not scored)

- `prolonged_capillary_refill`, `lrinec_score`, `contacts_with_similar_illness`, `soft_tissue_abscess_collection` (PMC12451225)
- `gait_instability`, `kernig_sign`, `romberg_sign`, `bradylalia`, `hiccups`, `csf_chloride`, `csf_appearance_turbid`, `leptomeningeal_enhancement_mri`, `hydrocephalus`, `chronic_periventricular_microvascular_lesions_mri` (PMC13664562)
- `splinter_hemorrhages`, `osler_nodes`, `janeway_lesions`, `penetrating_toe_wound`, `severe_mitral_regurgitation_echo`, `renal_infarct` (PMC12685560)
