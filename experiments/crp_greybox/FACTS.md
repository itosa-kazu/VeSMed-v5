# CRP 灰箱实验：四条待查证与考题出处（2026-11-09）

每条一句结论 + 出处。所有数字都在 2026-11-09 从原文页面或 PDF 取得（PubMed / Europe PMC / jci.org 开放 PDF /
PMDA 添付文書页面 / NCBI Bookshelf 的 StatPearls 开放存档）；没取到全文的写明"只读摘要"。凭记忆的数不进考题。
StatPearls 网页版当天对自动访问弹验证码，章节原文取自 NCBI 官方 StatPearls 开放存档
（ftp.ncbi.nlm.nih.gov/pub/litarch，存档日期 2026-11-08），NBK 编号由 NCBI E-utilities 核对。
Mnemed Library 这次没用到。原始摘录与下载件在仓库外 `~\.yakuai\vesmed_crp_staging\facts_A\`。

---

## 四条待查证

### 1. CRP 半衰期：19 小时（定为 U1 与骨架常量 `bathtub.HALF_LIFE_H = 19.0`）

**结论：用 19 小时；健康与疾病一样；24 小时找不到一手出处。**

- Vigushin DM, Pepys MB, Hawkins PN. Metabolic and scintigraphic studies of radioiodinated human C-reactive protein in health and disease. *J Clin Invest* 1993;91(4):1351-7. PMID 8473487, DOI 10.1172/JCI116336（jci.org 全文 PDF）。健康人 8 例半衰期 18.8 (SD 3.9) 小时；活動性 RA 19.0、活動性 SLE 17.7、急性細菌感染 19.9 小时；各病组与对照的方差分析 P = 0.382；原文："There was no evidence for accelerated clearance or catabolism of CRP in any of the diseases studied. The 19-h half-life ... The synthesis rate of CRP is thus the only significant determinant of its plasma level"。
- Pepys MB, Hirschfield GM. C-reactive protein: a critical update. *J Clin Invest* 2003;111(12):1805-12. PMID 12813013, DOI 10.1172/JCI18921："about 19 hours and is constant under all conditions of health and disease"。
- StatPearls「Acute Inflammatory Response」(Hannoodee S, Nasuruddin DN; NBK556083; 2024-06-08 更新)："CRP has a half-life of 19 hours."
- StatPearls「Physiology, Acute Phase Reactants」(Gulhar R, Ashraf MA, Jialal I; NBK519570; 2023-04-24 更新) 写 "half-life of 24 hours"，这一句没有引用标记；同章又写 "its half-life does not differ between health and disease"。
- **限制**：Vigushin 1993 没有肝病病人。"肝衰竭时清除也不变"没有被这篇验证过；浴缸结构在肝病病例上是假定。

### 2. トシリズマブ / tocilizumab 压低 CRP 的幅度（定 U8 阈值 0.10）

**结论：持续给药时，中等的推（普通肺炎、关节手术）下 CRP 几乎不升，升高量通常不到不用药时的一成；
但极强的推（重症感染）能冲破，单次给药的阻断约 3 周内消退。U8 阈值定为"阻断 = 1 时升高量 ≤ 不阻断时的 10%"，
只对中等的推（严重度 0.5）定硬题；强推（严重度 1.0）只硬查方向；另加一条软题"中等推下阻断后峰值 < 30 mg/L"。**

- アクテムラ点滴静注用 80mg/200mg/400mg 添付文書（中外製薬，2026年9月改訂 第8版，PMDA 450045_6399421A1020_1_25）：警告 1.1「IL-6は急性期反応（発熱、CRP増加等）を誘引するサイトカインであり、本剤投与によりこれらの反応は抑制される」；8.4 同旨；17.1.5 キャッスルマン病 / Castleman disease 8 mg/kg 隔周：CRP 8.7±5.0 → 1.2±1.7（6 周）→ 0.9±2.0 mg/dL（16 周）；2、4 mg/kg 时部分病例 2 周后 CRP 再升。アクテムラ皮下注 162mg 添付文書（2026年9月改訂 第5版，450045_6399421G1022_1_19）警告 1.1、8.6 同旨。
- Hirao M, et al. *Ann Rheum Dis* 2009;68(5):654-7. PMID 18519424, DOI 10.1136/ard.2008.090068（PMC 全文）：关节手术后 トシリズマブ 组 22 例中 18 例 CRP 不升，其余 4 例升 0.1–1.0 mg/dL；DMARD 组术后第 1 天 5.5 (0.6) mg/dL。讨论："Severe infection induces a high amount of IL6, which cannot be blocked with usual doses of tocilizumab"。
- Nagai Y, et al. *Mod Rheumatol* 2019;29(5):782-7. PMID 30132358, DOI 10.1080/14397595.2018.1515059（只读摘要）：市中肺炎 / community-acquired pneumonia 诊断时 CRP 中位数 0.09 mg/dL（0.02–2.5）vs TNF 阻害薬 组 6.76 mg/dL（0.63–15.2）。
- Berman M, et al. *Life (Basel)* 2021;11(3):258. PMID 33804790, DOI 10.3390/life11030258（PMC 全文；即 StatPearls NBK441843 的引文 20）：9 次严重感染入院 CRP 平均 4.75 mg/L（0.03–16）；但一例插管的术后肺炎 CRP 一天内 8 → 127 mg/L。
- Wey EQ, et al. *J Infect* 2021;83(5):607-35. PMID 34400218, DOI 10.1016/j.jinf.2021.08.017：COVID-19 单次给药后血流感染的 CRP 升幅不变（+88 vs +76 mg/L）；"CRP concentrations rising within 21 days of tocilizumab receipt"。
- Nishimoto N, et al. *Blood* 2008;112(10):3959-64. PMID 18784373, DOI 10.1182/blood-2008-05-155846（摘要）："As long as free tocilizumab was detectable, sIL-6R was saturated ... IL-6 signaling was completely inhibited"。
- StatPearls「C-Reactive Protein: Clinical Relevance and Interpretation」(Singh B, Goyal A, Patel BC; NBK441843; 2025-05-03 更新)：tocilizumab "demonstrated efficacy in lowering CRP levels"。
- 阈值理由：Nagai 中位数比约 1.3%，Hirao 多数为 0；Hirao 4 例里最大升幅 1.0 mg/dL 对 5.5 mg/dL 约 18%，所以 10% 是"典型病人"的界，不是每个病人的界——这也是只在中等推下定硬的原因。

### 3. 肝硬変 / cirrhosis、肝不全 / liver failure 对 CRP 产量的影响（U9 定为软）

**结论：劇症肝不全 / fulminant hepatic failure 时 CRP 明显被压低；肝硬変 / cirrhosis 结果不一致（有的降到约四成，有的无显著差别、无 Child-Pugh 梯度），Child C 仍能产生 CRP。U9 定"软、只看方向"；"对肝能力单调不减"仍是 CEO 规格里的硬约束（U10 扫描）。**

- Silvestre JP, et al. *J Crit Care* 2010;25(4):657.e7-12. PMID 20381293, DOI 10.1016/j.jcrc.2010.02.004（只读摘要，n = 7）：脓毒症合并劇症肝不全，"CRP levels were markedly decreased sometimes reaching undetectable levels"。
- Park WB, et al. *Diagn Microbiol Infect Dis* 2005;51(4):227-30. PMID 15808312, DOI 10.1016/j.diagmicrobio.2004.11.014（只读摘要）：大腸菌菌血症 / E. coli bacteremia 时 CRP 中位数 肝硬変 6.2 mg/dL vs 无肝病 14.6 mg/dL；Child C 感染 5.0 vs 未感染 0.5 mg/dL —— "production is nevertheless maintained even in patients with advanced liver dysfunction"。
- Bota DP, et al. *J Lab Clin Med* 2005;146(6):347-51. PMID 16310518, DOI 10.1016/j.lab.2005.08.005（只读摘要）：感染时最高 CRP 13.9 vs 18.8 mg/dL，差别不显著；不同 Child-Pugh 之间无差别。
- Janum SH, et al. *Scand J Gastroenterol* 2011;46(12):1478-83. PMID 21905978, DOI 10.3109/00365521.2011.615855（只读摘要）：三个 Child-Turcotte-Pugh 等级间 CRP 无差别（p = 0.33）。
- Le Moine O, et al. *J Hepatol* 1994;20(6):819-24. PMID 7930484, DOI 10.1016/s0168-8278(05)80155-2（摘要）：非代償性肝硬変 / decompensated cirrhosis 中 CRP 与 IL-6 只弱相关，"defective acute-phase response"。
- Pieri G, et al. *Ann Gastroenterol* 2014;27(2):113-20. PMID 24733601（综述，PMC 全文）：肝功能越差 CRP 对感染的升幅越低；但肝硬変 病人单核细胞产 IL-6 更多——临床上"同样的感染"不等于"同样的推"。
- Pepys & Hirschfield 2003（PMID 12813013）："Liver failure impairs CRP production"（综述论断，无自带数据）。
- 对骨架的含义：`forward.LIVER_CAPACITY_BY_GRADE` 把等级换成 1、2/3、1/3、0 是等距序数，不是文献数；肝能力为 0 时产量剩几成由肝脏盒的 `liver_residual_at_zero` 决定，Park 2005 提示不应设成 0。

### 4. ステロイド / corticosteroids 是否压低 CRP

**结论：不直接作用在肝细胞上（体外地塞米松单用不影响 CRP，还会放大细胞因子诱导的 CRP）；临床上 CRP 下降更快是因为 IL-6 先降了，停药后 CRP 会反弹。**

- Ganapathi MK, et al. *J Immunol* 1991;147(4):1261-5. PMID 1651357, DOI 10.4049/jimmunol.147.4.1261（摘要）：Hep 3B 细胞，"Dexamethasone alone had no effect on induction of SAA or CRP ... addition of dexamethasone potentiated this response in a dose-dependent manner"。
- Fernández-Serrano S, et al. *Crit Care* 2011;15(2):R96. PMID 21406101, DOI 10.1186/cc10103（PMC 全文，市中肺炎 RCT，n = 56）：メチルプレドニゾロン / methylprednisolone 组 IL-6 中位数 1060 → 40.6 pg/mL（第 1 天），安慰剂 489.7 → 219；"IL-6 and C-reactive protein (CRP) showed a significantly quicker decrease after 24 h"（CRP 只给了相对第 0 天的比值）。
- Kooistra EJ, et al. *Crit Care* 2021;25(1):281. PMID 34353339, DOI 10.1186/s13054-021-03717-z（PMC 全文）："Cessation of dexamethasone ... results in a rebound increase in PCT and CRP levels unrelated to the occurrence of secondary bacterial infections"。
- Pepys & Hirschfield 2003："very few drugs reduce CRP values unless they also affect the underlying pathology providing the acute-phase stimulus"。
- 没取到 CRP 数字：Meijvis 2011（PMID 21636122）、Blum 2015（PMID 25608756）、Torres 2015（PMID 25688779）摘要都没有 CRP 值，全文收费未读。

**给工头的建议（不自己加）：不要加一个作用在肝脏盒上的"ステロイド 输入"。** 如果要管ステロイド，加在推的那一侧：
一个固定接线的"治疗压推"输入（用药期间推乘一个系数，停药后恢复），抗菌薬 / antibiotics 开始后推下降也可以走同一条；
现在的疾病盒只看时间和严重度，治疗效果只能隐含在"典型病程"里，这是第一批骨架的已知短板。

---

## 考题 U1–U10 的出处对照（期望值写死在 `tests/test_units.py`）

| 考题 | 等级 | 期望 | 出处 |
| --- | --- | --- | --- |
| U1 | 硬 | 产量归零后每 19 小时减半（±10%） | Vigushin 1993 PMID 8473487；Pepys 2003 PMID 12813013；StatPearls NBK556083 |
| U2 | 硬 | 健康稳态 < 5 mg/L | StatPearls NBK556083 "below 5 mg/L"（注意 NBK519570 写正常 2–10 mg/L） |
| U3 | 软 | 约 6 小时开始升；5–8 小时翻倍；36–50 小时达峰 | StatPearls NBK431091（6 h、每 8 h 翻倍、36–50 h，引 Pepys 2003）；NBK556083（5–8 h 翻倍）；NBK519570（4–6 h、36–50 h） |
| U4 | 软 | 病毒或轻度 10–40；细菌 40–200；重症细菌 > 200 mg/L | StatPearls NBK556083 |
| U5 | 硬（方向） | 同样的推＋高刹，产量更低 | Enocsson 2009 PMID 19950271（IFN-α 1,000 IU/ml 抑制 CRP 启动子 56%，原代肝细胞证实；体外） |
| U6 | 软 | 活動期 SLE 无感染，CRP 最高 < 10 mg/L | StatPearls NBK519570 "often within normal limits"、正常 2–10 mg/L |
| U7 | 软 | SLE＋細菌感染，峰值 ≥ 40 mg/L | StatPearls NBK519570（hsCRP 升高对感染特异度高）；40 = NBK556083 细菌区间下沿 |
| U8a | 硬 | 中等推＋阻断 = 1，升高量 ≤ 不阻断的 10% | 本文第 2 条 |
| U8b | 硬（方向） | 强推＋阻断 = 1，峰值严格更低 | 本文第 2 条 |
| U8c | 软 | 中等推＋阻断 = 1，峰值 < 30 mg/L | Nagai 2019；Berman 2021 |
| U9 | 软 | 肝能力 1/3 时峰值低于肝能力 1 | 本文第 3 条 |
| U10 | 硬 | 每个盒子网格扫描不违反硬约束 | CEO 任务书「结构规格 · 硬约束」 |

已知的冲突（留给工头 / CEO）：CEO 规格要求"阻断 = 1 时 g 对推的响应接近零"，U10 按此对所有推（0 到 2）都查 ≤ 10%；
而第 2 条文献显示极强的推能冲破阻断。在这套结构里，"冲破"只能理解为"实际阻断 < 1"，结构本身画不出来。
