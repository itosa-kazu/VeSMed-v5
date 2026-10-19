# 発熱・感染症家族 第一轮盲测（2026-10-19）

常见危重病路线的第一个家族。流程：分型 agent 只拿 7 个父病名 → 14 片叶，一叶一个 agent 只拿叶名蒸故事 →
3 个独立 agent 按 `research/infection_family/CASE_SPEC.md` 收典型病例 → `engine.eval_family` 盲测。
**下面的盲测数是在看病例结果之前定下的引擎（commit `55b5890`）与故事（`a3b8be5`）上跑出来的；从"失败分类"一节起，这 10 份病例降为校准集。**

## 名单（18 个故事 = 4 个旧肝病故事 + 14 片新叶）

| story_id | 日本語 | English | parent | driver |
|---|---|---|---|---|
| bacterial_pneumonia | 細菌性肺炎（定型肺炎） | Bacterial pneumonia (typical) | pneumonia | persistent_lesion |
| legionella_pneumonia | レジオネラ肺炎 | Legionella pneumonia | pneumonia | persistent_lesion |
| atypical_pneumonia | 非定型肺炎（マイコプラズマ・クラミドフィラ型） | Atypical pneumonia | pneumonia | self_limited |
| viral_pneumonia | ウイルス性肺炎 | Viral pneumonia (influenza, COVID-19, RSV) | pneumonia | self_limited |
| pneumocystis_pneumonia | ニューモシスチス肺炎 | Pneumocystis pneumonia | pneumonia | persistent_lesion |
| pyelonephritis_nonobstructive | 急性腎盂腎炎（非閉塞性） | Acute pyelonephritis without obstruction | pyelonephritis | persistent_lesion |
| pyelonephritis_obstructive | 閉塞性腎盂腎炎 | Obstructive pyelonephritis | pyelonephritis | persistent_lesion |
| acute_cholangitis | 急性胆管炎 | Acute cholangitis | cholangitis | persistent_lesion |
| acute_cholecystitis | 急性胆嚢炎 | Acute cholecystitis | cholecystitis | persistent_lesion |
| cellulitis | 蜂窩織炎・丹毒 | Cellulitis / erysipelas | skin_soft_tissue_infection | persistent_lesion |
| necrotizing_soft_tissue_infection | 壊死性軟部組織感染症 | Necrotizing soft-tissue infection | skin_soft_tissue_infection | persistent_lesion |
| acute_bacterial_meningitis | 急性細菌性髄膜炎 | Acute bacterial meningitis | bacterial_meningitis | persistent_lesion |
| infective_endocarditis_acute | 急性感染性心内膜炎 | Acute infective endocarditis | infective_endocarditis | persistent_lesion |
| infective_endocarditis_subacute | 亜急性感染性心内膜炎 | Subacute infective endocarditis | infective_endocarditis | persistent_lesion |

分型记录：`stories/subtypes/infection_family.md`（哪些分叶、哪些是叶内模式、哪些没分、词表缺项 14 条）。
誤嚥性肺炎 / aspiration pneumonia 是 bacterial_pneumonia 的叶内模式，不是叶。

## 病例（10 份，`research/infection_family/cases/`，真值 `truth.json`）

| 病例 | 论文诊断 | 真叶 | 数据 |
|---|---|---|---|
| PNEUMONIA_BACTERIAL_CAP_PMC13402538 | 重症肺炎球菌性大葉性肺炎・菌血症・敗血症 / severe pneumococcal lobar pneumonia with bacteremia and sepsis (ICU) | bacterial_pneumonia | 35 个化验点 |
| PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464 | 軽症レジオネラ肺炎 / mild Legionella pneumonia, outpatient | legionella_pneumonia | 只有第 0 天有数值 |
| PNEUMONIA_ASPIRATION_PMC6589965 | 誤嚥性肺炎 / aspiration pneumonia, 88 歳 | bacterial_pneumonia（模式） | 只有第 0 天有数值 |
| PNEUMONIA_VIRAL_COVID19_PMC7008073 | COVID-19肺炎 / COVID-19 pneumonia | viral_pneumonia | 11 天逐日表 |
| NSTI_GROUP_A_STREP_PMC13398231 | A群レンサ球菌壊死性軟部組織感染症・STSS / group A streptococcal NSTI with toxic shock | necrotizing_soft_tissue_infection | 7 个化验点 |
| BACTERIAL_MENINGITIS_PNEUMOCOCCAL_ADULT_PMC12973111 | 肺炎球菌性髄膜炎 / pneumococcal meningitis (from mastoiditis) | acute_bacterial_meningitis | 5 个化验点 |
| INFECTIVE_ENDOCARDITIS_MSSA_MITRAL_PMC6310943 | MSSA 僧帽弁心内膜炎 / MSSA native mitral valve endocarditis, 3 週間の症状 | 急性 / 亜急性 どちらでも可 | 9 个化验点；第 22 天起 cloxacillin 药物反应 |
| CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482 | 総胆管結石性急性胆管炎 / acute cholangitis from choledocholithiasis | acute_cholangitis | 4 天 × 23 项；ERCP 後膵炎合并 |
| CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413 | 胆嚢摘出後の胆泥による中等症胆管炎 / grade II cholangitis from CBD sludge | acute_cholangitis | 6 天 × 16 项 |
| CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169 | 急性胆嚢炎・PTGBD / acute cholecystitis treated with PTGBD | acute_cholecystitis | 4 天 × 9 项 |

找不到典型病例的目标（agent 各读了 14–20 篇全文，没有拿非典型的凑数）：急性腎盂腎炎 / acute pyelonephritis（单纯性、閉塞性各一）、蜂窩織炎 / cellulitis。
原因都一样：这些病的病例报告要么只有一个时间点，要么因为"罕见菌 / 妊娠 / 畸形 / 诊断陷阱"才发表。所以 pyelonephritis 两叶和 cellulitis 这一轮没有被检验。

## 故事互认自检（合成数据，不是盲测）

`python -m engine.selfcheck_stories`：每个故事按自己的曲线生成一个病人，18 个故事里认回自己 18/18，父层 18/18，
只给通用化验面板也是 18/18。说明没有写坏的叶、没有互相分不开的叶；但这只证明故事之间有区别，不证明它们像真病人。

## 盲测结果

判决规则不变：`identified` = 第一名后验 ≥ 0.9 且比"未知"好（log BF ≥ 2.3）且声称项拟合检验 p ≥ 0.02；没有故事满足后两条 = `expand_list`；其余 `split`。
父层：组后验 ≥ 0.9 且组内至少一叶通过检验 = identified。"删真组后" = 把真叶所在的整个父组从名单删掉再跑，正确行为是 expand_list。

### 信息截止就诊后第 3 天

| 病例 | 真叶 | 叶层判决 | 父层判决 | 第一名（后验） | 真叶名次 | 父层对 | 删真组后 |
|---|---|---|---|---|---|---|---|
| BACTERIAL_MENINGITIS_PNEUMOCOCCAL_ADULT_PMC12973111 | acute_bacterial_meningitis | expand_list  | expand_list | acute_bacterial_meningitis (1.0) 对 | 1 | 对 | expand_list |
| CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413 | acute_cholangitis | expand_list  | expand_list | acute_cholangitis (1.0) 对 | 1 | 对 | expand_list |
| CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482 | acute_cholangitis | expand_list  | expand_list | acute_cholangitis (1.0) 对 | 1 | 对 | expand_list |
| CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169 | acute_cholecystitis | expand_list  | expand_list | pyelonephritis_nonobstructive (0.5) 错 | 4 | 错 | expand_list |
| INFECTIVE_ENDOCARDITIS_MSSA_MITRAL_PMC6310943 | infective_endocarditis_acute / infective_endocarditis_subacute | split  | identified | infective_endocarditis_subacute (0.67) 对 | 1 | 对 | split |
| NSTI_GROUP_A_STREP_PMC13398231 | necrotizing_soft_tissue_infection | expand_list  | expand_list | necrotizing_soft_tissue_infection (1.0) 对 | 1 | 对 | expand_list |
| PNEUMONIA_ASPIRATION_PMC6589965 | bacterial_pneumonia | split  | identified | bacterial_pneumonia (0.54) 对 | 1 | 对 | expand_list |
| PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464 | legionella_pneumonia | identified  | identified | legionella_pneumonia (0.98) 对 | 1 | 对 | expand_list |
| PNEUMONIA_BACTERIAL_CAP_PMC13402538 | bacterial_pneumonia | expand_list  | expand_list | legionella_pneumonia (1.0) 错 | 3 | 对 | expand_list |
| PNEUMONIA_VIRAL_COVID19_PMC7008073 | viral_pneumonia | expand_list  | expand_list | viral_pneumonia (0.95) 对 | 1 | 对 | expand_list |

汇总：叶层排第一 8/10，父层排第一 9/10；加冕且正确 1/10；父层 identified 3/10（全对）；split 2；expand_list 7；**假加冕 0/10（叶层、父层都是 0）**；删真组后 expand_list 9/10、假加冕 0/10。

### 全程（含出院前后全部数据）

| 病例 | 真叶 | 叶层判决 | 父层判决 | 第一名（后验） | 真叶名次 | 父层对 | 删真组后 |
|---|---|---|---|---|---|---|---|
| BACTERIAL_MENINGITIS_PNEUMOCOCCAL_ADULT_PMC12973111 | acute_bacterial_meningitis | expand_list  | expand_list | acute_bacterial_meningitis (1.0) 对 | 1 | 对 | expand_list |
| CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413 | acute_cholangitis | split  | split | acute_cholangitis (1.0) 对 | 1 | 对 | split |
| CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482 | acute_cholangitis | expand_list  | expand_list | necrotizing_soft_tissue_infection (0.92) 错 | 3 | 错 | expand_list |
| CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169 | acute_cholecystitis | expand_list  | expand_list | acute_bacterial_meningitis (0.99) 错 | 4 | 错 | expand_list |
| INFECTIVE_ENDOCARDITIS_MSSA_MITRAL_PMC6310943 | infective_endocarditis_acute / infective_endocarditis_subacute | expand_list  | expand_list | dili_immunoallergic (1.0) 错 | 3 | 错 | expand_list |
| NSTI_GROUP_A_STREP_PMC13398231 | necrotizing_soft_tissue_infection | expand_list  | expand_list | necrotizing_soft_tissue_infection (1.0) 对 | 1 | 对 | expand_list |
| PNEUMONIA_ASPIRATION_PMC6589965 | bacterial_pneumonia | split  | identified | bacterial_pneumonia (0.77) 对 | 1 | 对 | expand_list |
| PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464 | legionella_pneumonia | identified  | identified | legionella_pneumonia (0.99) 对 | 1 | 对 | split |
| PNEUMONIA_BACTERIAL_CAP_PMC13402538 | bacterial_pneumonia | expand_list  | expand_list | legionella_pneumonia (1.0) 错 | 4 | 对 | expand_list |
| PNEUMONIA_VIRAL_COVID19_PMC7008073 | viral_pneumonia | split  | identified | atypical_pneumonia (0.5) 错 | 3 | 对 | identified **假加冕 → infective_endocarditis_acute** |

汇总：叶层排第一 5/10，父层 7/10；加冕且正确 1/10；假加冕 0/10；删真组后 expand_list 7/10、**假加冕 1/10**（COVID 病例在删掉所有肺炎叶之后被 急性感染性心内膜炎 / acute infective endocarditis 加冕）。

### 只量的四个数（这一轮能量到的两个）

- **校准的扩名单**：名单上有答案时假加冕 0/10；删掉答案后扩名单 9/10（第 3 天）、7/10（全程），全程有 1 次假加冕。方向对，但代价是名单上有答案时也判了 7/10 扩名单。
- **近邻区分**：第 3 天叶层排第一 8/10。错的两份：重症 ICU 肺炎球菌性肺炎排到 レジオネラ肺炎 后面（第 3 名）；急性胆嚢炎 排到 急性腎盂腎炎 后面（第 4 名）。
- 顺着模拟、选下一项检查：这一轮没量（所有病例的动作都在第 0–3 天已经做了）。

## 失败分类（看过结果之后写的；从这里起这批病例是校准集）

1. **急性期反应物的滞后没写进故事（最大的一类）。** 真实病人的 CRP、白血球在抗菌薬开始后还会再涨 1–2 天才到顶（髄膜炎病例 CRP 117 → 452 → 86；胆嚢炎病例 WBC 11.4 → 15.6，CRP 153 → 196），而 14 片叶的 CRP / WBC 几乎都没给 `lag_days`，曲线从抗菌薬开始那一刻就下降，拟合检验因此把排第一的对的故事否掉（髄膜炎、两份胆管炎、NSTI、胆嚢炎都是这个原因，或这个原因加第 2 类）。引擎本来支持按项延迟，是蒸馏时没用上。已在蒸馏 prompt 里加了通用说明（急性期反应物滞后 1–2 天、影像滞后数天、抗体滞后数周）。
2. **故事的峰值范围没覆盖发表出来的重症。** ICU 肺炎球菌性肺炎：P/F 75、SpO2 72%、ARDS；NSTI：心拍 160、乳酸 8.3。故事按"典型病人"给范围，引擎把范围当 ±2σ，幅度空格最大 1.5 倍，重症就落在外面。病例报告天然偏重症。prompt 已改成"范围要覆盖住院人群含重症端"；幅度网格上限和范围除数（`RANGE_DIV`）要在校准集上扫一次再定。
3. **合并过程（全程数据）。** 総胆管結石胆管炎病例在 ERCP 后并发 ERCP後膵炎 / post-ERCP pancreatitis（第 4 天 WBC 36、lipase z=+8.9 被列为故事外残余）；心内膜炎病例第 22 天起 cloxacillin 药物反应（好中球減少・好酸球増多），暴露型 DILI 故事接管了全程。单驱动力故事解释不了两件事同时发生，所以全程数字比第 3 天差得多。残余发现机制起了作用（lipase 被单独列出），双故事叠加留到以后。
4. **宽故事成了兜底。** 删掉所有肺炎叶之后，COVID 病例被 急性感染性心内膜炎 加冕（174 项 readouts、范围很宽）；胆管炎全程被 NSTI 以 0.92 排到前面。读数项多、范围宽的故事在不属于它的数据上也能过"比未知好 + 拟合检验"。两个方向可以想：让"未知"零模型更强；或者要求故事声称的高概率所见（NSTI 的皮肤所见 p 0.95）在病例里被明确记录为阴性时计分——这要求结构化时写明阴性所见（CASE_SPEC 已要求，但这几份里没有记皮肤、项部硬直等阴性）。
5. **病例数据稀疏。** 誤嚥性肺炎、レジオネラ肺炎 两份只有第 0 天数值：叶层 split、父层 identified 是诚实的输出。
6. **没被检验的叶。** pyelonephritis 两叶、cellulitis 没有典型病例；它们还不算进过名单。

## 下一步

1. 用改过的 prompt（滞后、覆盖重症端）只凭叶名重蒸 14 片叶；这 10 份病例做校准集，再抽新病例盲测。
2. 幅度网格上限、`RANGE_DIV`、"未知"零模型强度：在合成删真故事自检 + 这 10 份校准病例上扫一次，记录取舍，不迎合单份病例。
3. 结构化规范补一条：病史体格检查里写明"无"的关键阴性所见（皮肤、项部硬直、心雑音、排尿症状、右季肋部压痛）必须记为 0。
4. 急性腎盂腎炎、蜂窩織炎：换病例来源（教学病例、case series 的个体数据）。
5. 顺着模拟与下一项检查这两个数需要"动作之前"的病例窗口；下一轮按 `--now` 截到动作前一天评估。
