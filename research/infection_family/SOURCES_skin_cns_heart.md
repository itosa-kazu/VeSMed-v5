# SOURCES — group `skin_cns_heart` (2026-10-19)

Targets: 蜂窩織炎 / cellulitis of a limb; 壊死性軟部組織感染症 / necrotizing soft-tissue infection; 細菌性髄膜炎 / acute bacterial meningitis in an adult; 感染性心内膜炎 / infective endocarditis.

Search method: Europe PMC REST search (`OPEN_ACCESS:Y`, title/abstract/full-text terms per target, negative title filters for orbital / neonatal / fungal / zebra organisms, etc.), then full-text XML for every hit. A script ranked the downloaded full texts by how many serial-lab table rows and day-labelled columns they had (about 500 cellulitis/erysipelas, 490 NSTI, 450 meningitis and 340 endocarditis full texts were ranked automatically). The top-ranked texts and any typical-looking titles were then read by hand. The hand-screened counts are given per target below.

Result: 3 cases accepted. **Cellulitis: no usable typical case found** (see below).

---

## 1. 壊死性軟部組織感染症 / Necrotizing soft-tissue infection — ACCEPTED

- **Case file**: `cases/NSTI_GROUP_A_STREP_PMC13398231.json`
- **Title**: A Minor Sports Injury with Major Consequences: Probable Streptococcal Toxic Shock Syndrome and Necrotizing Soft Tissue Infection in a Young Adult—A Case Report
- **Authors**: Stangiewicz B, Korzep L, Takahashi K, et al.
- **Journal / year**: Reports (MDPI) — Clinical Practice and Surgical Cases, 2026; doi:10.3390/reports9030215
- **PMCID / PMID / URL**: PMC13398231 / 42496512 / https://pmc.ncbi.nlm.nih.gov/articles/PMC13398231/
- **License (quoted)**: "Licensee MDPI, Basel, Switzerland. This article is an open access article distributed under the terms and conditions of the Creative Commons Attribution (CC BY) license."
- **Why typical**: Group A streptococcal (type II) NSTI of the groin/thigh after blunt trauma without a skin break, which is the textbook "cryptogenic" scenario. Pain was disproportionate to the limited skin signs. Swelling, warmth and erythema spread over 2 days. She had septic shock on arrival, lactate 8.3 mmol/L, raised CK and myoglobin, AKI, and CT inflammation along the fascial planes. Treatment was debridement of necrotic tissue on day 2, then penicillin plus clindamycin, with recovery and discharge on hospital day 36. Probable streptococcal toxic shock syndrome is a common complication of this disease, not a different one.
- **Data quality**: Very good. A table gives WBC, CRP, procalcitonin, lactate, creatinine, Hb, platelets, Na, K, AST, ALT and bilirubin at 7 time points (admission, hospital days 2, 3, 4, 7, 12, 16), and CK and myoglobin at 3. The days of the actions are stated: antibiotics day 0, debridement day 2, de-escalation day ~3. Narrative follow-up runs to discharge.
- **Caveats**: Body temperature is never reported. Table/text days are read as hospital days (day = N − 1), so there is a ±1-day ambiguity. CT does not say whether soft-tissue gas was present. Urea (not BUN) is kept outside the vocabulary. The operation found necrotic subcutaneous tissue and superficial muscle, with "no clear macroscopic fascial involvement". CRP rose again from day 6 to day 11 without comment.

## 2. 細菌性髄膜炎 / Acute bacterial meningitis (adult) — ACCEPTED AS LEAST ATYPICAL

- **Case file**: `cases/BACTERIAL_MENINGITIS_PNEUMOCOCCAL_ADULT_PMC12973111.json`
- **Title**: Mastoiditis With Pneumocephalus on CT: An Uncommon Clue to Underlying Bacterial Meningitis
- **Authors**: Alshehhi M, Alrajaby H, Tannouri L
- **Journal / year**: Cureus, 2026; doi:10.7759/cureus.103191
- **PMCID / PMID / URL**: PMC12973111 / 41815588 / https://pmc.ncbi.nlm.nih.gov/articles/PMC12973111/
- **License (quoted)**: "This is an open access article distributed under the terms of the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use, distribution, and reproduction in any medium, provided the original author and source are credited."
- **Why chosen**: A previously healthy 33-year-old man had Streptococcus pneumoniae meningitis from a mastoid (otogenic) focus, which is the most common adult pathogen by a classic route. He had fever 38.2 °C, confusion, agitation, GCS 13 and neck stiffness. Blood showed WBC 24.2 × 10^3/µL, CRP 117 → 452 mg/L and procalcitonin 6.1 ng/mL. CSF showed 900 cells/µL with 90 % polymorphs, protein 92 mg/dL, lactate 5.06 mmol/L and Gram-positive diplococci, and S. pneumoniae was found by CSF PCR. He received ceftriaxone + vancomycin + dexamethasone from day 0 and recovered fully after 14 days.
- **Why "least atypical", not typical**: The authors themselves call it "an unusual presentation of pneumococcal meningitis" because CT showed pneumocephalus. CSF glucose was normal (70 mg/dL). The LP was delayed (4 dry taps in the ED, then a fluoroscopic LP "later") until after antibiotics, so the CSF day is unknown and assigned day 1 (approximate). CSF and blood cultures were negative because of the antibiotics. No CSF opening pressure was measured.
- **Data quality**: Good for blood. WBC, CRP and procalcitonin are given at 5 time points (hospital days 1, 2, 4, 8, 14). Temperature is given only at presentation. CSF was sampled once.
- **Other usable but more atypical candidates** (kept for the coordinator):
  - PMC13366205: 82-year-old woman with otogenic serotype 3 pneumococcal meningitis complicated by pyogenic ventriculitis. CRP/WBC at 6 time points and CSF at 3. Excluded because ventriculitis is a rare complication and the course was refractory.
  - PMC12004031: meningococcal serogroup W135 case series. Case 2 is a 27-year-old man with labs on days 1/3/7, but he had seizures and shock, CSF is reported only qualitatively, and he was still intubated at the end of the report.
- **Hand-screened full texts for this target**: 20 (listed under rejected candidates).

## 3. 感染性心内膜炎 / Infective endocarditis — ACCEPTED

- **Case file**: `cases/INFECTIVE_ENDOCARDITIS_MSSA_MITRAL_PMC6310943.json`
- **Title**: Intravenously administered cloxacillin-induced neutropenia with eosinophilia in a patient with infective endocarditis: a case report
- **Authors**: Jayaweera JAAS, Abeydeera WPH, Ranasinghe GR
- **Journal / year**: Journal of Medical Case Reports, 2018; doi:10.1186/s13256-018-1933-3
- **PMCID / PMID / URL**: PMC6310943 / 30593283 / https://pmc.ncbi.nlm.nih.gov/articles/PMC6310943/
- **License (quoted)**: "Open AccessThis article is distributed under the terms of the Creative Commons Attribution 4.0 International License (http://creativecommons.org/licenses/by/4.0/), which permits unrestricted use, distribution, and reproduction in any medium, provided you give appropriate credit to the original author(s) and the source, provide a link to the Creative Commons license, and indicate if changes were made."
- **Why typical**: Subacute native-valve endocarditis on a myxomatous, prolapsed mitral valve in a 38-year-old man. He had 3 weeks of fever and fatigue, temperature 39.4 °C, pallor, an apical pansystolic murmur and grade II MR, and a 7 × 13 mm vegetation on the posterior mitral leaflet. Three of three blood cultures grew Staphylococcus aureus (MSSA), and the 72-h clearance culture was still positive (persistent bacteremia). He responded to cloxacillin after empirical ceftriaxone: CRP fell 231 → 56 → 29 → 16 mg/L and the vegetation shrank 7 × 13 → 4 × 8 mm and then disappeared. No surgery was needed.
- **Data quality**: Good. A table gives WBC, differential, Hb, platelets, CRP, ESR and echo vegetation status/size at 9 time points (admission to day 34). Antibiotic days are explicit (ceftriaxone day 0, cloxacillin day 1). Follow-up runs to discharge and 6 months.
- **Caveats**: (1) The paper's main point is a drug adverse event. From about day 22–24, cloxacillin-induced neutropenia with eosinophilia, high fever (39.6 °C), a CRP/ESR rebound and a GGT/ALP rise followed; cloxacillin was stopped (~day 24) and no further antibiotics were given. These points are kept as printed, cloxacillin is recorded in `exposures`, and `stop_suspected_drug` is recorded on ~day 24. The endocarditis course proper is days 0–22. (2) It is unclear whether table day columns count days of cloxacillin or hospital days (±1 day), so they are marked approximate. (3) The unit labels in the article are wrong: "WBC/mm3", "Platelets (106/mm3)" and "IU/ml" for liver enzymes. The values are recorded in the evident units and this is explained in `quality_warnings`. The text gives WBC 990/mm3 on day 24, against 2.5 × 10^3 in the table. (4) No valve surgery was done. Peripheral stigmata are not described.

## 4. 蜂窩織炎 / Cellulitis of a limb — NO USABLE TYPICAL CASE FOUND

About 20 full texts were hand-screened, beyond the automatic ranking of about 500 cellulitis/erysipelas full texts (queries on title, abstract and full text for cellulitis/erysipelas with CRP/WBC/day terms, and for common pathogens: group A/C/G streptococci, Streptococcus dysgalactiae, Streptococcus agalactiae, Staphylococcus aureus). None met both the typicality filter and the data bar. Open-access case reports of limb cellulitis fall into three groups:
- zebra pathogens (Acinetobacter, Pseudomonas, Shewanella, Vibrio, Myroides, Helicobacter cinaedi, Citrobacter, Pasteurella, etc.);
- cellulitis mimics (Sweet syndrome, lymphoma, vasculitis, stasis dermatitis);
- cellulitis followed by a separate complication or drug reaction, which is the paper's point (thrombocytopenia, IgA vasculitis, GI bleeding, STSS, epidural empyema, compartment syndrome).

Ordinary streptococcal limb cellulitis with day-level labs is apparently not published as a case report. Trials and cohorts (e.g. PMC10578506 natural history; PMC5036916 early response; PMC12712028 image analysis) report only aggregates. No atypical case was substituted. Possible next steps for the coordinator: accept erysipelas of the leg; accept a cellulitis case whose labs exist only at admission + one follow-up; or take individual-patient data from a trial supplement, if any exists.

---

## Rejected candidates (one line each)

### Cellulitis / erysipelas
- PMC12712028 — digital image analysis of cellulitis treatment response; cohort aggregates only.
- PMC10578506 — natural history of lower-limb cellulitis from trial data; aggregates only.
- PMC13348672 — recurrent leg cellulitis after freshwater exposure, refractory, gastrocnemius myositis; only initial/peak/final labs.
- PMC12577505 — teicoplanin-induced thrombocytopenia in leg cellulitis; drug-reaction focus; WBC at day 1/day 11/post only, no CRP.
- PMC6098749 — tedizolid case series (obese patients, failed empirical therapy, myositis); few narrative lab values.
- PMC13540971 — streptococcal forearm cellulitis revealing immune thrombocytopenia; bilateral, labs given only as ranges.
- PMC11293052 — erector spinae block for thigh cellulitis analgesia; no labs.
- PMC9968592 — bilateral leg cellulitis seen in a chiropractic clinic; no serial labs.
- PMC13541646 — cellulitis on chronic lymphedema with severe hyperkeratosis and debridement; single-time labs.
- PMC12006870 — streptococcal toxic shock syndrome from cellulitis after a fall (2 cases); STSS, not plain cellulitis; narrative labs.
- PMC7692715 — facial erysipelas complicated by exudative pericarditis; not a limb, complicated.
- PMC5576416 — streptococcal leg cellulitis followed by IgA vasculitis; admission labs only.
- PMC12859816 — leg cellulitis with massive GI bleeding (rivaroxaban + piperacillin/tazobactam); drug-interaction focus, day-1 labs only.
- PMC10679847 — MSSA leg cellulitis with coxsackievirus B sepsis and pancytopenia; authors call it unusual.
- PMC12893790 — tattoo cellulitis with ACE-inhibitor angioedema; no lab tables; atypical.
- PMC9755814 — lymphedema/cellulitis after COVID-19 vaccine; no labs.
- PMC12137658 — recurrent cellulitis with lymphoedema in Noonan syndrome; genetic-syndrome focus.
- PMC11452019 — forearm cellulitis with compartment syndrome and fasciotomy; rehabilitation focus, no labs.
- PMC11001457 — hand cellulitis followed by spinal epidural empyema and paraplegia; rare complication.
- Title-level rejects (rare pathogen / host / mimic, not opened): PMC12728360 Acinetobacter lwoffii; PMC12228951 Pseudomonas putida; PMC12303018 E. coli in Waldenström macroglobulinaemia; PMC12422065 Citrobacter koseri; PMC12854272 / PMC10367205 Shewanella; PMC12615991 Vibrio fluvialis; PMC6745435 / PMC8024596 Myroides; PMC10598506 Helicobacter cinaedi (no license statement); PMC13199929 Streptococcus equi; PMC10097429 Pasteurella; PMC6143700 group C streptococcal cellulitis "looking deeper than the skin"; PMC12046178 erysipelas to epiglottitis (no license statement).

### Necrotizing soft-tissue infection
- PMC7390563 — NF within 72 h of skin infection in dalbavancin trials (3 patients); one time point per patient.
- PMC11622346 — fulminant Klebsiella NF with intra-abdominal air; authors call the presentation atypical.
- PMC12376572 — NF treated with chlorine dioxide in an immunocompromised patient; nonstandard therapy.
- Title-level rejects (site/pathogen/host atypical, not opened): cervical / Fournier / breast / periorbital NSTI; Vibrio vulnificus, Aeromonas, Pasteurella, Klebsiella, fungal NSTI; post-procedural NSTI.

### Acute bacterial meningitis (adult)
- PMC12223023 — penicillin-resistant pneumococcal meningitis in a 3-month-old infant; not adult.
- PMC11753072 — pneumococcal meningitis as part of Austrian syndrome (endocarditis, valve replacement); one lab time point.
- PMC11315615 — meningococcal B meningitis in Japan, 55-year-old man; admission labs only.
- PMC10044317 — invasive pneumococcal meningitis in a 23-month-old child; not adult (ChatGPT-assisted text).
- PMC13366205 — otogenic pneumococcal meningitis complicated by pyogenic ventriculitis, 82-year-old woman; rare complication (second choice).
- PMC12004031 — meningococcal W135 cluster; meningitis case with seizures/shock, CSF qualitative only, still intubated (third choice).
- PMC13238774 — meningitis with ischemic stroke in Bhutan; no LP (thrombocytopenia), no pathogen.
- PMC10215215 — cohort of 52 adults with pneumococcal meningitis; aggregates only.
- PMC1269448 — procalcitonin kinetics study; group medians only.
- PMC12202243 — influenza-associated pneumococcal meningitis, "complex presentation"; no serial table.
- PMC9637964 — bacterial meningitis complicated by a cerebrovascular event; complicated, little serial data.
- PMC11788606 — Streptococcus agalactiae meningitis in an adult; uncommon pathogen.
- PMC8503792 — group B streptococcal meningitis with otitis media; uncommon pathogen; no license statement in the full text.
- PMC12490151 — isolated oculomotor palsy in meningococcal meningitis; complication focus.
- PMC11364120 — postencephalitic immune-mediated psychosis after pneumococcal meningitis; complication focus.
- PMC11878294 — cefotaxime-resistant Neisseria meningitidis fulminant meningitis; resistance focus; no license statement.
- PMC10315451 — pneumococcal mastoiditis with meningitis and endocarditis; Austrian-like, complicated.
- PMC10927019 — cardiac complication of pneumococcal meningitis; complication focus.
- PMC11438534 — cortical laminar necrosis after pneumococcal meningitis; rare complication.
- Title-level rejects: Streptococcus suis, Klebsiella (hypervirulent), Listeria, Salmonella, Nocardia, Moraxella, post-neurosurgical meningitis, CSF-leak / recurrent meningitis, paediatric series.

### Infective endocarditis
- PMC12928843 — levofloxacin-resistant Streptococcus gordonii IE in a 92-year-old woman; no vegetation seen, trends only in a figure, palliative care.
- PMC12374773 — MSSA aortic valve IE found late after contrast nephropathy and spondylodiscitis; atypical course.
- PMC11332270 — Streptococcus sanguinis IE with anorexia nervosa and multiple mycotic aneurysms; atypical host and course.
- PMC6971386 — "classic" Streptococcus mutans subacute IE; no serial labs; fatal intracranial haemorrhage soon after antibiotics.
- PMC13152097 — MSSA mitral IE with classic stigmata in a 17-year-old girl; no lab values.
- PMC13338679 — Streptococcus sanguinis mitral IE in a 17-year-old boy with valve replacement; labs only in a figure (2 CRP values in the text).
- PMC13198171 — Staphylococcus aureus double-valve IE presenting as acute respiratory failure without a murmur; authors call it atypical; admission labs only.
- PMC8683463 — IE after COVID-19 pneumonia (2 cases); culture-negative / mixed organisms.
- PMC13560898 — multivalvular Streptococcus mitis IE in an adolescent with a ventricular septal defect; congenital-heart-disease host.
- PMC6076147 — viridans streptococcal IE with orthodontic appliance; no lab table.
- PMC10082973 — complicated community-acquired S. aureus IE; narrative values only.
- PMC10466259 — native aortic IE with large vegetations and systemic emboli; complication focus.
- PMC12597838 — native mitral IE with intermittent heart block; complication focus.
- PMC8060113 — left-sided S. aureus IE treated with moxifloxacin monotherapy; nonstandard therapy.
- PMC13546125 — tricuspid valve IE; right-sided, not opened in detail.
- PMC12517309 — tricuspid valve IE with severe regurgitation; no license statement in the full text.
- PMC13030878 — IE presenting as myocardial infarction; authors call it rare.
- PMC9865154 — fatal MRSA native-valve IE with multiple emboli (Maldives); fatal multi-embolic course.
- PMC11800071 — Abiotrophia defectiva IE with glomerulonephritis; uncommon pathogen.
- PMC10713172 — acute IE with left-ventricular pseudoaneurysm; rare complication.
