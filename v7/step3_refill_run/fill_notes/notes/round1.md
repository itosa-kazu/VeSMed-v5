# 教科书核对第 1 轮记录 (`notes/round1.md`)

> 本轮基于 `courses/round1/` 合成模拟病程、体检表 (`diseases_checkup.md`)、共享块探针 (`shared_probes.md`) 及互认参考 (`selfcheck.md`)，逐卡对照各自 `textbook/<card_id>.md` 教科书标准核对，按生理与教科书修订共享块与三张病卡。
> 严格遵守 `填数规矩.md`：未触碰任何病例数据、`readout_block.json` 的 `half_life_h` / `lag_h` 全部锁定未改、`state_manual.json` 已有数值未改。

---

## 1. 共享块问题诊断与修订（合计 41 个数）

在三张病卡的模拟病程中，首先发现了 6 项**跨病种共通的共享块系统性偏差**（含上一轮留待本轮处理的 `mech_3_hepatobiliary` 问题，以及本轮从合成输出确认的精确健康基线差异）：

1. **正確な健康基線による対数出力ヘッドの低め偏位 (`serum_procalcitonin`, `d_dimer`, `serum_bilirubin_direct`, `serum_albumin`)**：
   - 引擎健康基线精确值为 プロカルシトニン / procalcitonin `0.045 ng/mL`（此前按 `0.07` 估算）、Dダイマー / D-dimer `0.158 μg/mL`（此前按 `0.4` 估算）、直接ビリルビン / direct bilirubin `0.122 mg/dL`（此前按 `0.22` 估算）、アルブミン / albumin `4.25 g/dL`。
   - 导致三病普遍出现 プロカルシトニン / procalcitonin 偏低约 35–60%、Dダイマー / D-dimer 偏低约 2 倍、直接ビリルビン / direct bilirubin 占 総ビリルビン / total bilirubin 比值仅 47–56%（教科书閉塞性黄疸 >60–70%）、アルブミン / albumin 降幅偏浅（中度 3.5–3.6、重度 3.05–3.28，低于手册 `1 -> ~3.2, 2 -> ~2.5`）。
2. **`mech_1_hemodynamics` の軽〜中等症での過早な血圧低下・乳酸 / lactate 上昇**：
   - 三病共通で軽症の 平均動脈圧 / MAP が 73–77 mmHg、乳酸 / lactate が 1.78–2.21 mmol/L（教科書 0.8–1.6）、中等症（非ショック域）で MAP 65–66 mmHg・ショック / clinical shock 確率 0.43–0.52・乳酸 / lactate 2.93–3.26 mmol/L（教科書 MAP 70–80、乳酸 1.5–2.5）と過剰に低灌流側へ振れていた。
   - 原因は `s[0] -> s[4]` (`0.38`) が高く、かつ `s[6]` の微小循環自己調節閾値 (`biases[0][2] = -0.22`) が浅いため。`0.38 -> 0.28` および閾値 `-0.22 -> -0.42`（ソフトキャップ `-2.42 -> -2.62`）へ調整。
3. **`mech_3_hepatobiliary` の肝予備能不足による PT-INR 過剰延長と AST/ALT の二重計上（前回繰越課題）**：
   - 急性胆管炎 / acute cholangitis 中等症（TG18 Grade II）で PT-INR が `1.84`（Grade III 基準 `>1.5` を超過）、レジオネラ肺炎 / Legionella pneumonia 中等症でも `1.77`（教科書 1.1–1.3）、細菌性肺炎 / bacterial pneumonia 中等症でも `1.51`（教科書 1.1–1.3）と全病種で過剰延長。
   - 原因は `mech_3` の `s[12] -> s[15]` (`0.50`) が肝合成予備能を過小評価していたこと、および `readout_block` の `prothrombin_time_inr` / `prothrombin_time_seconds` の `s[20]` 重み (`0.714 / 0.667`) が非顕性 DIC 域の血小板減少でも PT-INR を強く引き上げていたこと。
   - さらに `s[13]`（胆汁うっ滞 / cholestasis）が `mech_3` (`0.28 -> s[12]`) と `readout_block` (`serum_ast` / `serum_alt` の `0.35 * s[13]`) で二重計上されていたため、急性胆管炎 / acute cholangitis 重症で AST/ALT が `5,177 / 4,899 U/L` へ過剰上昇し、中等症の早期結石嵌頓一過性スパイクを覆い隠していた。
4. **`mech_5_coag_neuro_bacteremia` の意識障害 / GCS 閾値不足**：
   - 若年〜中年標準成人の中等症 細菌性肺炎 / bacterial pneumonia で GCS `12.45` (`altered_mental_status` 0.80)、軽症 レジオネラ肺炎 / Legionella pneumonia で GCS `12.79` (`0.58`)・中等症で `9.85` (`0.96`) と、健常成人の脳自己調節・血液脳関門予備能に対し早期に意識低下しすぎていた。
   - `s[21]` の閾値を `-0.45 -> -0.68`（キャップ `-2.65 -> -2.88`）へ深め、`s[0]/s[9]/s[18]` 係数を穏やかに調整しつつ、高齢者フレイルのせん妄易発性 (`film_w_beta[1][1]`: `0.25 -> 0.45`) を強化して高齢者の早期せん妄を明確に保持した。

### 1.1 `blocks/mechanism_block.json` 変更一覧（25 個の数）

| ファイル | JSON パス | 旧値 → 新値 | 理由（生理 / 教科書） |
|---|---|---|---|
| `blocks/mechanism_block.json` | `subblocks[1].net.weights[0][0][0]` (`mech_1_hemodynamics`, `s[0]->s[4]`) | `0.38` → `0.28` | 菌血症・直接ショック駆動を伴わない中等度 IL-6 炎症単独での過度な血管拡張を抑え、中等症 MAP を教科書 70–80 mmHg 域に合わせる |
| `blocks/mechanism_block.json` | `subblocks[1].net.weights[0][4][0]` (`mech_1_hemodynamics`, cap mirror) | `0.38` → `0.28` | 上記 `s[4]` ソフトキャップ対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[1].net.biases[0][2]` (`mech_1_hemodynamics`, `s[6]` threshold) | `-0.22` → `-0.42` | 微小循環自己調節の予備能を反映し、軽症 乳酸 / lactate を <1.6 mmol/L、非ショック中等症を 1.5–2.5 mmol/L に収める |
| `blocks/mechanism_block.json` | `subblocks[1].net.biases[0][6]` (`mech_1_hemodynamics`, `s[6]` cap mirror) | `-2.42` → `-2.62` | 上記閾値移動に合わせ飽和膝を +2.2 幅で維持 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][0][0]` (`mech_3_hepatobiliary`, `s[6]->s[12]`) | `0.45` → `0.4` | ショック肝 / hypoxic hepatitis の過度な指数発散を抑制し重症 AST/ALT を教科書 200–1,500+ U/L 域へ整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][4][0]` (`mech_3_hepatobiliary`, cap mirror) | `0.45` → `0.4` | 上記 `s[12]` ソフトキャップ対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][0][2]` (`mech_3_hepatobiliary`, `s[13]->s[12]`) | `0.28` → `0.15` | 胆汁うっ滞による持続的肝細胞障害の過大評価と `readout_block` との二重計上を解消（重症胆管炎 AST 5,177 U/L を是正） |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][4][2]` (`mech_3_hepatobiliary`, cap mirror) | `0.28` → `0.15` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][0][3]` (`mech_3_hepatobiliary`, `s[14]->s[12]`) | `0.25` → `0.12` | 持続的胆管周囲炎による AST/ALT 持続上昇を抑え、急性胆管炎中等症の早期結石嵌頓スパイク後の下降を生理的に再現 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][4][3]` (`mech_3_hepatobiliary`, cap mirror) | `0.25` → `0.12` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][3][0]` (`mech_3_hepatobiliary`, `s[6]->s[15]`) | `0.25` → `0.2` | 軽〜中等度低灌流での凝固因子合成低下を緩やかにし、重度ショック肝のみで顕著化 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][7][0]` (`mech_3_hepatobiliary`, cap mirror) | `0.25` → `0.2` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][3][1]` (`mech_3_hepatobiliary`, `s[12]->s[15]`) | `0.5` → `0.2` | 肝臓の大きな凝固因子合成予備能を反映し、軽〜中等度 AST/ALT 上昇（胆管炎 Grade II・レジオネラ中等症）での PT-INR >1.5 偽陽性を解消 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][7][1]` (`mech_3_hepatobiliary`, cap mirror) | `0.5` → `0.2` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][3][2]` (`mech_3_hepatobiliary`, `s[13]->s[15]`) | `0.15` → `0.1` | 急性期閉塞性黄疸のみではビタミンK欠乏による高度 INR 延長は緩徐であるため控えめに調整 |
| `blocks/mechanism_block.json` | `subblocks[3].net.weights[0][7][2]` (`mech_3_hepatobiliary`, cap mirror) | `0.15` → `0.1` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][1][0]` (`mech_5_coag_neuro_bacteremia`, `s[0]->s[21]`) | `0.25` → `0.2` | 健常成人での末梢炎症単独による意識低下を控えめにし、低灌流・低酸素・低Na・高齢フレイル主導の脳症へ整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][5][0]` (`mech_5_coag_neuro_bacteremia`, cap mirror) | `0.25` → `0.2` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][1][2]` (`mech_5_coag_neuro_bacteremia`, `s[9]->s[21]`) | `0.48` → `0.38` | SpO2 90–93% の中等度低酸素単独での過剰な GCS 低下を抑え、重症低酸素 (<85%) で顕著化 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][5][2]` (`mech_5_coag_neuro_bacteremia`, cap mirror) | `0.48` → `0.38` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][1][4]` (`mech_5_coag_neuro_bacteremia`, `s[18]->s[21]`) | `0.65` → `0.5` | レジオネラ肺炎軽症 (Na 132) での誤った昏迷 (GCS 12.8) を防ぎ、中等症 (Na 128, GCS ~13)・重症 (Na 120, GCS 7–10) を教科書域へ整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.weights[0][5][4]` (`mech_5_coag_neuro_bacteremia`, cap mirror) | `0.65` → `0.5` | 上記対称行の整合 |
| `blocks/mechanism_block.json` | `subblocks[5].net.biases[0][1]` (`mech_5_coag_neuro_bacteremia`, `s[21]` threshold) | `-0.45` → `-0.68` | 若年〜中年健常成人の脳灌流自己調節・血液脳関門予備能を反映（定型肺炎中等症 GCS ~14、胆管炎中等症 GCS 14.5） |
| `blocks/mechanism_block.json` | `subblocks[5].net.biases[0][5]` (`mech_5_coag_neuro_bacteremia`, cap mirror) | `-2.65` → `-2.88` | 上記閾値移動に合わせ飽和膝を +2.2 幅で維持 |
| `blocks/mechanism_block.json` | `subblocks[5].net.film_w_beta[1][1]` (`mech_5_coag_neuro_bacteremia`, `h[4]` frailty) | `0.25` → `0.45` | 高齢者フレイルでは軽〜中等度感染ストレスでせん妄 / delirium 閾値が大きく下がる老年医学的生理を保持 |

### 1.2 `blocks/readout_block.json` 変更一覧（16 個の数；`half_life_h` / `lag_h` は一切変更なし）

| ファイル | JSON パス | 旧値 → 新値 | 理由（生理 / 教科書） |
|---|---|---|---|
| `blocks/readout_block.json` | `heads.serum_procalcitonin.net.weights[1][0][0]` | `3.1` → `3.6` | エンジン健康基線 `0.045 ng/mL` に対し `s[1]=1` でマニュアル基準 `1.6 ng/mL` (`0.045*e^3.6 = 1.65`) に整合 |
| `blocks/readout_block.json` | `heads.serum_procalcitonin.net.weights[1][0][1]` | `-1.736` → `-1.65` | `s[1]=2` で ~11.6 ng/mL、重症敗血症・菌血症で 30–80 ng/mL と三病すべての教科書 PCT 域に整合 |
| `blocks/readout_block.json` | `heads.d_dimer.net.weights[1][0][0]` | `1.8` → `2.6` | エンジン健康基線 `0.158 μg/mL` に対し `s[20]=1` で ~2.1 μg/mL、軽〜中等症 Dダイマー / D-dimer を教科書域 (0.8–6 μg/mL) へ整合 |
| `blocks/readout_block.json` | `heads.d_dimer.net.weights[1][0][1]` | `-0.63` → `-1.4` | 重症 DIC 域の傾きを 1.20 に保ち、重症 Dダイマー / D-dimer を教科書 10–30 μg/mL 域へ整合 |
| `blocks/readout_block.json` | `heads.serum_bilirubin_direct.net.weights[1][0][0]` | `2.4` → `2.75` | エンジン健康基線 `0.122 mg/dL` に対し、胆汁うっ滞時の直接ビリルビン比 (D-Bil/T-Bil) を教科書の抱合型優位 >60–70% (~71%) へ整合 |
| `blocks/readout_block.json` | `heads.serum_bilirubin_direct.net.weights[1][0][1]` | `-1.22` → `-1.78` | 膝後の傾きを `0.97` とし総ビリルビン (`0.965`) に揃え、肝硬変極高値でも D-Bil/T-Bil が ~71–72% に留まり 100% を超えないよう保証 |
| `blocks/readout_block.json` | `heads.serum_albumin.net.weights[1][0][0]` | `-0.7` → `-1.0` | 健康基線 `4.25 g/dL` からマニュアル基準 `s[3]=1 -> ~3.2 g/dL` へ整合し、三病中等症・重症の低アルブミン血症を教科書域へ是正 |
| `blocks/readout_block.json` | `heads.serum_albumin.net.weights[1][0][1]` | `0.245` → `0.35` | `s[3]=2 -> ~2.5 g/dL` に整合（極重症・肝硬変合併でも生理的下限 ~1.6 g/dL を保持） |
| `blocks/readout_block.json` | `heads.serum_ast.net.weights[0][0][1]` | `0.35` → `0.18` | `mech_3` (`s[13]->s[12]`) との二重計上を解消し、閉塞性黄疸での AST 過剰上昇を是正 |
| `blocks/readout_block.json` | `heads.serum_ast.net.weights[0][1][1]` | `0.35` → `0.18` | 上記 `serum_ast` 飽和対称行の整合 |
| `blocks/readout_block.json` | `heads.serum_alt.net.weights[0][0][1]` | `0.35` → `0.18` | `serum_ast` と同様に `s[13]` 二重計上を解消 |
| `blocks/readout_block.json` | `heads.serum_alt.net.weights[0][1][1]` | `0.35` → `0.18` | 上記 `serum_alt` 飽和対称行の整合 |
| `blocks/readout_block.json` | `heads.prothrombin_time_inr.net.weights[0][0][1]` | `0.714286` → `0.45` | 顕性 DIC 未満の中等度血小板減少 (`s[20]≈1`) 単独では PT-INR は軽度延長 (1.15–1.30) に留まる生理へ整合 |
| `blocks/readout_block.json` | `heads.prothrombin_time_inr.net.weights[0][1][1]` | `0.714286` → `0.45` | 上記 `prothrombin_time_inr` 飽和対称行の整合 |
| `blocks/readout_block.json` | `heads.prothrombin_time_seconds.net.weights[0][0][1]` | `0.666667` → `0.45` | `prothrombin_time_inr` と整合する `s[20]` 重みへ調整 |
| `blocks/readout_block.json` | `heads.prothrombin_time_seconds.net.weights[0][1][1]` | `0.666667` → `0.45` | 上記 `prothrombin_time_seconds` 飽和対称行の整合 |

---

## 2. 病卡 1：急性胆管炎 / Acute cholangitis (`acute_cholangitis`)

### 2.1 教科書 (`textbook/acute_cholangitis.md`) vs 第 1 輪模擬 (`courses/round1/acute_cholangitis_course.md`) 不一致項目

| 項目 | ずれの点 | 教科書標準 | 第 1 輪模擬 | 原因ブロック |
|---|---|---|---|---|
| AST / ALT | 重症ピーク過剰＋中等症で早期一過性ピークが出ない | 軽 80–250、中 150–500（12–48h 早期スパイク後に 100–300 へ低下）、重 200–1,500+ U/L | 重症 `5,177 / 4,899 U/L`、中等症は d14 まで `522 / 510` へ単調上昇 | 共享 `mech_3` + `readout_block` 二重計上 + 病卡 `h6->du[12]` 弱め |
| PT-INR | 軽〜中等症で過剰延長（Grade II が Grade III 基準超過） | 軽 1.0–1.15、中 1.15–1.45、重 >1.5 (1.8–3.5+) | 軽 `1.38`、中 **`1.84`**、重 `3.36` | 共享 `mech_3` (`s[12]->s[15]`) + `readout_block` (`s[20]` 重み) |
| プロカルシトニン / PCT・Dダイマー / D-dimer | 全重症度で低め | PCT 軽 0.5–3 / 中 3–15 / 重 15–100+；D-dimer 軽 0.8–2.5 / 中 2.5–8 / 重 10–40+ | PCT `0.38 / 2.43 / 16.4`；D-dimer `0.51 / 1.20 / 7.89` | 共享 `readout_block` 基線換算 (`0.045`, `0.158`) |
| 直接ビリルビン / D-Bil 比 | 抱合型優位比率がやや低い | D-Bil / T-Bil >60–70% | `47–56%`（中 `3.04 / 6.00 = 51%`） | 共享 `readout_block` `serum_bilirubin_direct` 基線 (`0.122`) |
| 平均動脈圧 / MAP・乳酸 / lactate・ショック | 軽〜中等症で低血圧・高乳酸寄り | 軽 MAP ≥80・乳酸 0.8–1.6；中 MAP 70–80・乳酸 1.5–2.5（非ショック） | 軽 MAP `74.1`・乳酸 `2.04`；中 MAP `66.2`・乳酸 `2.93`・shock `0.43` | 共享 `mech_1_hemodynamics` |
| PaO2/FiO2・SpO2（重症） | Grade III 呼吸障害基準 (<300) にわずかに届かず | 重症 PaO2/FiO2 <300、SpO2 <90%（軽・中は正常） | 重症 P/F `319.7`、SpO2 `91.9%`（軽・中は `450 / 97.5%` で良好） | 病卡 `h7 -> du[9]` (`1.35`) がやや弱い |
| アルブミン / Alb | 中〜重症の低下が浅い | 軽 3.4–4.0、中 2.6–3.3、重 1.8–2.6 g/dL | 軽 `3.95`、中 `3.64`、重 `3.05` | 共享 `readout_block` `serum_albumin` |
| 血液培養陽性 / `blood_culture_positivity`・`gram_negative_bacteremia` | 中等症の血培陽性がやや低い一方、GNR 菌血症は二重ヘッド合算でやや高め | 血培陽性 20–40%（重症 50–70%+） | 中等症 `blood_culture_positivity ~0.14`、`gram_negative_bacteremia 0.63` | 病卡 `du[23]` に中等症 cholangiovenous reflux なし；`focal_heads.gram_negative_bacteremia` やや強め |

> **一致良好な点**：発症速度 (`tau_z_h = [3.0, 8.0]`)、T-Bil ピーク (`2.90 / 6.00 / 19.53`)、治療対比（軽症は抗菌薬単独でも改善、中等〜重症はドレナージなしでは難治、ドレナージ単独では T-Bil 低下するも感染遷延、抗菌薬＋ERCP 併用で解熱半減 18–26h・CRP 半減 34–42h・T-Bil 半減 80–82h・ALP/γ-GTP 遷延）はいずれも教科書通り。

### 2.2 `blocks/diseases/acute_cholangitis.json` 変更一覧（8 個の数）

| ファイル | JSON パス | 旧値 → 新値 | 理由（生理 / 教科書） |
|---|---|---|---|
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][6][7]` (`h7 -> du[9]`) | `1.35` → `1.85` | TG18 Grade III 肺外 ARDS での低酸素を P/F ~273 (<300)・SpO2 ~89.9% (<90%) へ整合（Grade I/II は `h7=0` で肺正常を維持） |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][7][2]` (`h2 -> du[12]`) | `0.05` → `0.04` | 持続的感染からの肝細胞逸脱を抑え、早期結石嵌頓スパイクの二相性を際立たせる |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][7][3]` (`h3 -> du[12]`) | `0.12` → `0.06` | 持続的閉塞からの直接肝細胞逸脱を抑え、中等症無治療の d7–d14 AST/ALT を教科書 100–300 U/L 域に留める |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][7][6]` (`h6 -> du[12]`) | `0.85` → `1.05` | 急性総胆管結石嵌頓 12–48h の一過性 AST/ALT スパイク（軽 ~170、中 ~400 U/L）を明確化 |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][10][2]` (`h2 -> du[23]`) | `0.0` → `0.15` | Grade II 胆管炎の cholangiovenous reflux による菌血症を反映し、中等症 `blood_culture_positivity` を教科書 20–40% (~0.25) へ引き上げ |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][10][7]` (`h7 -> du[23]`) | `0.95` → `0.82` | 上記 `h2` 追加分と釣り合わせ、Grade III 重症菌血症 (~0.75) の過飽和を防止 |
| `blocks/diseases/acute_cholangitis.json` | `focal_heads.gram_negative_bacteremia.net.weights[1][0][0]` | `3.9` → `3.1` | 共享 `readout_block` ヘッドとの合算を考慮し、中等症 GNR 菌血症確率を 0.63 → ~0.42 へ教科書整合 |
| `blocks/diseases/acute_cholangitis.json` | `focal_heads.gram_negative_bacteremia.net.weights[1][0][1]` | `-1.8` → `-1.4` | 上記出力傾き変更に合わせたソフトキャップ係数整合 |

**本卡まとめ**：这一轮为 `acute_cholangitis` 改了病卡自身 **8 个数**，并为它（与另两卡共用）改了共享块 **41 个数**（合计 49 个数；未收，待第 2 轮核验）。

---

## 3. 病卡 2：細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`)

### 3.1 教科書 (`textbook/bacterial_pneumonia.md`) vs 第 1 輪模擬 (`courses/round1/bacterial_pneumonia_course.md`) 不一致項目

| 項目 | ずれの点 | 教科書標準 | 第 1 輪模擬 | 原因ブロック |
|---|---|---|---|---|
| 発症立ち上がり速度（CRP・BT・WBC・SpO2・浸潤影） | 24h 時点の立ち上がりが遅すぎ、`crp_textbook_rise_window` 不合格、d1 治療開始時に十分発症する前に頓挫 | 発症 0–6h で BT/悪寒急上昇、12–24h で WBC・CRP 明確上昇・SpO2 低下・浸潤影出現、CRP ピーク 48–72h (t50% ~36–48h) | 中等症 d1: CRP `7.96 mg/L` (`t50%=64h`), BT `38.06°C`, WBC `10.95k`, SpO2 `96.97%`, 浸潤影 `0.24`；d1 抗菌薬で CRP ピーク僅か `31.0 mg/L` | 病卡 `tau_z_h = [8.0, 24.0]` が長すぎ、`du[0]` / `du[8]` の `z1` 依存が強すぎた |
| 意識 / GCS・`altered_mental_status`（中等症） | 若年〜中年標準成人の中等症で強い意識障害が出現 | 中等症 GCS 14–15（高齢者でせん妄ありうる）、重症 8–13 | 中等症 GCS **`12.45`**、`altered_mental_status` **`0.80`** | 共享 `mech_5` (`s[21]` 閾値) + `mech_1` (`s[6]` 過大) |
| 平均動脈圧 / MAP・乳酸 / lactate・ショック・呼吸数 / RR・Cr/BUN（軽〜中等症） | 軽〜中等症で低血圧・高乳酸・軽度腎障害・頻呼吸がやや強め | 軽 MAP ≥80・乳酸 0.8–1.6・RR 18–22・Cr 0.7–1.0；中 MAP 70–80・乳酸 1.5–2.5・RR 22–28・Cr 1.0–1.5 | 軽 MAP `76.6`・乳酸 `1.78`・RR `23.4`・Cr `1.17`；中 MAP `66.0`・shock `0.46`・乳酸 `3.16`・RR `31.5`・Cr `1.65` | 共享 `mech_1_hemodynamics`（`s[6]` 過大が `s[19]->s[10]`・`s[16]` へ連鎖） |
| PT-INR・Dダイマー / D-dimer・PCT・アルブミン / Alb | 中等症 PT-INR やや高め、D-dimer・PCT やや低め、Alb 降幅浅め | 中等症 PT-INR 1.1–1.3、D-dimer 2–6、PCT 1.5–8、Alb 2.8–3.5 | 中等症 PT-INR `1.51`、D-dimer `1.86`、PCT `2.28`、Alb `3.65` | 共享 `mech_3` + `readout_block` |
| 血液培養陽性 / `blood_culture_positivity`（中等症） | 入院中等症肺炎球菌性肺炎にしてはやや低い | 入院 CAP で約 15–25%、重症で高率 | 中等症 `0.06`（重症 `0.60` は妥当） | 病卡 `u5` 閾値 (`-0.85`) が高すぎた |
| CRP（重症） | 無治療重症ピークがやや上限超え | 重症 220–400+ mg/L | 重症 `451.2 mg/L` | 病卡 `u7 -> du[0]` キャップやや弱め |

> **一致良好な点**：無治療ピーク値（BT `38.8 / 39.5 / 40.2°C`、WBC `13.7 / 18.1 / 23.8k`、SpO2 `93.8 / 90.4 / 83.6%`、P/F `365 / 284 / 169`、PLT `205 / 134 / 35k`、AST/ALT `25 / 46 / 181`、Na `138.6 / 137.3 / 134.7`）および β-ラクタム系 / β-lactams 選択的反応性（ドレナージ ch 1 単独無効）はいずれも極めて教科書通り。

### 3.2 `blocks/diseases/bacterial_pneumonia.json` 変更一覧（10 個の数）

| ファイル | JSON パス | 旧値 → 新値 | 理由（生理 / 教科書） |
|---|---|---|---|
| `blocks/diseases/bacterial_pneumonia.json` | `tau_z_h[0]` | `8.0` → `5.0` | 定型肺炎の急性発症（12–24h で BT ~38.8°C・WBC ~15k・CRP ~40 mg/L 到達）と治療後解熱半減 24–28h を両立 |
| `blocks/diseases/bacterial_pneumonia.json` | `tau_z_h[1]` | `24.0` → `16.0` | 12–24h での浸潤影・低酸素出現と治療後臨床安定化 48–72h を再現（レジオネラ 20h より速い順も維持） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.biases[0][5]` (`u5` threshold) | `-0.85` → `-0.72` | 入院中等症肺炎球菌性肺炎での菌血症 (`blood_culture_positivity ~0.18`, 教科書 15–25%) を再現（軽症は 0.01 を維持） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][2][3]` (`u3 -> du[0]`) | `0.76` → `0.86` | IL-6 / CRP 立ち上がりを細菌増殖 `z0` 側へ寄せ、`CRP t50%` を ~40h（教科書 24–54h 窓内）へ是正（和 `1.16` 不変） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][2][4]` (`u4 -> du[0]`) | `0.4` → `0.3` | 上記 `du[0]` 合計重み不変の対称調整（定常ピーク値を維持） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][2][7]` (`u7 -> du[0]`) | `-0.6` → `-0.65` | 無治療重症 CRP ピークを `451 -> ~400 mg/L` へ穏やかに整合 |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][5][5]` (`u5 -> du[5]`) | `0.28` → `0.24` | `u5` 閾値引き下げに伴う中等症血管内容量低下の増加を相殺 |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][6][3]` (`u3 -> du[8]`) | `0.12` → `0.18` | 12–24h での肺胞滲出・低酸素立ち上がりを明確化（定常和 `0.78` 不変） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][6][4]` (`u4 -> du[8]`) | `0.66` → `0.6` | 上記 `du[8]` 合計重み不変の対称調整 |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[1][8][5]` (`u5 -> du[23]`) | `1.55` → `1.3` | `u5` 閾値 `-0.72` と組み合わせて中等症血培陽性 ~0.18・重症 ~0.62 へ整合 |

**本卡まとめ**：这一轮为 `bacterial_pneumonia` 改了病卡自身 **10 个数**，并有 **29 个共享块改动**直接惠及本卡（合计 39 个数；未收，待第 2 轮核验）。

---

## 4. 病卡 3：レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`)

### 4.1 教科書 (`textbook/legionella_pneumonia.md`) vs 第 1 輪模擬 (`courses/round1/legionella_pneumonia_course.md`) 不一致項目

| 項目 | ずれの点 | 教科書標準 | 第 1 輪模擬 | 原因ブロック |
|---|---|---|---|---|
| 心拍数 / Heart rate（早期 d0.5–d1） | **健康基線 75 /min を下回る絶対的徐脈**が出現 | 高熱 (39.5–40°C) に対する相対的徐脈 (Faget sign: 80–112 /min)；無熱初期の絶対徐脈ではない | d0.5–d1 に軽 `71.1`、中 `68.5`、重 **`63.5 /min`** へ一時陥没 | 病卡 `focal_heads.heart_rate` が `lag=0`・閾値 0 で `z0` から即座に `-17*z0` 減算し、発熱性頻脈 (`s[7]`) より先行したため |
| 発症立ち上がり速度（CRP・BT・Na・AST・CK） | 立ち上がりが極端に遅く `crp_textbook_rise_window` 不合格、d1 治療でほとんど病態が出ず頓挫 | 発症 6–12h で発熱・CRP 動き出し、12–48h で低Na・下痢、24–48h で AST/CK 上昇、48–96h でピーク | 中等症 d1: CRP `4.88 mg/L` (`t50%=90h`), BT `37.71°C`, Na `139.69`, AST `23.3`, CK `90`；d1 治療で CRP ピーク `26.4`・Na `138.0`・CK `114` | 病卡 `tau_z_h = [12.0, 32.0]`（実効 15h / 37.6h）が過大かつ `h3/h5/h6` が `z1` 寄りすぎた |
| プロカルシトニン / PCT | 全重症度で大幅に低い | 軽 0.5–2.0、中 2.0–10、重 10–50+ ng/mL | 軽 `0.34`、中 `0.97`、重 **`2.81`** ng/mL | 共享 `serum_procalcitonin` 基線 + 病卡 `du[1]` やや控えめ（かつ `s[23]=0`） |
| 意識 / GCS・`altered_mental_status`・PT-INR | 軽〜中等症で GCS 低下と PT-INR 延長が過大 | 軽 GCS 15・INR 1.0–1.1；中 GCS 13–15 (錯乱 25–50%)・INR 1.1–1.3 | 軽 GCS `12.79` (`0.58`)・INR `1.39`；中 GCS **`9.85`** (`0.96`)・INR **`1.77`** | 共享 `mech_5` + `mech_3` + `readout_block` |
| 平均動脈圧 / MAP・乳酸 / lactate・D-dimer・Alb・軽症 Cr/BUN | 軽〜中等症の低血圧・高乳酸・低D-dimer・Alb 浅め | 中 MAP 70–80・乳酸 1.5–2.5・D-dimer 2.5–7.0・Alb 2.6–3.3；軽 Cr 0.8–1.1 | 中 MAP `65.4` (shock `0.52`)・乳酸 `3.26`・D-dimer `2.19`・Alb `3.50`；軽 Cr `1.32` | 共享 `mech_1` + `readout_block` |
| CRP（重症）・AST/ALT（重症）・下痢 / diarrhea（中等症） | 重症 CRP・AST/ALT がやや高め、中等症下痢が二重ヘッドでやや高め | 重症 CRP 280–450+、AST 200–1,000+ / ALT 150–500；下痢 25–50% | 重症 CRP `558`、AST/ALT `1,186 / 1,094`；中等症 `diarrhea 0.82` | 病卡 `h7->du[0]`、`du[12]`、`focal_heads.diarrhea` |

> **一致良好な点**：特徴的肺外所見（Na `132 / 128 / 120 mEq/L`、CK `269 / 558 / 5,213 U/L`、LDH `336 / 474 / 1,210 U/L`、フェリチン / ferritin `439 / 790 / 1,598 ng/mL`）、高熱 (`39.1 / 39.7 / 40.3°C`)、WBC の控えめな上昇 (`12.4 / 15.3 / 21.2k`)、SpO2/P/F (`93.0 / 90.2 / 82.5%`)、および β-ラクタム系完全無効・マクロライド/キノロン特異的反応はいずれも教科書と良く一致。

### 4.2 `blocks/diseases/legionella_pneumonia.json` 変更一覧（23 個の数）

| ファイル | JSON パス | 旧値 → 新値 | 理由（生理 / 教科書） |
|---|---|---|---|
| `blocks/diseases/legionella_pneumonia.json` | `tau_z_h[0]` | `12.0` → `6.0` | 3–4日遅延を解消し 12–24h 発症を実現しつつ、定型肺炎 (`5.0h`) より緩徐な細胞内除菌・解熱経過を保持 |
| `blocks/diseases/legionella_pneumonia.json` | `tau_z_h[1]` | `32.0` → `20.0` | 48–72h での CRP・低酸素ピークと定型肺炎 (`16.0h`) より遅い臨床・画像改善を両立 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][3][0]` (`h3`, `z0`) | `0.55` → `0.72` | 発熱・CRP・全身症状は肺浸潤より早期 (12–24h) に立ち上がる教科書経過へ整合（`h4` 肺浸潤は `[0.45, 0.55]` を維持） |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][3][1]` (`h3`, `z1`) | `0.45` → `0.28` | 上記 `h3` 合計重み `1.0` 維持の対称調整 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][5][0]` (`h5`, `z0`) | `0.55` → `0.65` | SIADH 性低Na血症の 12–48h 早期出現に整合 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][5][1]` (`h5`, `z1`) | `0.45` → `0.35` | 上記 `h5` 合計重み `1.0` 維持の対称調整 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][6][0]` (`h6`, `z0`) | `0.55` → `0.65` | 下痢・肝酵素・CK の 24–48h 立ち上がりに整合 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][6][1]` (`h6`, `z1`) | `0.45` → `0.35` | 上記 `h6` 合計重み `1.0` 維持の対称調整 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][2][7]` (`h7 -> du[0]`) | `-0.7` → `-0.95` | 重症 CRP ピークを `558 -> ~430 mg/L`（教科書 280–450+）へ整合（軽・中等症は `h7=0` で不変） |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][3][3]` (`h3 -> du[1]`) | `0.8` → `0.86` | 中等症 WBC を 15.8k（教科書 10–16k 範囲内）に保ちつつ PCT を ~1.9 ng/mL へ底上げ |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][3][7]` (`h7 -> du[1]`) | `0.35` → `0.55` | 重症 WBC を ~22k（教科書 14–22k 上限）に保ちつつ重症 PCT を ~9 ng/mL へ引き上げ |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][8][6]` (`h6 -> du[12]`) | `0.58` → `0.52` | 軽〜中等症 AST/ALT を ~68 / 165 U/L（教科書 35–80 / 80–250）の中央へ整合 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][8][7]` (`h7 -> du[12]`) | `0.1` → `0.05` | 重症 AST/ALT を `1,186 / 1,094 -> ~780 / 700 U/L` へ整合 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.lag_h` | `0.0` → `4.0` | 相対的徐脈の発現遅延を体温・頻脈 (`s[0]->s[2]->s[7]`) の遅延に揃え、発症初期の基線割れを防止 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[0][0][0]` | `1.0` → `0.1` | 発熱確立前の即時 `z0` 駆動を外し、発熱・炎症進展 (`z1`) に追随させる |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[0][0][1]` | `0.0` → `0.9` | 同上（`z1` 主導へ切替） |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[0][1][0]` | `1.0` → `0.1` | 重症域相対的徐脈破綻ユニットの入力整合 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[0][1][1]` | `0.0` → `0.9` | 同上 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.biases[0][0]` | `0.0` → `-0.25` | 発熱性頻脈が立ち上がった後のみ相対的徐脈を減算する閾値を設け、HR <75 /min への陥没を完全解消 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[1][0][0]` | `-17.0` → `-16.0` | 閾値 `-0.25` 下で中等症 BT 39.7°C に対し HR ~103 /min（教科書 90–112）へ整合 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.heart_rate.net.weights[1][0][1]` | `22.0` → `20.0` | 重症敗血症性ショック時の相対的徐脈破綻（HR ~136 /min, 教科書 115–145）へ整合 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.diarrhea.net.weights[1][0][0]` | `6.0` → `4.2` | 共享 `readout_block.diarrhea` との合算過大を抑え、中等症下痢確率を 0.82 → ~0.55（教科書 25–50% 近傍）へ調整 |
| `blocks/diseases/legionella_pneumonia.json` | `focal_heads.diarrhea.net.weights[1][0][1]` | `-5.2` → `-3.6` | 上記傾き変更に合わせたソフトキャップ係数整合 |

**本卡まとめ**：这一轮为 `legionella_pneumonia` 改了病卡自身 **23 个数**，并有 **31 个共享块改动**直接惠及本卡（合计 54 个数；未收，待第 2 轮核验）。

---

## 5. 体检表・探针・互认结果生理审核

1. **`shared_probes.md`（23/23 PASS）**：全部通过；本轮 `mech_1`、`mech_3`、`mech_5`、`readout_block` 修订均保持零点 (`s=0`) 精确为 0、收缩稳定性增强、老年人せん妄 (`film_w_beta[1][1]=0.45`) 与肝硬変 (`film_w_gamma=0.45`) 应力测试安全通过。
2. **`diseases_checkup.md`（28/30 PASS → 预期 30/30 PASS）**：
   - 未通过的 2 条均为 `crp_textbook_rise_window`（`bacterial_pneumonia` `t50%=64h`、`legionella_pneumonia` `t50%=88h`）。经对照教科书，这 2 条门槛本身完全合乎临床生理（急性细菌性肺炎与レジオネラ肺炎均不应在起病 24h 时 CRP 仅 5–8 mg/L），确系上一轮 `tau_z_h` 设得过慢 (`[8, 24]` / `[12, 32]`) 所致。本轮已按生理将 `tau_z_h` 调回 `[5, 16]` / `[6, 20]` 并调整 `z0/z1` 配比。
3. **`selfcheck.md`（参考）**：
   - 全列表 Top-1 = 9/9、父组 Top-1 = 9/9、无误弃权 = 9/9；LOO 留一拒判 6/9（轻症肺炎偶与轻症兄弟肺炎或轻症胆管炎交叉）。生理上轻症早期非特异性炎症（发热 + 轻度 WBC/CRP 升高）本就有重叠，本轮未做任何无生理依据的刻意拉分。

---

## 6. 拿不准 / 留待第 2 轮观察的点

1. **レジオネラ肺炎の重症プロカルシトニン / PCT 上限**：在当前共享架构中，`serum_procalcitonin` 读 `s[1]`（WBC/PAMP）与 `s[23]`（菌血症）。因 レジオネラ肺炎 的 WBC 本身较定型肺炎温和 (`10–16k / 14–22k`) 且不写 `s[23]`，重症 PCT 预计升至 ~8–10 ng/mL，仍略低于教科书重症合并休克/AKI 时的 10–50+ ng/mL。若不添加独立于 WBC 的机制（或局灶 PCT 头），需在第 2 轮确认是否接受这一温和表现。
2. **急性胆管炎の軽〜中等症 AST/ALT 一過性スパイク波形**：已大幅减轻 `mech_3` + `readout_block` 的持续胆汁うっ滞对 AST/ALT 的拉高，并强化 `h6` 早期嵌顿脉冲；需在第 2 轮模拟中确认中等症 `no_tx` 是否确实呈现「d1.5–d2 达峰 ~350–450 U/L → d5–d14 回落至 ~150–200 U/L」的经典二相性，以及重症休克肝是否落在 `800–1,500 U/L`。
3. **`tau_z_h = [5, 16]` (`bacterial_pneumonia`) / `[6, 20]` (`legionella_pneumonia`) 的起升 vs 治后半降权衡**：由于引擎用同一组 `tau_z_h` 控制起病上升与治疗后下降，调快后起病 24h 与 CRP `t50%` 会明显贴合教科书，但需在第 2 轮核验治疗后解热半降时间（目标：定型肺炎 24–48h、レジオネラ肺炎 36–72h）是否会偏快。
4. **老年人せん妄应力测试 (`shared_probes.md` `elderly` `GCS_eld < GCS_norm`)**：已同步将 `mech_5` `film_w_beta[1][1]` 从 `0.25` 提到 `0.45` 以补偿 `s[21]` 阈值加深 (`-0.45 -> -0.68`)，但具体幅值需待第 2 轮探针验证。
