# Case structuring spec — fever / infection family (2026-10-19)

Written for the case-collection agents. Everything here is engineering; the only medical input the agents get is the list of target diseases (English / 日本語). Agents MUST NOT read `stories/` (any file), `distillations/`, `research/liver_slice/`, `research/blind_vs_llm/`, `docs/`, or `research_notes/`. They MAY read `vocab/core_vocab.json`, `engine/schema.py` (for `KNOWN_ACTIONS`), and this file.

## 1. Sources

- Real, open-access case reports or case series only. Prefer Europe PMC (`https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=...&format=json&resultType=lite&pageSize=50` to search, `https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML` for full text). PubMed Central is also fine.
- Record PMCID, PMID, URL, and the license sentence quoted from the article. Skip articles without a CC license statement.
- No synthetic or textbook vignettes. No MedQA-style cases.

## 2. Selection: typical, not rare

These diseases are common and dangerous; the generator must first work on their ordinary presentations. Case reports naturally over-represent oddities, so filter hard:

- Accept a case when its course, labs and imaging are what a textbook describes for that disease, or the authors themselves call it typical / classic / representative, or it is a teaching case / "lessons from" case / part of a series. Common complications (bacteremia, mild AKI, pleural effusion, sepsis) are fine.
- Reject "unusual presentation", "rare pathogen", "first reported", "mimicking X", "in a patient with <rare condition>", zebra pathogens, and cases whose main point is a diagnostic trap. If the only cases available are atypical, say so in SOURCES and pick the least atypical.
- Data bar: day-level timing, at least 3 time points for at least two of {body temperature, white blood cell count, C-reactive protein, procalcitonin, lactate, creatinine, oxygen saturation}, and an explicit day for antibiotics start (or drainage / ERCP / surgery). Tables are best; narrative numbers with a stated day are fine; figures-only numbers are not usable unless the exact values are printed.
- Target length of follow-up: at least 3–5 days after the relieving action, ideally to discharge.

## 3. Day convention

- `day 0` = presentation (arrival at the hospital or clinic where the described workup started). Earlier events are negative days.
- Record `symptom_onset_day` (negative number, e.g. -3 for "three days of fever") at top level, with the quote.
- If the article gives only "hospital day N", day = N − 1. If a day is inferred (e.g. "the next week"), set `"day_approximate": true` on that record and explain in `quality_warnings`.

## 4. File format (`research/infection_family/cases/<CASE_ID>.json`)

`CASE_ID` = `<DISEASE>_<QUALIFIER>_<PMCID>` in upper snake case, e.g. `PNEUMONIA_BACTERIAL_CAP_PMC1234567`.

```json
{
  "case_id": "...",
  "source_pmcid": "PMC...", "source_pmid": "...", "source_url": "...",
  "license": "<license sentence quoted from the article>",
  "paper_diagnosis_en": "...", "paper_diagnosis_ja": "...",
  "target_disease_en": "...", "target_disease_ja": "...",
  "typicality": "why this case counts as a typical presentation (2–3 sentences)",
  "demographics": {"age": 67, "sex": "F"},
  "day_convention": "...",
  "symptom_onset_day": -3,
  "snapshot_day": 0,
  "lab_trajectories": [
    {"axis_id": "c_reactive_protein", "unit": "mg/dL",
     "observations": [{"day": 0, "value": 18.2, "source_text_value": "Table 1: CRP 18.2 mg/dL on admission", "day_approximate": false}]}
  ],
  "observations": [
    {"axis_id": "body_temperature", "value": 39.4, "unit": "C", "day": 0, "source_text_value": "..."},
    {"axis_id": "cough", "value": 1, "day": 0, "source_text_value": "..."},
    {"axis_id": "purulent_sputum", "value": 1, "day": 0, "source_text_value": "..."},
    {"axis_id": "neck_stiffness", "value": 0, "day": 0, "source_text_value": "no meningeal signs"}
  ],
  "imaging": [
    {"axis_id": "pulmonary_consolidation", "value": 1, "day": 0, "source_text_value": "Chest X-ray: right lower lobe consolidation"},
    {"axis_id": "pleural_effusion", "value": 0, "day": 0, "source_text_value": "no effusion"}
  ],
  "exposures": [],
  "actions": [
    {"action_id": "start_antibiotics", "day": 0, "source_text_value": "ceftriaxone 2 g IV started on admission"}
  ],
  "confirmatory_evidence": {
    "use_in_ranking": false,
    "items": [{"what": "blood culture", "day": 2, "result": "Streptococcus pneumoniae", "source_text_value": "..."}]
  },
  "treatment_and_outcome": {"use_in_ranking": false, "source_text_value": "..."},
  "quality_warnings": ["..."]
}
```

Rules:

- `axis_id` must be an id from `vocab/core_vocab.json` (`items[].id`) whenever one fits; the engine only scores vocabulary items. If no item fits, keep the finding with a descriptive snake_case `axis_id` (it is preserved as "outside the vocabulary", not scored) — never force a finding into a wrong item.
- Binary items: `value` 1 / 0 (or "present" / "absent"). Negative findings that the article states explicitly (no neck stiffness, no effusion, no biliary dilation) are valuable: record them as 0.
- **Key negatives are mandatory (added 2026-10-19).** Whenever the history or physical examination states that one of these is absent, in any wording ("no rash", "skin intact", "no meningeal signs", "no murmur", "denied urinary symptoms", "abdomen soft, non-tender", "lungs clear"), you MUST record the matching vocabulary item as 0 on that day: `skin_soft_tissue_infection_signs`, `neck_stiffness`, `altered_mental_status`, `cardiac_murmur`, `dysuria`, `flank_pain`, `cva_tenderness`, `right_upper_quadrant_pain`, `right_upper_quadrant_tenderness`, `jaundice`, `cough`, `purulent_sputum`, `dyspnea`, `crackles`, `headache`, `diarrhea`. A normal system in a "review of systems" or examination sentence counts as an explicit negative for the items of that system. Do not infer absence from silence: if the article simply does not mention the skin, record nothing. These negatives are what stops a broad story from claiming a case it does not fit, so missing them is a structuring error, not a style choice.
- Continuous items: numeric `value` with the article's `unit`; keep the original unit (the engine converts the units it knows; if the unit is unusual, say so in `quality_warnings`). If only a qualitative statement exists ("leukocytosis", "elevated CRP"), record `"value": "elevated"` and the quote; do not invent numbers.
- Vitals, symptoms, physical signs, bedside tests, labs and imaging at presentation and during the course go in `lab_trajectories` (serial numeric labs), `observations` (everything else, one record per finding per day), `imaging` (one record per imaging finding per day, positive and negative).
- Culture species, PCR, serology, antigen tests that confirm the diagnosis, pathology, and the response to treatment go in `confirmatory_evidence` / `treatment_and_outcome` (not scored). Gram stain, urine dipstick, CSF cell counts, procalcitonin at presentation are ordinary findings and ARE scored (use their vocabulary ids).
- `actions[].action_id` must be one of `KNOWN_ACTIONS` in `engine/schema.py` (`start_antibiotics`, `start_betalactam_antibiotics`, `start_atypical_coverage`, `start_anti_pneumocystis_therapy`, `source_control_drainage`, `ercp_biliary_drainage`, `cholecystectomy_or_gallbladder_drainage`, `urinary_obstruction_relief`, `start_antivirals`, `valve_surgery`, `stop_suspected_drug`). Record every one that happened, with its day.
- Antibiotics: record what the doctors did, not what turned out to work. When the article names the agent, use the class id: `start_betalactam_antibiotics` (penicillins, cephalosporins, carbapenems), `start_atypical_coverage` (macrolide / tetracycline / fluoroquinolone), `start_anti_pneumocystis_therapy` (sulfamethoxazole-trimethoprim). Use plain `start_antibiotics` only when the article does not name the class. A switch of agents is a second action record on its own day (e.g. ceftriaxone day 0 = `start_betalactam_antibiotics`; azithromycin added day 3 = `start_atypical_coverage`). Put the agent name and dose in `source_text_value`.
- `exposures` = drugs/toxins relevant as a driver (usually empty for infections; fill it if the article blames a drug).
- Keep `source_text_value` quotes short but verbatim. Do not alter evidence to make the case look cleaner.

## 5. SOURCES file

Each agent writes `research/infection_family/SOURCES_<group>.md`: for each accepted case — title, authors, journal/year, PMCID/PMID/URL, license quote, why it is typical, data quality, caveats. Then a rejected-candidates list (one line each, with the reason) so searches are not repeated.

## 6. Report back

Final chat report: one line per case (CASE_ID, disease en/ja, number of lab time points, relieving action day, main caveat), and the list of findings you could not map to the vocabulary (axis_id you used + what it was). Use English and Japanese for all medical names; never Chinese.
