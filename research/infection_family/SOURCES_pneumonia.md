# SOURCES — pneumonia group (2026-10-19)

Case-collection agent, group `pneumonia`. Search: Europe PMC REST (`search` + `fullTextXML`), open-access only. One image-only table (PMC5044926) was read from the PMC image. No file in `stories/`, `distillations/`, `research/liver_slice/`, `research/blind_vs_llm/`, `docs/`, `research_notes/` or any other case file was opened.

Summary

| Phenotype | Case file | Meets CASE_SPEC data bar? | Main caveat |
|---|---|---|---|
| 市中肺炎（典型細菌性） / typical bacterial CAP | `cases/PNEUMONIA_BACTERIAL_CAP_PMC13402538.json` | yes (WBC 4 points, CRP 6, PaO2/FiO2 3) | severe end (sepsis, ICU, vasopressor, steroid); rhinovirus/enterovirus coinfection is the article's headline |
| 非定型肺炎 / atypical pneumonia | `cases/PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464.json` | **no** (one numeric point per item; follow-up qualitative) | レジオネラ肺炎 / Legionella, not マイコプラズマ肺炎 / Mycoplasma; WBC raised, lobar infiltrate |
| 誤嚥性肺炎 / aspiration pneumonia | `cases/PNEUMONIA_ASPIRATION_PMC6589965.json` | **no** (labs at day 0 only; day-10 imaging) | no serial labs |
| ウイルス性肺炎 / viral pneumonia | `cases/PNEUMONIA_VIRAL_COVID19_PMC7008073.json` | yes (11 daily points for WBC, platelets, creatinine, AST, ALT; LDH 8) | no CRP, no lymphocyte count; antiviral was lopinavir/ritonavir |

For 非定型肺炎 / atypical pneumonia and 誤嚥性肺炎 / aspiration pneumonia no case was both typical and above the data bar after about 20 and 15 full texts respectively. Typical-but-sparse was chosen over data-rich-but-atypical, and both files carry a "DOES NOT MEET the CASE_SPEC data bar" warning. The coordinator may drop them; data-rich alternates are listed below.

---

## 1. Typical bacterial community-acquired pneumonia / 市中肺炎（典型細菌性・肺炎球菌性大葉性肺炎）

- Title: Severe pneumococcal pneumonia with human rhinovirus/enterovirus coinfection leading to sepsis in a welder: a case report
- Authors: Peneva P, Kossian G, Nedelcev L, Coveney R, Yordanov P, Dimitrova V, Georgiev P, Mircheva N, Mustafa, Antonov, Tzenova, Botseva, Ilieva, Tasheva, Doga, Petkova, Dobreva
- Journal: Frontiers in Medicine (Lausanne) 2026; 13:1864223. doi:10.3389/fmed.2026.1864223
- PMCID PMC13402538 / PMID 42517044 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC13402538/
- License: "This is an open-access article distributed under the terms of the Creative Commons Attribution License (CC BY). The use, distribution or reproduction in other forums is permitted, provided the original author(s) and the copyright owner(s) are credited and that the original publication in this journal is cited, in accordance with accepted academic practice."
- Why typical: 64-year-old unvaccinated heavy smoker (welder), 4 days of cough and dyspnea, fever 38.6 °C, RR 30, SpO2 76–78 %, bronchial breathing / dullness / crackles over a dense right lower lobe consolidation with air bronchograms and small effusion, WBC 18.2, CRP 401 mg/L, 肺炎球菌 / Streptococcus pneumoniae bacteremia, slow resolution over 18 days on β-lactam + fluoroquinolone. Bacteremia, sepsis and small effusion are allowed common complications.
- Data quality: Table 1 (admission, day 4/6, day 10, discharge) + narrative days. WBC 4 points, CRP 6 points (including GP value), PaO2/FiO2 3 points, platelets/hemoglobin 4, urea 3, creatinine 2. Antibiotics on admission (cefepime + levofloxacin), meropenem switch on article day 3. Follow-up to discharge (article day 18) and 30 days.
- Caveats: severe (ICU, dopamine, methylprednisolone from article day 4, which may affect CRP/WBC; authors note WBC/CRP dissociation). Rhinovirus/enterovirus coinfection is the headline, though the authors cite it as common in severe CAP. "Day 4/6" table column mixes two days for some items (see JSON warnings). Candida lusitaniae in sputum on day 10 (fluconazole). Bilirubin day-4/6 entry unreadable.

## 2. Atypical pneumonia / 非定型肺炎（レジオネラ肺炎 / Legionella pneumonia）

- Title: Successful Outpatient Treatment of Legionella pneumophila Pneumonia With Lascufloxacin: A Case Report
- Author: Hirai J
- Journal: Cureus 2025; 17(3): e81207. doi:10.7759/cureus.81207
- PMCID PMC12022464 / PMID 40291230 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12022464/
- License: "This is an open access article distributed under the terms of the Creative Commons Attribution License CC-BY 4.0., which permits unrestricted use, distribution, and reproduction in any medium, provided the original author and source are credited."
- Why typical: the author writes "The patient had typical risk factors for Legionella pneumonia such as a recent hot spring trip, and typical vital signs (relative bradycardia), blood test (hyponatremia), and lobar pneumonia" and "the patient had a typical clinical history". 49-year-old smoker, one week of fever / headache / arthralgia, no cough, T 40.4 °C with pulse 80, Na 132, LDH 388, AST/ALT 56/47, CRP 21.5 mg/dL, WBC 13.4, right lower lobe consolidation with GGO, urinary antigen positive, afebrile by treatment day 3 on oral lascufloxacin (fluoroquinolone).
- Data quality: **below the data bar.** Numeric values only at day 0. Follow-up on article days 2, 7, 10 is qualitative (fever resolved; SpO2 not declined; WBC, Na, AST, ALT, LDH "normalized" by treatment day 10). Antibiotic start explicit (day 0).
- Caveats: レジオネラ肺炎 / Legionella, not マイコプラズマ肺炎 / Mycoplasma — WBC raised and infiltrate lobar, so it does not match the "WBC not high, interstitial" sub-description; it is the textbook Legionnaires' picture. Follow-up day numbering ambiguous (recorded day N−1, approximate). Outpatient, mild (A-DROP 1).
- Search note: typical マイコプラズマ肺炎 / Mycoplasma pneumoniae pneumonia case reports almost always report one admission lab set plus a narrative; every Mycoplasma report with serial tables found was a complication report (encephalitis, SJS/MIRM, thrombosis, cold agglutinin hemolysis, ARDS, macrolide-refractory). The closest Mycoplasma case (PMC5044926 case 2, child) has a serial table but no stated admission or macrolide start date.

## 3. Aspiration pneumonia / 誤嚥性肺炎

- Title: Lung Ultrasound for Initial Diagnosis and Subsequent Monitoring of Aspiration Pneumonia in Elderly in Home Medical Care Setting
- Authors: Namiki H, Kobayashi T
- Journal: Gerontology and Geriatric Medicine 2019; 5: 2333721419858441. doi:10.1177/2333721419858441
- PMCID PMC6589965 / PMID 31259205 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6589965/
- License: "This article is distributed under the terms of the Creative Commons Attribution-NonCommercial 4.0 License (http://www.creativecommons.org/licenses/by-nc/4.0/) which permits non-commercial use, reproduction and distribution of the work without further permission provided the original work is attributed as specified on the SAGE and Open Access pages (https://us.sagepub.com/en-us/nam/open-access-at-sage)."
- Why typical: 88-year-old frail (CFS 7) man with Alzheimer's disease and 2 years of post-stroke 嚥下障害 / dysphagia, acute dyspnea, fever and productive cough after dinner, food residue suctioned from the airway, bilateral posterior basal crackles, bibasilar dependent infiltrates with consolidation along left S10 bronchi, small effusion, WBC 12 with left shift, CRP 11.8 mg/dL, anaerobe-like organisms on sputum Gram stain, ampicillin-sulbactam then amoxicillin-clavulanate, radiographic resolution by day 10, discharge day 14. The article's angle is the diagnostic tool (home lung ultrasound), not the disease.
- Data quality: **below the data bar.** Vitals and labs at day 0 only; day-10 examination and imaging; antibiotic start explicit (day 0, at home).
- Caveats: no serial labs; pleural effusion at day 10 discordant between ultrasound (gone) and CT (decreased); no culture results.

## 4. Viral pneumonia / ウイルス性肺炎（COVID-19肺炎）

- Title: The First Case of 2019 Novel Coronavirus Pneumonia Imported into Korea from Wuhan, China: Implication for Infection Prevention and Control Measures
- Authors: Kim JY, Choe PG, Oh Y, Oh KJ, Kim J, Park SJ, Park JH, Na HK, Oh MD
- Journal: Journal of Korean Medical Science 2020; 35(5): e61. doi:10.3346/jkms.2020.35.e61
- PMCID PMC7008073 / PMID 32030925 / https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7008073/
- License: "This is an Open Access article distributed under the terms of the Creative Commons Attribution Non-Commercial License (https://creativecommons.org/licenses/by-nc/4.0/) which permits unrestricted non-commercial use, distribution, and reproduction in any medium, provided the original work is properly cited."
- Why typical: 35-year-old obese woman from Wuhan; fever, chills, myalgia, sore throat; bilateral subpleural multifocal GGO on HRCT at illness day 4 with a still-clear chest X-ray; WBC falling 5,600 → ~3,100/mm3, platelets falling to 126, LDH rising to 561, mild transaminase rise; SpO2 ~91 % needing 3 then 6 L/min O2; fever 10 days; improvement from illness day 14. Classic early COVID-19 pneumonia.
- Data quality: daily Table 1 for 11 days (WBC, Hb, platelets, creatinine, albumin, AST, ALT; LDH from day 3). Temperature 3 points. Antiviral start explicit (lopinavir/ritonavir, day 2).
- Caveats: no CRP, procalcitonin or lymphocyte count (lymphopenia cannot be checked); platelet unit printed wrongly; CXR side and date discrepancies between text and figure caption; symptoms "during admission" have no day; discharge not reported; the antiviral used is now known to be ineffective (recorded because the doctors gave it).

---

## Alternates (usable data, not chosen)

- PMC11668538 (Cureus 2024; Fujii A et al., "Legionnaires' Disease Presenting With Acute Kidney Injury: Successful Treatment With Antibiotics"; CC BY 4.0) — レジオネラ肺炎 / Legionella pneumonia with serial table (WBC, CRP, creatinine, Na, AST/ALT, LDH, CK at 6 time points to day 80; levofloxacin + ceftriaxone on admission). Not chosen: the paper is about severe 急性腎障害 / acute kidney injury (creatinine 7.6 mg/dL, renal biopsy with acute tubular necrosis), which the authors call rare. Table rows for sodium and potassium are swapped.
- PMC7025910 (J Korean Med Sci 2020; Lim J et al., index patient of tertiary transmission, CC BY-NC) — COVID-19肺炎 / COVID-19 pneumonia with 8-point table (WBC, differential, CRP 0.43 → 11.2 mg/dL, procalcitonin 0.06, ESR, D-dimer, creatinine, LDH), lopinavir/ritonavir on hospital day 8. Not chosen: mild, no lymphopenia, small RUL consolidation, temperature/SpO2 only in a figure; PMC7008073 has the more textbook viral physiology (leukopenia, hypoxemia, bilateral GGO).
- PMC5044926 (Medicine 2016; two children with macrolide-resistant Mycoplasma, CC BY) — case 2 (12-year-old boy): typical mild マイコプラズマ肺炎 / Mycoplasma pneumonia with serial WBC/CRP/lymphocyte table (image only: Jun 22–Jul 3). Not chosen: admission date and azithromycin start date are not stated (must be inferred), labs partly at another hospital, pediatric, paper is about whole-genome sequencing of resistant isolates.

## Rejected candidates (full text read)

Typical bacterial CAP (市中肺炎):
- PMC5494078 — urgent-care teaching case of pneumococcal-type lobar pneumonia; single visit, no serial data.
- PMC10788092 — pneumococcal septic shock in an asplenic patient (rash, refractory shock, DIC; chest X-ray initially normal); atypical host.
- PMC11637642 — CAP found on FDG-PET for suspected perimyocarditis; one lab time point.
- PMC12766299 — circadian-rhythm vital-sign detection of lobar pneumonia + heart failure in a bedridden 88-year-old; no usable pneumonia labs.
- PMC5671648 — classic bacteremic pneumococcal lobar pneumonia (35F) but no serial labs; paper is about serotype-specific antibody defect.
- PMC5721301 — pneumococcal pneumonia triggering atrial fibrillation, death on day 3; atypical course, no serial labs.
- PMC12771669 — pneumococcal + Klebsiella variicola co-bacteremia in host with MAC disease; one time point.
- PMC9807380 — "All that coughs is not COVID": turned out Legionnaires' disease in HIV patient; two time points.

Atypical pneumonia (非定型肺炎):
- PMC12363540 — 4 adult Mycoplasma cases, steroid-treated, one lab set each.
- PMC6456001 — adult Mycoplasma with reversible bronchiectasis; one lab set.
- PMC3535199 — two pediatric macrolide-resistant Mycoplasma cases; one lab set.
- PMC12118242 — pediatric Mycoplasma follow-up series (bronchiolitis obliterans, asthma); no labs.
- PMC5689399 — review ("Mycoplasma pneumoniae infection: basics"), no case.
- PMC5742429 — macrolide-refractory Mycoplasma in twin pregnancy; one lab set.
- PMC13203136 — severe Mycoplasma (ARDS-like) in 18-year-old; narrative only, severe.
- PMC6815902 — Legionella after flood recovery work; intubation, hemodiafiltration, 53-day stay; data in figure only.
- PMC5133757 — Legionella case series (Niagara); aggregate data.
- PMC13264779 — Legionella case series, septic shock/ARDS, no serial data.
- PMC11162253 — Legionella with 10-day fever, one lab set.
- PMC9171840 — Legionella with rhabdomyolysis and AKI; admission/discharge values only, rhabdomyolysis focus.
- PMC10286438 — Legionella rhabdomyolysis (CK > 25,000), polysubstance use.
- PMC9428367 — Legionella-negative antigen pneumonia with colon mass; diagnostic trap.
- PMC4821156 — Legionella hypophosphatemia, two cases; course in figures only.
- PMC5985351 — Legionella in decontamination worker, fatal by day 5; one lab set.

Aspiration pneumonia (誤嚥性肺炎):
- PMC6942721 — severe aspiration pneumonia in nursing-home patient; treatment failure, MDR Pseudomonas, figure-only data.
- PMC8349091 — Mendelson's syndrome after putamen hemorrhage; figure-only course; chemical pneumonitis component.
- PMC4403770 — PSP patients, recurrent pneumonia prevention with Kampo; no episode data.
- PMC9082737 — transdermal scopolamine series; CT only.
- PMC8132824 — Kampo for recurrent aspiration in hypoxic encephalopathy; no episode data.
- PMC7184071 — Intern Med image ("monoclonal growth of S. pneumoniae"); no data.
- PMC6109717 — recurrent aspiration from silent dysphagia; no episode data.
- PMC6132133 — aspiration during tube feeding with lobar atelectasis; nutrition focus, one lab set.
- PMC13361495 — anaerobic lung infection detection blind spots (mNGS), cavitation, fungal coinfection.
- PMC13464783 — parenteral-nutrition case series; aspiration pneumonia case has admission labs only, trends in figures.
- PMC12476900 — recurrent pneumonia from GERD after gastrectomy; no dysphagia, one lab set.
- PMC12296948 — recurrent aspiration after pontine stroke with hyperosmolar hyperglycemic state; no episode data.
- PMC12982160 — aspiration pneumonia after lumbar intradiscal procedure; procedure-related, atypical setting.
- PMC11697952 — status epilepticus aggravated by ampicillin-sulbactam; drug-toxicity focus.

Viral pneumonia (ウイルス性肺炎):
- PMC7127252 — first COVID-19 pneumonia in Taiwan; Elsevier COVID-19 resource-centre license (not CC), data in figure.
- PMC9650955 — severe COVID-19 treated with remdesivir; no serial data.
- PMC7729286 — two COVID-19 pneumonia cases; admission/discharge only.

## Rejected by title/abstract only (not opened; reason)

- Pneumococcal: Austrian syndrome, necrotizing pneumonia, lung abscess, pericarditis, HUS, myocarditis, mycotic aneurysm, epididymitis, myeloma, HIV/body-packer, MAC/Nocardia coinfection, COVID coinfection — complications or atypical hosts.
- Mycoplasma: encephalitis, SJS/MIRM, thrombosis/embolism, cold agglutinin hemolysis, myocarditis, pancreatitis, hepatitis, plastic bronchitis, fulminant/ARDS, macrolide-refractory, coinfection reports — complication-focused.
- Legionella: rhabdomyolysis, Fanconi syndrome, ECMO, cavitary/transplant, pregnancy, newborn, VEXAS, neurological complications, non-pneumophila species — complication-focused or zebra.
- Aspiration: achalasia, Plummer-Vinson, goitre, foreign body, SMA syndrome, myasthenia, hiccups, bronchoesophageal fistula, rare bacteremia (Sarcina, Clostridium ramosum, Rothia), veterinary — rare cause or rare pathogen.
- Viral: COVID-19 with pneumothorax/pneumomediastinum, thrombosis, transplant, hemodialysis, pregnancy, neonates; influenza with ECMO, HLH, splenic rupture, bacterial superinfection — complications or special hosts; Elsevier COVID-19 resource-centre articles excluded for license.
