# 严重度尺子 v1.1（rubric_version = "v1.1"，2026-11-09 19:25 JST 定稿，封存 r2 代理 2026-11-09 深夜并进仓库）

**v1.1 比 v1.0 多了什么（只有下面两件；v1 原文从「v1 原文」一节起一字不改，v1.0 原件留在 `SEVERITY_RUBRIC_v1.0.md`）：**

1. **只有透析一项器官支持。** 只有 透析・腎代替療法 / dialysis, renal replacement therapy 这一项器官支持（没有 昇圧薬 / vasopressor、侵襲的機械換気 / invasive mechanical ventilation、ECMO）的病人：感染组定为 I4b，score = 0.88（与"昇圧薬 或 侵襲的機械換気 其一"同级）；SLE 表 S4 = 0.90、成人スチル病 表 A4 = 0.90（两张表本来就列了 腎代替療法，只确认单独透析也够）。透析加另一项器官支持 = 器官支持 ≥ 2 项，仍按 v1 定为 I5 = 0.95（S4 / A4 仍 0.90，加 0.05 照第 0.6 条）。发病前就在做的 维持透析 / maintenance dialysis 不算（第 0.5 条"基线不算"照用）。触发：r1 交回第 12 条（b），工头 r2 任务书裁定。写成时刻：r2 收病例代理在看任何新病例之前（19:25 JST）。
2. **入院时严重度 `severity_at_admission`（新字段）。** 用这同一张尺子、同一套"锚点 + 每多一个新臓器障害 +0.05"的步骤打分，只是时间窗换成"那一刻能知道的信息"。字段定义、时间点约定与证据写法只在 `SCHEMA_ADDENDUM.md` 第 1 节定义一处，这里不重抄。现存的分只有"第一次测 CRP 的那次就诊"一种读法，"入院当日"这一读法未存（工头 2026-11-10 01:4x；要不要补打是 CEO 待定，见 `CORPUS_LOG.md` 第 13 节）。模型的严重度输入仍是 `severity.score`（全病程最重，第 0.4 条），入院时分只记录、旁报用。

用 v1 打过的分保持 `rubric_version: "v1"`（r1 的 51 例）；r2 的新病例写 `"v1.1"`。v1.1 让 r1 两例的全程分按新条文会变（记在暂存 `r2\severity_admission_r1.json` 的 `full_course_v1_1`），r1 文件的 `severity.score` 不改（分法与 A1 写手都按原值）。

---

## v1 原文（以下一字不改）

用途：给 CRP 灰箱实验语料的每份病例打一个 0 到 1 的 `severity.score`，它是疾病盒 h 的输入。本文件在读第一份病例之前写好并单独提交；之后不改。要改就在文末另起 v2，写日期、理由、触发它的情况，用 v1 打过的分保持 `rubric_version: "v1"`。

## 0. 总则

1. **禁止用 CRP，也禁止用任何炎症指标。** 打分和 `severity.evidence` 都不得使用或引用：CRP / hs-CRP、赤沈 / ESR、プロカルシトニン / procalcitonin、フェリチン / ferritin、IL-6 等サイトカイン / cytokines、血清アミロイドA / serum amyloid A、フィブリノゲン / fibrinogen、白血球数・好中球数 / white blood cell and neutrophil count、補体・抗dsDNA抗体 / complement and anti-dsDNA antibody，以及体温的高低（発熱 / fever 由同一条 IL-6 通路驱动）。原文里"根据炎症指标判断为重症"一类的话也不能当依据。理由：severity 是模型的输入、CRP 是模型要预测的输出，输入里混进 CRP 或与它同源的指标就是把答案喂给模型。
2. 借用的量表凡含上述指标的，去掉那一项再用：ATS/IDSA 重症市中肺炎 / severe community-acquired pneumonia 小基准里的 白血球減少 / leukopenia 一项不用；改良 Pouchot score 里的 白血球増多 / leukocytosis 一项不用。
3. **只能用**：治疗场所（外来 / outpatient、一般病棟 / ward、ICU）；酸素投与 / supplemental oxygen 与呼吸补助的档次；ショック / shock 与 昇圧薬 / vasopressor；機械換気 / mechanical ventilation；下面第 1 节定义的新发 臓器障害 / organ dysfunction；病变累及哪个器官（漿膜炎 / serositis、ループス腎炎 / lupus nephritis、心筋炎 / myocarditis 等）；为这次病程所需的器官支持或强化治疗（腎代替療法 / renal replacement therapy、ステロイドパルス / steroid pulse，后者只在 SLE 与 成人スチル病 表里用）；死亡。
4. **时间窗**：score = 本次病程（从发病到 `crp_series` 最后一个点）里达到的最重状态。原文明确归因于另一个过程的恶化（院内新感染、手术或操作并发症、药物副作用）不算，写进 `quality_warnings`。这是"整个病程看下来的严重度"，不是"入院时可知的严重度"。
5. **基线不算**：发病前就有的慢性臓器障害（慢性腎臓病 / chronic kidney disease、肝硬変 / cirrhosis 本身、在宅酸素 / home oxygen）不算新臓器障害；只算本次新出现或明显加重的（例如 クレアチニン / creatinine 达到基线 1.5 倍以上、在宅酸素患者需要加量）。
6. **打分步骤，不自由打分**：先定级，取该级锚点值；同级里每多一个第 1 节意义上的新臓器障害加 0.05，加到下一级锚点值减 0.05 为止；病人因本病死亡一律 1.0。
7. 原文信息不够定级时，取原文能确证的最高一级，不往上猜；在 `quality_warnings` 写 `severity_level_uncertain: <缺什么>`。治疗场所原文没写也进 warnings。
8. `severity.evidence` 写法：`"<级别代号>: <一句理由>; quote: \"<原文照抄>\""`，原文引语不得包含第 0.1 条列出的指标。

## 1. 新发臓器障害 / new organ dysfunction 的判定（所有表共用）

依据：Sepsis-3 以 SOFA 升高 ≥ 2 定义臓器障害（Singer M, et al. JAMA 2016;315:801-810, PMID 26903338）；SOFA 各器官阈值（Vincent JL, et al. Intensive Care Med 1996;22:707-710, PMID 8844239）；急性腎障害 / acute kidney injury 用 KDIGO 2012 的 stage 1 阈值。

| 器官 | 算作新臓器障害的条件 |
| --- | --- |
| 呼吸 / respiratory | 室内気で SpO2 < 94% 而需要 酸素投与 / supplemental oxygen，或 PaO2/FiO2 < 300 |
| 循環 / cardiovascular | 収縮期血圧 < 90 mmHg 或 平均動脈圧 < 65 mmHg，輸液 / fluid resuscitation 可纠正、未用 昇圧薬（用了昇圧薬 = ショック，按各表另算） |
| 腎 / renal | 急性腎障害 / acute kidney injury KDIGO stage ≥ 1（クレアチニン ≥ 基线 1.5 倍或 48 小时内升 ≥ 0.3 mg/dL；基线不明时入院 クレアチニン ≥ 2.0 mg/dL；或尿量 < 0.5 mL/kg/h 持续 6 小时） |
| 肝 / hepatic | 新出现 ビリルビン / bilirubin ≥ 2.0 mg/dL，或未用 抗凝固薬 / anticoagulants 时 PT-INR > 1.5 |
| 凝固 / coagulation | 新出现 血小板 / platelets < 100 × 10^9/L，或作者诊断 播種性血管内凝固 / disseminated intravascular coagulation |
| 中枢神経 / CNS | 新出现 意識障害 / altered mental status（見当識障害 / confusion、GCS < 15），不是 鎮静薬 / sedatives 造成的 |

## 2. 感染组：細菌性肺炎 / bacterial pneumonia、急性腎盂腎炎 / acute pyelonephritis、インフルエンザ・COVID-19 / influenza, COVID-19（SLE＋細菌感染 / SLE with bacterial infection 也用这张表）

| 级别 | score | 定义 | 依据（一句） |
| --- | --- | --- | --- |
| I0 | 0.15 | 外来 / outpatient 或 救急外来 / emergency department 处理后回家，无新臓器障害 | WHO Clinical Progression Scale 1–3 = 不住院（WHO Working Group, Lancet Infect Dis 2020;20:e192-e197, PMID 32539990）；CURB-65 0–1 分适合在家治疗（Lim WS, et al. Thorax 2003;58:377-382, PMID 12728155）；単純性腎盂腎炎 / uncomplicated pyelonephritis 可门诊口服治疗（Gupta K, et al. Clin Infect Dis 2011;52:e103-e120, PMID 21292654） |
| I1 | 0.35 | 入院一般病棟，无新臓器障害，不需 酸素投与 | WHO Clinical Progression Scale 4 = 入院、酸素投与 不要 |
| I2 | 0.55 | 一般病棟，恰有一个新臓器障害（呼吸一项 = 鼻カニューラ / nasal cannula 或 マスク / face mask 的低流量 酸素投与） | WHO Clinical Progression Scale 5 = マスク / face mask 或 鼻カニューラ / nasal cannula での 酸素投与；Sepsis-3 以一个器官的 SOFA ≥ 2 即构成 敗血症 / sepsis（Singer 2016） |
| I3 | 0.70 | 两个及以上新臓器障害但无器官支持；或 高流量鼻カニューラ / high-flow nasal cannula、非侵襲的陽圧換気 / non-invasive ventilation；或满足 ATS/IDSA 小基准 ≥ 3 项（去掉 leukopenia 一项） | WHO Clinical Progression Scale 6 = 高流量鼻カニューラ 或 非侵襲的陽圧換気；ATS/IDSA 2019 以小基准 ≥ 3 项定为重症、建议 ICU 级别照护（Metlay JP, et al. Am J Respir Crit Care Med 2019;200:e45-e67, PMID 31573350） |
| I4a | 0.80 | 入 ICU，但未用 昇圧薬、未行 侵襲的機械換気 / invasive mechanical ventilation | 收入 ICU 本身是比病房高一档的照护强度；ATS/IDSA 2019 把它留给满足重症标准者 |
| I4b | 0.88 | 昇圧薬 を要する 敗血症性ショック / septic shock，或 侵襲的機械換気（其一） | ATS/IDSA 2019 大基准任一项即为重症肺炎；WHO Clinical Progression Scale 7；Sepsis-3 敗血症性ショック 定义（Singer 2016） |
| I5 | 0.95 | 器官支持 ≥ 2 项：侵襲的機械換気、昇圧薬、腎代替療法 / renal replacement therapy、ECMO | WHO Clinical Progression Scale 8–9 = 挿管 / intubation 加 昇圧薬、腎代替療法 或 ECMO |
| I6 | 1.00 | 因本次感染死亡 | WHO Clinical Progression Scale 10 |

各病的补充说明：

- 細菌性肺炎：呼吸一项按 酸素投与 判；多葉浸潤 / multilobar infiltrates 不算臓器障害，只在"ATS/IDSA 小基准 ≥ 3 项"一条里计数。CURB-65 / PSI 只作参考（Fine MJ, et al. N Engl J Med 1997;336:243-250, PMID 8995086），不直接换算成 score。
- 急性腎盂腎炎：尿路閉塞 / urinary obstruction 与 ドレナージ / drainage（尿管ステント / ureteral stent、腎瘻 / nephrostomy）本身不升级；菌血症 / bacteremia 本身不升级（是微生物学结果，不是器官功能）；急性腎障害 按第 1 节算（Johnson JR, Russo TA. N Engl J Med 2018;378:48-59, PMID 29298155 把 敗血症・閉塞・腎障害 列为复杂化因素）。
- インフルエンザ・COVID-19：直接按 WHO Clinical Progression Scale 对应到上表。続発性細菌性肺炎 / secondary bacterial pneumonia 写进 `quality_warnings`（它会另加一份"推"）。
- SLE＋細菌感染：把上表用在整个感染病程的病人身上（病例报告通常分不清哪个器官障碍归 SLE、哪个归感染，所以不分归因）；另在 `evidence` 末尾用第 3 节的表写一句 `SLE component: S? (0.xx)`，只作记录，不进 score。

## 3. SLE活動期・感染なし / active SLE without infection

| 级别 | score | 定义 | 依据（一句） |
| --- | --- | --- | --- |
| S0 | 0.15 | 外来管理；只有 皮膚粘膜症状 / mucocutaneous、関節痛 / arthralgia、轻度全身症状；ステロイド / steroids 不加或 プレドニゾロン / prednisolone 加到 < 0.5 mg/kg/日 | SELENA-SLEDAI Flare Index 的 mild/moderate flare 以门诊、小量加 ステロイド 为界（Petri M, et al. N Engl J Med 2005;353:2550-2558, PMID 16354891）；BILAG-2004 grade C（Isenberg DA, et al. Rheumatology 2005;44:902-906, PMID 15814577） |
| S1 | 0.35 | 不威胁器官的中等活动：関節炎 / arthritis、漿膜炎 / serositis（无 心タンポナーデ / cardiac tamponade、不需 ドレナージ / drainage）、轻度 血球減少 / cytopenia（血小板 ≥ 50 × 10^9/L、Hb ≥ 8 g/dL）；门诊或短期入院 | BILAG-2004 grade B = 需要中等量免疫抑制的活动 |
| S2 | 0.55 | 需入院的一个主要器官病变、但该器官功能未到 臓器不全：ループス腎炎 / lupus nephritis 而 クレアチニン 未达第 1 节 AKI 标准、需入院的 漿膜炎、不需 輸血 / transfusion 的 自己免疫性溶血性貧血 / autoimmune hemolytic anemia、血小板 20–50 × 10^9/L；用了 プレドニゾロン ≥ 0.5 mg/kg/日 或 メチルプレドニゾロンパルス / methylprednisolone pulse | BILAG-2004 grade A（单器官）；EULAR 2023 把这类主要器官受累列为需大剂量 ステロイド 与免疫抑制的"organ-threatening" 病变（Fanouriakis A, et al. Ann Rheum Dis 2024;83:15-29, PMID 37827694） |
| S3 | 0.75 | 一个器官出现功能障碍：ループス腎炎 合并第 1 节 AKI、精神神経ループス / neuropsychiatric SLE（けいれん / seizure、精神病 / psychosis、脊髄炎 / myelitis、意識障害）、血小板 < 20 × 10^9/L 或需 輸血 的 溶血 / hemolysis、心筋炎 / myocarditis 伴 心不全 / heart failure 或 EF 下降、心タンポナーデ、ループス肺臓炎 / lupus pneumonitis 需 酸素投与；每多一个此类器官 +0.05 | SLEDAI-2K 中权重 8 的项目（けいれん、精神病、器質性脳症候群 / organic brain syndrome 等）代表最重的活动（Gladman DD, et al. J Rheumatol 2002;29:288-291, PMID 11838846）；EULAR 2023 的 organ-/life-threatening 分类 |
| S4 | 0.90 | ICU 或器官支持：侵襲的機械換気（例 びまん性肺胞出血 / diffuse alveolar hemorrhage）、昇圧薬、新的 腎代替療法、けいれん重積 / status epilepticus、劇症型抗リン脂質抗体症候群 / catastrophic antiphospholipid syndrome、伴 多臓器不全 / multiple organ failure 的 マクロファージ活性化症候群 / macrophage activation syndrome | EULAR 2023 的 life-threatening 病变；与感染表 I4b–I5 的器官支持同一档 |
| S5 | 1.00 | 因 SLE 活动死亡 | — |

补充：

- 任务书 U6 讲的是"SLE 活动、无 漿膜炎 无感染"。凡有 漿膜炎 的病例照收照打分，但必须在 `quality_warnings` 写 `serositis_present`，让实验方决定是否单列。
- "感染なし" 是诊断条件不是严重度：病例必须是作者明确排除感染（培養陰性 / negative cultures、未用 抗菌薬 / antibiotics 或 抗菌薬 停用后仍好转等）的活动期，原文依据放在 `diagnosis.source_text`。
- ステロイド 剂量在这里只作分级的旁证；它同时会压 CRP，所以每次 ステロイド 起止也要进 `treatments`。

## 4. 成人スチル病 / adult-onset Still disease

| 级别 | score | 定义 | 依据（一句） |
| --- | --- | --- | --- |
| A0 | 0.15 | 外来管理；只有 発熱 / fever、皮疹 / rash、関節痛・関節炎 / arthralgia, arthritis、咽頭痛 / sore throat；NSAIDs 或 プレドニゾロン < 0.5 mg/kg/日 | Gerfaud-Valentin M, et al. Autoimmun Rev 2014;13:708-722（PMID 24657513）：単周期性全身型 / monocyclic systemic pattern 多数经 NSAIDs 或小中量 ステロイド 缓解 |
| A1 | 0.35 | 入院（精查或治疗），全身症状加 リンパ節腫脹 / lymphadenopathy、肝脾腫 / hepatosplenomegaly、轻度 肝酵素上昇 / transaminase elevation（≤ 5 倍上限），无器官功能障碍；或 プレドニゾロン ≥ 0.5 mg/kg/日 | Pouchot 1991 的系统评分把这些列为全身表现而非 臓器不全 / organ failure（Pouchot J, et al. Medicine 1991;70:118-136, PMID 2005777） |
| A2 | 0.55 | 一个有分量的器官受累、功能未到 臓器不全：胸膜炎 / pleuritis、心膜炎 / pericarditis（无 タンポナーデ）、肺臓炎 / pneumonitis 不需 酸素投与、AST/ALT > 5 倍上限而 ビリルビン 未达第 1 节标准；或需 ステロイドパルス；每多一个此类器官 +0.05 | Pouchot 系统评分的 胸膜炎、心膜炎、肺臓炎 项；Ruscitti P, et al. BMC Med 2016;14:194（PMID 27903264）以系统评分高低区分预后（评分去掉 leukocytosis 项后使用） |
| A3 | 0.75 | 并发症或一个器官功能障碍：作者诊断的 マクロファージ活性化症候群 / macrophage activation syndrome（evidence 只能引 血球減少 / cytopenia、骨髄の血球貪食 / hemophagocytosis、凝固異常、器官障害，不能引 フェリチン）、播種性血管内凝固、心筋炎、心タンポナーデ、血栓性微小血管症 / thrombotic microangiopathy、需氧的肺受累、第 1 节的 AKI 或 ビリルビン ≥ 2.0 mg/dL；每多一个此类器官 +0.05 | Efthimiou P, et al. Clin Rheumatol 2014;33:305-314（PMID 24435354）把 MAS、DIC、TMA、劇症肝炎、心筋炎、タンポナーデ、ARDS 列为危及生命的并发症 |
| A4 | 0.90 | ICU 或器官支持：侵襲的機械換気、昇圧薬、腎代替療法、ECMO，或 急性肝不全 / acute liver failure、多臓器不全 | 同上（Efthimiou 2014）；与感染表 I4b–I5 同一档 |
| A5 | 1.00 | 因 成人スチル病 或其并发症死亡 | — |

补充：

- 皮疹、関節炎、咽頭痛 是诊断依据，不升级；発熱 的高低不用（第 0.1 条）。
- 作者用 フェリチン 才诊断出的 MAS，若原文没有其他器官证据，按 A2 或以下打分，并在 `quality_warnings` 写 `mas_by_ferritin_only`。

## 5. 修饰条件与严重度

- トシリズマブ使用中 / on tocilizumab：它会压 発熱 与 CRP，但不改变本尺子，因为本尺子只看器官与照护强度。
- 肝硬変・肝不全 / cirrhosis, liver failure：按第 0.5 条，原有的 黄疸 / jaundice、腹水 / ascites、血小板減少 不算新臓器障害；本次新发的 肝性脳症 / hepatic encephalopathy 算中枢神経一项，ビリルビン 或 INR 比基线明显上升（原文写明急性加重）算肝一项。

## 版本记录

- v1，2026-11-09：首版，先于任何病例。
