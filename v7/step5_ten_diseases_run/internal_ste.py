# 内部参考（不当成败、不回灌）：照第四步同一个逐例函数 _run_v7_on_case，因果截止口径，只算 V7 这一路
import json, sys
from pathlib import Path
from v7.evaluate_step3_pilot import _run_v7_on_case, _mean_or_none, load_case_entries, DEFAULT_PILOT_MANIFEST
from v7.block_io import load_v7_system, verify_v7_blocks_manifest
from v7.engine_inference import CoarseScreener
from v6.schema import load_v6_vocab

out = Path(sys.argv[1]); exp = sys.argv[2]
bd = Path("v7/blocks")
ok, msgs, sha = verify_v7_blocks_manifest(bd)
assert ok and sha == exp, (ok, msgs, sha)
vocab = load_v6_vocab(); sys_ = load_v7_system(bd); scr = CoarseScreener.build(sys_, vocab)
rows = [_run_v7_on_case(e, sys_, scr, vocab, condition="full_deck", reveal_future_actions=False) for e in load_case_entries(manifest_path=DEFAULT_PILOT_MANIFEST)]
ste = lambda r: (r["traj_bathtub_open"] or {}).get("ste_mean_item_weighted") if r["traj_bathtub_open"] else None
for r in rows:
    print(r["case_id"], r["true_leaf"], "in_deck" if r["included_in_primary_ste"] else "OOD", r["top_disease"], r["verdict"], f"p_unk={r['p_unknown']}", "STE=", ste(r))
summary = {"bundle_sha256": sha, "primary_ste_bathtub_mean": _mean_or_none([ste(r) for r in rows if r["included_in_primary_ste"]]),
           "n_in_deck": sum(r["included_in_primary_ste"] for r in rows), "rows": rows}
out.write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print("PRIMARY_STE_BATHTUB_MEAN", summary["primary_ste_bathtub_mean"], "n", summary["n_in_deck"])
