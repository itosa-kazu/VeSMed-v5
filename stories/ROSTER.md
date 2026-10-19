# 常见危重病名单（common critical roster）

日期：2026-10-19。用户的要求：先把 common critical 的病做掉、做好，再做少见病；否则临床上没法用。

## 入选标准

- **common**：日本の救急外来・一般内科入院で頻度が高い。
- **critical**：24–48 時間以内に見逃す / 誤診すると死亡または不可逆的障害につながる。
- 两条都满足才进名单。少见病只有在它是某个常见病的近邻（容易被误当成常见病）时才顺带进。

## 病例来源的注意

病例报告天然偏向罕见、离奇的病例（第一轮 8 份肝病病例里就有 IgG4関連硬化性胆管炎、カプマチニブ、PRES）。
收集常见病病例时必须要求**典型表现**：作者自己说 "typical" / "classic"，或病程、化验、影像都在教科书范围内；
优先 case series、教学病例（teaching case）、"lessons learned" 类病例；跳过 "unusual presentation" / "rare" / "first reported" 的病例。

## 家族顺序与状态

| # | 家族 | 父病名（日本語 / English） | 状态 |
|---|---|---|---|
| 1 | 発熱・感染症（敗血症の感染源） / Fever and infection | 肺炎 / Pneumonia；急性腎盂腎炎 / Acute pyelonephritis；急性胆管炎 / Acute cholangitis；急性胆嚢炎 / Acute cholecystitis；蜂窩織炎・壊死性軟部組織感染症 / Cellulitis, NSTI；細菌性髄膜炎 / Bacterial meningitis；感染性心内膜炎 / Infective endocarditis | 2026-10-19 分型中（`stories/subtypes/infection_family.md`） |
| 2 | 急性肝胆膵 / Acute hepatobiliary-pancreatic | 急性膵炎 / Acute pancreatitis；薬物性肝障害 / DILI（已有 2 叶，缺短潜伏期型）；アセトアミノフェン中毒 / Acetaminophen poisoning；虚血性肝炎 / Ischemic hepatitis；アルコール性肝炎 / Alcoholic hepatitis；急性ウイルス性肝炎 / Acute viral hepatitis（A 已有；B、E）；肝外胆管閉塞 / Extrahepatic biliary obstruction（已有）；肝膿瘍 / Liver abscess | 部分已有 |
| 3 | 循環器・呼吸器 / Cardiopulmonary | 急性冠症候群 / ACS；急性心不全 / Acute heart failure；肺血栓塞栓症 / Pulmonary embolism；大動脈解離 / Aortic dissection；COPD増悪 / COPD exacerbation；気管支喘息発作 / Asthma attack；気胸 / Pneumothorax | 未开始 |
| 4 | 代謝・腎・電解質 / Metabolic, renal, electrolytes | 糖尿病性ケトアシドーシス / DKA；高浸透圧高血糖状態 / HHS；急性腎障害 / AKI（腎前性・ATN・腎後性）；高カリウム血症 / Hyperkalemia；低ナトリウム血症 / Hyponatremia；副腎不全 / Adrenal insufficiency | 未开始 |
| 5 | 消化管 / Gastrointestinal | 上部消化管出血 / Upper GI bleeding；急性虫垂炎 / Appendicitis；腸閉塞 / Bowel obstruction；消化管穿孔 / Perforation；腸間膜虚血 / Mesenteric ischemia | 未开始 |
| 6 | 神経 / Neurological | 脳梗塞 / Ischemic stroke；脳出血・くも膜下出血 / ICH, SAH；てんかん重積 / Status epilepticus；（細菌性髄膜炎在家族 1） | 未开始 |

## 每个家族的流程

1. **分型**：一个 agent，只拿父病名（英日），按 `stories/tree.json` 顶部的规则列叶子和叶内模式，写 `stories/subtypes/<family>.md`。
2. **蒸馏**：一叶一个 agent，只拿叶名（英日）和父 id，写 `stories/<leaf>.json`。
3. **收病例**：独立 agent，只拿叶名，收典型病例，一叶至少一份，按天结构化，记录抗菌薬・ドレナージ等动作的日期。
4. **盲测**：`run_batch`，只报盲测数，结果写 `stories/RESULTS_<date>_<family>.md`。
5. 看过失败再修故事 / 词表 → 这批病例降为校准集 → 再抽新病例。

词表覆盖在每个家族开始前检查一次（`python vocab/vocab.py --coverage`）；缺项只能追加修订，并记录触发它的病例。
