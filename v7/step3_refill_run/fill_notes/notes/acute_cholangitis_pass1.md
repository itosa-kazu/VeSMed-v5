# 急性胆管炎 / Acute cholangitis（`acute_cholangitis`）第一趟重填改动记录

> 对照 `materials/acute_cholangitis.md`（最新共享三块、`state_manual.json`、重合格别的病卡 `bacterial_pneumonia`）与 `textbook/acute_cholangitis.md`（Tokyo Guidelines 2018 [TG18] 轻/中/重分级及 2×2 治疗反应）逐项重定。
> 本趟仅改动 `blocks/diseases/acute_cholangitis.json`，未改动共享三块或其他病卡。
> 改动总数：**65 个已有参数改动 + 新增 `du[9]` (`vq_shunt_hypoxemia`) 输出行 10 个元素（其中 1 个非零权重 `1.35`）= 66 处有效数值变更**（含新增 0 占位共 75 个数组元素）；`n_params` 由 `303` 更新为 `313`，`write_drive_slots` 增写格 9。

---

## 1. 结构与时间常数变动

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| — | `write_drive_slots` | `[0,1,2,5,12,13,14,23]` → `[0,1,2,5,9,12,13,14,23]` | 新增格 9（`vq_shunt_hypoxemia`）仅由重症折点 `h7` 驱动，使 Grade III 急性閉塞性化膿性胆管炎 / AOSC 符合 TG18 重症呼吸标准（`PaO2/FiO2 < 300`，肺外 ARDS），同时保持 Grade I/II 肺氧合完全正常以区别于肺炎。 |
| — | `n_params` | `303` → `313` | 新增 `core_net` 第 6 输出行（9 个权重 + 1 个偏置 = +10 参数）后的参数总数同步更新。 |
| 1 | `tau_z_h[1]` | `10.0` → `8.0` | 機械的胆道閉塞 / mechanical biliary obstruction (`z1`) 起病 12–24h 内迅速升高胆道内压（吻合 AST/ALT 早期スパイク与 T-Bil 12–24h 起升），且 ERCP 胆道ドレナージ / biliary drainage 后 12–24h 内快速减压，使退热与降压速度合乎 `textbook/acute_cholangitis.md` §2.1。 |

---

## 2. `core_net` 隐藏层权重与偏置（`weights[0]`、`biases[0]`、`film_w_gamma`）（14 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 2 | `core_net.weights[0][5][1]` | `0.42` → `-0.42` | **核心药理修正**：旧版 `h5` 对 `z1` 取正权 `+0.42`，导致胆道閉塞越重抗菌薬抑菌越强（违背胆道药理）；改为 `-0.42` 后，胆道内压越高抗菌薬胆汁移行越受阻，Grade I 仅用抗菌薬反应良好，Grade II 部分受抑但迁延，Grade III 无ドレナージ则难治。 |
| 3 | `core_net.weights[0][5][2]` | `0.25` → `0.0` | 同上，去除重症度 `sev` 越大反而增强抗菌薬抑菌的反生理正向项。 |
| 4 | `core_net.weights[0][5][4]` | `2.2` → `0.95` | 配合 `biases[0][5] = 0.0`，使 `h5 = relu(0.95*a0 - 0.42*z1)` 在无抗菌薬（`a0=0`）时严格为 0，在 ERCP 减压后（`z1→0`）发挥全部杀菌力 `0.95`。 |
| 5 | `core_net.biases[0][5]` | `-2.2` → `0.0` | 与上述 `h5 = relu(0.95*a0 - 0.42*z1)` 形式配套。 |
| 6 | `core_net.weights[0][6][1]` | `0.75` → `0.7` | 与新版 `serum_ast`/`serum_alt` 读数标尺匹配，控制急性結石嵌頓早期肝細胞逸脱スパイク幅度。 |
| 7 | `core_net.weights[0][6][3]` | `-0.3` → `-0.65` | 旧版 `-0.3*tau_log` 在 72h（`tau_log=1.39`）仍无法关闭 `h6`，导致“一過性早期スパイク”持续数日；改为 `-0.65` 使スパイク在 12–36h 达峰、48–72h 消退，合乎教科书二相性动态。 |
| 8 | `core_net.weights[0][7][0]` | `0.45` → `0.5` | 重症胆道静脈逆流 / cholangiovenous reflux 折点 `h7` 由感染 `z0` 与闭塞 `z1` 等权协同驱动。 |
| 9 | `core_net.weights[0][7][1]` | `0.45` → `0.5` | 同上，与 `z0` 协同构成胆道内压 + 细菌负荷相乘触发的 AOSC 阈值。 |
| 10 | `core_net.biases[0][7]` | `-0.85` → `-1.15` | 将 AOSC 胆道静脈逆流サージ阈值上移至 Grade II–III 交界（Mild=0，Moderate≈0.025，Severe=0.71），避免中等度 Grade II 过早触发敗血症性ショック。 |
| 11 | `core_net.film_w_gamma[2][0]` | `0.1` → `0.14` | 肝硬変 / cirrhosis（`h[1]`）患者胆道感染 `z0` 播散与菌血症风险更高。 |
| 12 | `core_net.film_w_gamma[2][1]` | `0.08` → `0.1` | 高齢虚弱 / geriatric frailty（`h[4]`，TG18 将 ≥75 歳列为 Grade II 危险项）加重胆道感染负荷。 |
| 13 | `core_net.film_w_gamma[3][0]` | `0.12` → `0.1` | 肝硬変 / cirrhosis 对胆汁排泄停滞 (`z1`) 的轻度放大维持适中，避免机械闭塞过度失真。 |
| 14 | `core_net.film_w_gamma[7][0]` | `0.06` → `0.12` | 肝硬変 / cirrhosis 显著提高胆道静脈逆流向重症敗血症性ショック进展的风险。 |
| 15 | `core_net.film_w_gamma[7][1]` | `0.06` → `0.12` | 高齢虚弱 / geriatric frailty（`h[4]`）显著提高 AOSC 与重症臓器障害进展风险。 |

---

## 3. `core_net` 输出层权重与偏置（`weights[1]`、`biases[1]`）（27 个旧值改动 + 新增 `du[9]` 行 10 元素 [1 非零]）

> 注：因在输出索引 6 处插入 `du[9]` (`vq_shunt_hypoxemia`)，原输出行 6–9（`du[12], du[13], du[14], du[23]`）顺延为新输出行 7–10。下表标明新路径及旧路径对照。

| # | JSON 路径（新 / 旧） | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 16 | `core_net.weights[1][0][1]` | `-0.3` → `-0.25` | 令重症（`sev=1.8`）稳态 `z0` 达 ~1.92，与手册重症标尺 `2.0` 对齐。 |
| 17 | `core_net.weights[1][0][3]` | `0.25` → `0.3` | 机械胆道閉塞 `z1` 持续促进胆汁内细菌繁殖与逆流，略加强 `z1 → z0` 耦合。 |
| 18 | `core_net.weights[1][0][4]` | `-1.5` → `-0.6` | **核心治疗修正**：旧 `-1.5` 使仅做 ERCP ドレナージ而无有效抗菌薬覆盖（`a0=0, a1=1`，如 ESBL / *Pseudomonas* 非カバー）时重症感染亦完全归零；改 `-0.6` 后，单做 ERCP 可解除闭塞并压低半数感染，但 Grade II/III 仍残留 `z0≈0.25–0.78`，需与有效抗菌薬（`a0=1`）联用方完全寛解。 |
| 19 | `core_net.weights[1][1][1]` | `-0.48` → `-0.45` | 令重症（`sev=1.8`）稳态机械闭塞 `z1` 达 `1.80`。 |
| 20 | `core_net.weights[1][1][4]` | `-3.5` → `-3.0` | ERCP ドレナージ（`a1=1`）仍可在所有重症度下将 `z1_target` 彻底压至 `0.0`（`1.80 - 3.0 < 0`）。 |
| 21 | `core_net.weights[1][2][2]` | `0.56` → `0.72` | 消除旧版中等度 CRP 偏低（10.7 mg/dL），与 `bacterial_pneumonia` 处于同一格尺（Grade I ~4.4、Grade II ~11–13、Grade III ~32 mg/dL）。 |
| 22 | `core_net.weights[1][2][3]` | `0.06` → `0.08` | 胆道闭塞炎症对全身 IL-6 (`du[0]`) 的轻度协同贡献。 |
| 23 | `core_net.weights[1][2][8]` | `-0.22` → `-0.16` | 避免重症（`sev=1.8`）`du[0]` 被饱和刹车压得过低（旧版重症 CRP 仅 ~20 mg/dL，现达 ~32 mg/dL，合乎教科书 20–38 mg/dL）。 |
| 24 | `core_net.weights[1][3][2]` | `0.9` → `0.82` | 计入 `mech_0` 中 `0.30*s[23]` 叠加，精准落于 TG18 教科书范围：Grade I WBC ~13k / PCT ~1.3、Grade II WBC ~17k / PCT ~4.8、Grade III WBC ~23.5k / PCT ~34 ng/mL。 |
| 25 | `core_net.weights[1][3][3]` | `0.08` → `0.06` | 同上，使 `du[1]` 以感染負荷 `z0` 为主导。 |
| 26 | `core_net.weights[1][3][8]` | `-0.14` → `-0.12` | 与 `du[1]` 主权重微调同步。 |
| 27 | `core_net.weights[1][4][2]` | `0.85` → `0.8` | 配合新版 `mech_0`（`0.55*s[0] + 0.80*du[2]`），使体温精确落于 Grade I ~38.4°C、Grade II ~39.2°C（≥39°C）、Grade III ~40.1°C。 |
| 28 | `core_net.weights[1][4][8]` | `-0.14` → `-0.12` | 与 `du[2]` 同步微调重症刹车。 |
| 29 | `core_net.weights[1][5][2]` | `0.32` → `0.04` | `mech_1` 已由発熱 (`0.20*s[2]`) 与血管透過性 (`0.35*s[4]`) 自动产生有效循環血漿量不足 `s[5]`，旧版 `0.32*z0 + 0.16*z1` 重复叠加导致 Grade II 即出现过高乳酸；缩减轻中度直接驱动。 |
| 30 | `core_net.weights[1][5][3]` | `0.16` → `0.04` | 同上，避免軽〜中等症因重复叠加脱水驱动造成过早低灌流。 |
| 31 | `core_net.weights[1][5][7]` | `0.0` → `0.28` | 将明显呕吐/第三间隙漏出性低容量集中于重症 AOSC 折点 `h7`，使 Grade III 充分出现休克与腎前性/敗血症性 AKI。 |
| 32 | `core_net.weights[1][5][8]` | `-0.06` → `0.0` | 轻中度权重已大幅下调，无需负向饱和刹车。 |
| 33 | `core_net.weights[1][6][7]`（新增行 `du[9]`；其余 8 权及 `biases[1][6]` 为 `0.0`） | 无 → `1.35`（新增 10 元素） | 仅在重症 AOSC 折点 `h7` 激活肺外 ARDS 驱动 `du[9]`，使 Grade I/II 保持 `SpO2 97% / P/F >440`（无肺炎表现），Grade III 出现 `SpO2 ~91% / P/F ~294 < 300`（TG18 重症呼吸标准）。 |
| 34 | `core_net.weights[1][7][2]`（旧 `[6][2]`） | `0.15` → `0.05` | 计入新版 `serum_ast`/`serum_alt` 标尺（`s12=1→170, 2→850`）及 `mech_3` 已有 `0.45*s[6]+0.28*s[13]+0.25*s[14]`，避免中等症 AST/ALT 虚高至 1,500 U/L。 |
| 35 | `core_net.weights[1][7][3]`（旧 `[6][3]`） | `0.36` → `0.12` | 同上，使急性嵌頓早期スパイク（`h6`）达 ~650 U/L，72h 持续期回落至 ~440 U/L（合乎教科书 150–500 U/L），Grade I 约 120–160 U/L。 |
| 36 | `core_net.weights[1][8][2]`（旧 `[7][2]`） | `0.1` → `0.08` | 计入 `mech_3` 中 `0.30*s[14] → s[13]` 及新版 T-Bil/ALP 读数头，微调感染项对胆汁うっ滞的贡献。 |
| 37 | `core_net.weights[1][8][3]`（旧 `[7][3]`） | `1.05` → `0.88` | 计入 `mech_3` `0.30*s[14]` 叠加后，使胆汁うっ滞精确对应 Grade I T-Bil ~2.8 / ALP ~260、Grade II T-Bil ~5.5（≥5.0）/ ALP ~475、Grade III T-Bil ~12.6 / ALP ~1,020。 |
| 38 | `core_net.weights[1][9][2]`（旧 `[8][2]`） | `0.55` → `0.42` | 配合 `mech_5` 的 `0.65*s[14] → s[23]`，使 Grade I `s[14]≈0.60`、Grade II `s[14]≈1.02`（正好对齐手册 `1=RUQ痛・胆管炎`），避免 Grade I/II 假性休克。 |
| 39 | `core_net.weights[1][9][3]`（旧 `[8][3]`） | `0.5` → `0.32` | 同上，避免闭塞单独过度推高 `s[14]`。 |
| 40 | `core_net.weights[1][9][7]`（旧 `[8][7]`） | `0.15` → `0.55` | 重症 AOSC（`h7=0.71`）时胆道壁化膿炎症剧增，将 `s[14]` 精准推至 `2.00`（手册 `2=化膿性胆管炎`）。 |
| 41 | `core_net.weights[1][10][2]`（旧 `[9][2]`） | `0.55` → `0.0` | **核心防重复计入修正**：旧卡隔离填写时未见 `mech_5` 已有 `0.65*s[14] → s[23]`，叠加 `0.55*z0` 导致 Grade II 菌血症飙至 1.64 并误触发敗血症性ショック（SBP 85）；现轻中度菌血症由 `mech_5` 经 `s[14]` 自然生成（Grade I `s[23]≈0.39`、Grade II `s[23]≈0.69`，SBP ~99 / MAP ~74 无休克）。 |
| 42 | `core_net.weights[1][10][3]`（旧 `[9][3]`） | `0.1` → `0.0` | 同上，去除机械闭塞在无 AOSC 逆流阈值下直接写菌血症的重复项。 |
| 43 | `core_net.weights[1][10][7]`（旧 `[9][7]`） | `0.32` → `0.95` | 将直接 `du[23]` 集中于重症胆道静脈逆流サージ `h7`，使 Grade III `s[23]` 跃升至 ~1.94（手册 `2=高負荷菌血症`），准确驱动敗血症性ショック（SBP ~71 / MAP ~54）、乳酸 ~7.5、DIC（Plt ~62k）与意識障害（GCS ~11）。 |

---

## 4. `focal_heads` 改动（23 个数）

> 全部局所头的治愈态（`z0=z1=0`）均维持 `b_out = -4.9 ~ -5.1`（`p < 0.008 < 0.01`，遵守手册约束），重点修正旧卡在中等度 Grade II 过饱和（例如 `gram_negative_bacteremia` 高达 84% / 98%、`right_upper_quadrant_pain` 高达 97% / 99.6%，违背 Charcot 3徴完全齐备率仅 25–50% 及血培养阳性率 20–40% 的教科书流行病学）。

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 44 | `focal_heads.biliary_duct_dilation.net.weights[1][0][0]` | `7.8` → `6.8` | 避免中等度结石早期即达 99% 过饱和（微小结石/早期 US 可漏检 5–15%），调整后 Grade II ~95%、Grade III ~99%。 |
| 45 | `focal_heads.biliary_duct_dilation.net.weights[1][0][1]` | `-4.5` → `-4.2` | 同步微调折点后斜率。 |
| 46 | `focal_heads.chills_rigors.net.weights[1][0][0]` | `6.2` → `6.6` | 悪寒戦慄 / chills & rigors 是急性胆管炎最早最特征的症状之一，提高 Grade I 检出率（~55%）。 |
| 47 | `focal_heads.chills_rigors.net.weights[1][0][1]` | `-3.5` → `-4.4` | 配合折点前移，使 Grade II ~91%、Grade III ~98%（Charcot 発熱・悪寒约 80–90%）。 |
| 48 | `focal_heads.chills_rigors.net.biases[0][1]` | `-1.2` → `-1.0` | 将饱和折点移至 `1.0` 处以平滑平台。 |
| 49 | `focal_heads.gram_negative_bacteremia.net.weights[1][0][0]` | `5.4` → `3.9` | 旧版在 Grade II 达 84%、Grade III 达 98% 严重偏高；调整后 Grade I ~10%、Grade II ~44%、Grade III ~81%，严格合乎教科书血培阳性率（总体 20–40%、重症 50–80%）。 |
| 50 | `focal_heads.gram_negative_bacteremia.net.weights[1][0][1]` | `-2.8` → `-1.8` | 与主斜率同步微调重症平台至 ~81%。 |
| 51 | `focal_heads.jaundice.net.weights[1][0][0]` | `6.4` → `5.6` | Charcot 3徴中黄疸 / jaundice 总体约 60–70%（Grade I 轻度胆红素升高多无肉眼黄染），调整后 Grade I ~32%、Grade II ~87%、Grade III ~98%（旧版 Grade II 95% 偏高）。 |
| 52 | `focal_heads.jaundice.net.weights[1][0][1]` | `-3.5` → `-3.0` | 同步微调重症平台。 |
| 53 | `focal_heads.nausea.net.weights[0][0][0]` | `0.45` → `0.5` | 感染/内毒素刺激亦明显引起悪心 / nausea，略提 `z0` 权重。 |
| 54 | `focal_heads.nausea.net.weights[0][1][0]` | `0.45` → `0.5` | 与单位 0 同步。 |
| 55 | `focal_heads.nausea.net.weights[1][0][0]` | `5.6` → `5.5` | 使悪心 / nausea 流行率落于 Grade I ~30%、Grade II ~62%、Grade III ~80%（旧版 84% / 97% 过高）。 |
| 56 | `focal_heads.nausea.net.weights[1][0][1]` | `-3.2` → `-4.2` | 压低高重症区过饱和。 |
| 57 | `focal_heads.nausea.net.biases[0][1]` | `-1.2` → `-0.9` | 折点前移以平滑中等至重症平台。 |
| 58 | `focal_heads.right_upper_quadrant_pain.net.weights[1][0][0]` | `6.8` → `6.2` | 右上腹部痛 / RUQ pain 临床出现率约 70–80%（高龄重症常为无痛性败血症），旧版 97% / 99.6% 过于绝对；调为 Grade II ~86%、Grade III ~92%。 |
| 59 | `focal_heads.right_upper_quadrant_pain.net.weights[1][0][1]` | `-4.0` → `-5.2` | 压低重症平台避免趋近 100%。 |
| 60 | `focal_heads.right_upper_quadrant_pain.net.biases[0][1]` | `-1.2` → `-1.05` | 折点微调至中等度区。 |
| 61 | `focal_heads.right_upper_quadrant_tenderness.net.weights[1][0][0]` | `6.6` → `6.0` | 同上，令右上腹部圧痛 / RUQ tenderness 在 Grade II ~83%、Grade III ~92%（旧版 96% / 99.5% 过高）。 |
| 62 | `focal_heads.right_upper_quadrant_tenderness.net.weights[1][0][1]` | `-3.8` → `-4.8` | 压低重症平台避免过饱和。 |
| 63 | `focal_heads.right_upper_quadrant_tenderness.net.biases[0][1]` | `-1.2` → `-1.05` | 与 `right_upper_quadrant_pain` 对齐。 |
| 64 | `focal_heads.vomiting.net.weights[1][0][0]` | `5.2` → `4.8` | 嘔吐 / vomiting 发生率低于悪心 / nausea，调为 Grade I ~14%、Grade II ~57%、Grade III ~74%（旧版 69% / 92% 偏高）。 |
| 65 | `focal_heads.vomiting.net.weights[1][0][1]` | `-3.0` → `-3.6` | 压低重症区过饱和。 |
| 66 | `focal_heads.vomiting.net.biases[0][1]` | `-1.2` → `-1.1` | 同步微调平台折点。 |

---

## 5. 留给下一轮（共享块与其他病卡发现的问题，本趟未改）

1. **`mechanism_block.json` (`mech_3_hepatobiliary`) 中 `s[12] → s[15]` 权重过强且无阈值，导致軽〜中等症 PT-INR 偏高**：
   - 当前 `mech_3` 对 `s[15]`（肝合成能低下 / hepatic synthetic dysfunction）采用 `0.25*s[6] + 0.50*s[12] + 0.15*s[13]`（零阈值），且 `readout_block.json` 的 `prothrombin_time_inr` 再叠加 `0.714*s[20]`。
   - 结果在急性胆管炎 Grade I（`s[12]≈0.6, s[13]≈0.8, s[20]≈0.36`）时 `PT-INR` 会被推到 ~1.35（教科书 Grade I 应为 `1.0–1.15`），Grade II 甚至接近 `1.65–1.75`（超过 TG18 Grade III 阈值 `>1.5`！）。
   - 生理上，急性胆道结石嵌顿引起的一过性 AST/ALT 升高（`s[12] ≈ 0.5–1.0`）并不立即引起肝合成衰竭（急性肝不全/合成障碍需大块肝坏死或持续严重休克/胆汁淤积）。建议下一轮共享块审校时给 `mech_3` 的 `s[15]` 加上阈值或将 `s[12] → s[15]` 从 `0.50` 降至 `~0.25–0.30`。
2. **`mechanism_block.json` (`mech_1_hemodynamics`) 中 `s[4], s[5] → s[6]` 在中等度伴轻度低血压时乳酸略偏高**：
   - 在 Grade II 急性胆管炎（SBP ~100 mmHg、`s[4]≈0.77`、`s[5]≈0.64`）时，`mech_1` 算出 `s[6] ≈ 0.72` → 乳酸 ~2.7–2.8 mmol/L，略高于教科书无休克 Grade II 范围（`1.5–2.5 mmol/L`）。下一轮可结合 `courses/` 模拟曲线检验是否需将 `mech_1` 自己調節阈值 `biases[0][2]` 由 `-0.22` 微调至 `-0.30` 左右。
3. **`bacterial_pneumonia.json` 的 `focal_heads` 激活与数值待下一趟统一核对**：
   - 在第 4 段对比中看到 `bacterial_pneumonia` 全部局所头使用 `tanh` 且未对齐新版共享头，留待下一趟单卡审校 `bacterial_pneumonia` 时处理。

---

## 6. 拿不准的地方

1. **局所二值头与共享读数头的合成方式**：`biliary_duct_dilation`、`chills_rigors`、`gram_negative_bacteremia`、`jaundice`、`right_upper_quadrant_pain`、`right_upper_quadrant_tenderness` 同时存在于本卡 `focal_heads` 和共享 `readout_block.json` 中。若引擎采用概率取并（`1 - (1-p_shared)(1-p_focal)`）或 logit 相加，双头叠加后 Grade II 的阳性率可能略高于单头估算值；待看 `courses/` 体检表后再决定是否进一步收敛局所头或共享头权重。
2. **Grade II 胆管炎仅用抗菌薬（`a0=1, a1=0`）时的残余感染强度**：当前设计使 Grade I 抑制 ~92%、Grade II 抑制 ~39%、Grade III 抑制 ~10%。临床上部分 Grade II 胆管炎在早期强效广谱抗菌薬下可暂时部分退热（24–48h 内不完全缓解，需早期 ERCP），39% 的部分抑制是否恰到好处，需看模拟曲线上体温 / WBC / CRP / T-Bil 在 `a0=1, a1=0` 下的分叉形态确认。
3. **急性胆管炎合并胆石性膵炎 / gallstone pancreatitis（约 10–20%）**：当前 24 格状态线和读数头未设血清アミラーゼ / amylase・リパーゼ / lipase，故本卡未建膵炎分支。
4. **重症胆管炎（`sev=1.8`）下 `du[9]`（肺外 ARDS）的精确幅值**：当前设为 `1.35 * h7`（`h7≈0.71` → `du[9]≈0.96` → `s[9]≈0.86` → `P/F ≈ 294`），刚好跨过 TG18 Grade III `<300` 线且远轻于重症肺炎；需在模拟中确认高龄/肝硬変（`h7` FiLM `+0.12/+0.12`）叠加后不会使胆管炎低酸素血症过重而混淆肺炎鉴别。
