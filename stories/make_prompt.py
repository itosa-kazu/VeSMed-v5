"""生成"只给病名"的故事蒸馏 prompt。

用法：python stories/make_prompt.py <story_id> "<English disease name>" "<日本語病名>" [--out stories/prompts/<story_id>.md]

prompt 里唯一的医学输入是病名（英文 + 日文，两个都必须给）。其余全是工程约束：词表、schema、驱动力定义、答全卷规则、校验命令。
词表每一项同时显示英文名和日文名。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vocab.vocab import load_vocab  # noqa: E402

TEMPLATE = """# Story distillation: {disease} / {disease_ja}

You are distilling the natural history of ONE disease into a "story" JSON for a diagnostic generator.
The only medical input you receive is the disease name above (English / 日本語). Use your own clinical knowledge.
Do not read any case files, other story files, or disease distillations in the repository; do not search the web.

Write the result to `{out_json}` and nothing else. Then validate it with the command at the end and fix every error.

## What a story is

A story says how this disease makes each item of a fixed clinical vocabulary move over time.
The engine fits three per-patient blanks (severity, onset time, recovery speed) and compares stories by how well
their curves explain an observed trajectory. Diagnosis asks the story backwards; treatment simulation asks it forwards.

Every vocabulary item must be answered: either it appears in `readouts` (the disease moves it) or in `unaffected`
(the disease usually leaves it within the healthy range). Unanswered items are a validation error.

## Driver (how the disease is switched on and off)

- `exposure`: driven by an external exposure (drug, toxin). Active from exposure start + `onset_lag_days` until exposure stop + `carryover_after_stop_days`.
- `persistent_lesion`: driven by a lesion/process that persists until relieved by an action (obstruction, abscess, ongoing infection). Active from `onset_window_days` (relative to presentation; negative = before) until a relieving action.
- `self_limited`: switches on, stays on for `plateau_days`, then resolves on its own.

Actions the engine knows (use these ids only):

{actions}

Two ways an action can enter a story:
- `relieving_actions`: a list of action ids that switch the driver OFF (e.g. biliary drainage for cholangitis, debridement for necrotizing infection, effective antibiotics for a bacterial infection that antibiotics alone cure). `[]` if none.
- `partial_actions`: an object `{{"<action_id>": <fraction of the drive that REMAINS after the action>}}` for actions that only damp the disease (e.g. antibiotics in cholangitis before drainage, macrolides shortening a self-limited atypical pneumonia). 0.0 would equal full relief, 1.0 means no effect; use values in between. Omit or `{{}}` if none.
An action may appear in only one of the two.

## Timing (population ranges, every value `[low, high]`, days)

- `onset_lag_days` (exposure only) or `onset_window_days` (other drivers; e.g. `[-21, 0]` = started up to three weeks before presentation)
- `rise_days`: days from driver-on until an item reaches most of its peak (default for all items; per-item `rise_scale` multiplies it)
- `recovery_half_life_days`: days for the abnormality to halve once the driver is off (per-item `decay_scale` multiplies it)
- `carryover_after_stop_days` (exposure only), `plateau_days` (self_limited only)

Real courses vary several-fold between patients, so give WIDE ranges (the engine fits one value per patient inside your range). A range that is too narrow makes the story reject real patients; a range that is too wide only costs a little discrimination.

## Readouts (one entry per affected vocabulary item)

```json
"<item_id>": {{
  "effect": "up" | "down" | "present",
  "peak_value_range": [low, high],     // continuous items only, in the item's unit, ABSOLUTE values:
                                       //   "up" = typical peak range across affected patients; "down" = typical nadir range
  "p_present": 0.0-1.0,                // binary items only: probability the finding is present when the disease is fully active
  "fraction_affected": 0.0-1.0,        // continuous only, default 1.0: share of patients in whom this item becomes abnormal at all
  "lag_days": [low, high],             // optional, default [0,0]: delay of this item behind the driver
  "rise_scale": 1.0, "decay_scale": 1.0,  // optional multipliers of the story's rise/recovery speed for this item
  "adapt_half_life_days": [low, high], // optional: the item fades even while the driver stays on (e.g. a transient spike)
  "mechanism": "short label"           // optional, explanation only
}}
```

Rules:
- Continuous items take `up`/`down` with `peak_value_range`; binary items take `present` with `p_present`. Never mix.
- Give wide ranges when uncertain; use `fraction_affected` < 1 for items that are abnormal only in a subset. Do not skip an item because you are unsure.
- `lag_days` shifts an item's whole response in time, both when the driver turns on and when a treatment turns it off. A readout without lag starts falling the moment the driver stops, which real patients do not do. Use it for anything known to lag: acute-phase reactants (CRP, procalcitonin, ESR, fibrinogen, ferritin) peak 1–2 days after the driver changes; imaging opacities lag days; antibodies lag 1–3 weeks.
- `peak_value_range` should span the patients who get admitted with this disease, including the severe end, not only the median patient; the engine treats the range as roughly a 95% interval and rejects a story whose claimed items fall far outside it.
- Nonspecific symptoms (fever, fatigue, nausea, anorexia...) belong in `readouts` with honest probabilities when the disease commonly causes them.
- Context items (pregnancy, diabetes, immunosuppression, catheters...): `present` with `p_present` = how common that context is among patients with this disease, only if it is enriched relative to the general population; otherwise `unaffected`.
- Imaging items: `present` with the probability the finding is seen when imaging is done during active disease.
- Do not add items that are not in the vocabulary. Do not invent treatment-preference labels. Do not write disease names into item ids.
- `unaffected` = every remaining vocabulary id (a plain list). readouts + unaffected must cover all {n_items} ids exactly once.

## Output file skeleton

```json
{{
  "story_id": "{story_id}",
  "name_en": "{disease}",
  "name_ja": "{disease_ja}",
  "parent": {parent_json},
  "vocab_version": "{vocab_version}",
  "distilled_from": "disease name only; vocab/core_vocab.json {vocab_version}; {date}",
  "driver": "exposure | persistent_lesion | self_limited",
  "timing": {{ ... }},
  "relieving_actions": [ ... ],
  "partial_actions": {{ ... }},
  "readouts": {{ ... }},
  "unaffected": [ ... ]
}}
```

## Vocabulary ({vocab_version}; {n_items} items)

Columns: id | kind | unit | healthy range or healthy prevalence | English name / 日本語名

{table}

## Validate (run from the repository root; fix every error, then re-run until it prints OK)

```
python -c "from vocab.vocab import load_vocab; from engine.schema import load_story; s=load_story('{out_json}', load_vocab()); print('OK', s.story_id, 'readouts', len(s.readouts), 'unaffected', len(s.unaffected))"
```

Final report: driver chosen, number of readouts, the 10 items you consider most discriminating for this disease, and anything you were unsure about.
Name every disease, drug, and finding in the report in English and 日本語 (never in Chinese).
"""


def render(story_id: str, disease: str, disease_ja: str, out_json: str, date: str = "2026-10-18", parent: str | None = None) -> str:
    from engine.schema import KNOWN_ACTIONS  # noqa: E402

    v = load_vocab()
    actions = "\n".join(f"- `{k}`: {desc}" for k, desc in KNOWN_ACTIONS.items())
    parent_json = f'"{parent}"' if parent else "null"
    rows = []
    for cat, items in v.by_category().items():
        rows.append(f"\n### {cat}")
        for it in items:
            if it.kind == "binary":
                h = f"prev {it.healthy_prevalence}"
            else:
                h = f"{it.healthy_range[0]:g}-{it.healthy_range[1]:g}" + (f" (ULN {it.uln:g})" if it.uln is not None else "") + (f" (LLN {it.lln:g})" if it.lln is not None else "")
            parent = f" [child of {it.parent}]" if it.parent else ""
            ja = f" / {it.name_ja}" if it.name_ja else ""
            rows.append(f"- `{it.id}` | {it.kind} | {it.unit or '-'} | {h} | {it.name_en}{ja}{parent}")
    return TEMPLATE.format(disease=disease, disease_ja=disease_ja, story_id=story_id, out_json=out_json, vocab_version=v.version, n_items=len(v.items), table="\n".join(rows), date=date, actions=actions, parent_json=parent_json)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("story_id")
    ap.add_argument("disease", help="English disease name")
    ap.add_argument("disease_ja", help="日本語病名")
    ap.add_argument("--parent", default=None, help="父病名组 id（stories/tree.json 里的 key），叶子故事才给")
    ap.add_argument("--date", default="2026-10-19")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    out_md = Path(args.out) if args.out else ROOT / "stories" / "prompts" / f"{args.story_id}.md"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json = f"stories/{args.story_id}.json"
    out_md.write_text(render(args.story_id, args.disease, args.disease_ja, out_json, date=args.date, parent=args.parent), encoding="utf-8")
    print(out_md)


if __name__ == "__main__":
    main()
