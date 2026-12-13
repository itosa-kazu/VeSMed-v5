# VeSMed V7 接口、架构与评测规格书（Step 1 定稿，2026-12-13）

本规格书依据《VeSMed：定下来的架构和第一步》（含第九节规模与先后要求）编写，在任何新引擎代码动工、任何权重块填数、任何正式考题拆盲之前冻结。**打分式子（第 7 节）拆盲前写死，之后不改。**

---

## 1. 设计目标与顶层约束

1. **统一权重块架构**：取消 V6 中手写的 7 个宿主旋钮、`driver_mode` 分支、闭腔/引流硬编码、6 条固定通道和手写全身读数公式，统一用小型稀疏权重网络块（病人块、病块、机制块、读数块）在共用状态线 $s(t)$ 上运行。
2. **填数方式（成品铁律）**：成品权重一律由模型只凭病名与生理手册直接填数，配合四张探针表迭代 2–4 轮收住；**成品严禁用优化器或病例数据做梯度拟合**。数据拟合仅允许作为「诊断工具」（第 8 节）在练习集上回答「架构装不装得下」与「状态线用几格」，调出的数严格隔离、永不进成品。
3. **规模先行（第九节四条）**：从第 1 天就按最终规模设计——先跑通头 10 病，再扩到 ~100 个临床常见病，再扩到日本医师国家考试出题基准（1,424 种 + ~200 种备注病），引擎测速覆盖 2,000 病（1,000 格）与 20,000 病（1,000 格，10 倍余量）：
   - **格数是参数**：代码任何位置禁止硬编码状态线总格数 $D$。
   - **每块稀疏读写**：块内只存碰到的格编号与对应权重，不存整行零。
   - **机制块按邻近分小块**：不做 $D \times D$ 全连接整表；未来加格即追加新子块，不改旧子块。
   - **倒推按两千病规模两阶段粗筛-细算**：先稀疏指纹粗筛 Top-$K$，再对 Top-$K$ 做完整时间步递推。

---

## 2. 共用状态线 $s(t)$、手册格式与只增不改自检

### 2.1 维度参数与标尺
- 状态向量 $s(t) \in \mathbb{R}^D$，$D$ 为运行时从手册加载的参数（禁止写死常数）。
- **统一度量标尺**：所有格采用一致的非负单极临床标尺：
  - `0.0` = 健康稳态基线；
  - `1.0` = 中度生理激活 / 异常；
  - `2.0` = 危重 / 极重度激活；
  - 数值安全夹断区间：`[0.0, 4.0]`（防止极端双病叠加或异常参数导致浮点溢出）。抑制性生理机制（如干扰素对 CRP 合成的抑制）在状态线上用非负格表示「抑制信号强度」，在下游读取块中通过负权重生效，从而保持全状态线标尺统一。
- **头十个病的格数选择诊断（第二步填数前执行）**：
  - 候选三档：$D \in \{16, 24, 48\}$。
  - 在练习集上按病例分层划出「调参练习子集（约 70%）」与「留出检验练习子集（约 30%，不参与调参）」。
  - 严守第 8 节全部隔离条件，用临时数据拟合诊断分别在 16、24、48 格上量出留出练习子集的主项化验轨迹误差（STE）；取成绩不再显著变好的最小档位作为头 10 病正式格数，记入交回；临时权重全部销毁/隔离，不留用。

### 2.2 填数手册格式（`v7/state_manual.json`）
业主不事前审格子名称，但填数方必须维护机器可读的填数手册，作为跨块对接的标尺契约及后期逐格消融对照表。

```json
{
  "schema_version": "1.0",
  "dt_h": 2.0,
  "max_lag_h": 48.0,
  "scale_anchor": {"healthy": 0.0, "moderate": 1.0, "critical": 2.0, "clip_max": 4.0},
  "slots": [
    {
      "slot_id": 0,
      "hint": "systemic_il6_acute_phase_drive",
      "added_on": "2026-12-13",
      "default_tau_h": 8.0,
      "deprecated": false
    }
  ],
  "block_io_registry": {
    "patient_block": {"write_s0_slots": [0, 1], "h_dim": 8},
    "mechanism_subblocks": [
      {"subblock_id": "mech_inflammation", "read_slots": [0, 1, 2], "write_slots": [0, 1, 3, 4], "lag_reads": []}
    ],
    "disease_blocks": {
      "bacterial_pneumonia": {"read_global_slots": [10, 11], "write_drive_slots": [0, 2, 8]}
    },
    "readout_heads": {
      "serum_crp": {"read_slots": [0, 1], "lag_h": 6.0, "half_life_h": 19.0}
    }
  }
}
```

### 2.3 只许往后加格与不变性自检（Append-Only Invariance）
- **硬规矩**：
  1. `slot_id` 必须是从 `0` 开始连续递增的整数，新格只能追加到末尾（`D -> D + k`）；
  2. 禁止修改已有 `slot_id` 的含义，禁止重排或删除旧 `slot_id`（消融剪枝只设 `deprecated: true` 或运行时置零掩码）。
- **自动化自检协议（`test_append_only_slot_invariance`）**：
  1. 加载当前 $D$ 格手册及全部旧块，在一组覆盖单病、双病、含治疗、含慢病宿主的测试病例上，记录：
     - 每个时间步的全部化验输出 $\mu_i(t)$ 与概率 $p_i(t)$；
     - 通用倒推输出的每个候选对数边际似然 $\ln P(Y \mid d)$ 与后验分布。
  2. 构造扩容后的手册（末尾追加 $k = 8$ 个新格，$D' = D + 8$），旧块文件**一字节不改**（稀疏索引隐式对新格读写权重恒为 `0.0`）。
  3. 逐例重跑前向与倒推，硬断言：
     $$\max |\mu'_i(t) - \mu_i(t)| < 10^{-12}, \quad \max |p'_i(t) - p_i(t)| < 10^{-12}, \quad \max |\ln P'(Y \mid d) - \ln P(Y \mid d)| < 10^{-12}$$

---

## 3. 四种统一形态的权重块接口

### 3.1 公共计算原语：`SparseMLPBlock` 与宿主仿射调制（FiLM）
- 所有块均基于同一套轻量 MLP 原语：
  - 原始输入维数严格 $\le 8$；
  - 隐藏层 1–2 层（宽度由块规格定，隐藏单元匿名，不强行命名），激活函数从 `{"relu", "softplus", "tanh"}` 选；
  - 单块参数量目标：**150–250 个浮点数**（机制块拆成多个子块后，每个子块同样控制在 150–250 参数）。
- **宿主调制向量 $h \in \mathbb{R}^{d_h}$（默认 $d_h = 8$）的仿射乘加（FiLM）**：
  - 标准健康成人约定 $h = \mathbf{0}$；
  - 在任何接受 $h$ 的块（病块、机制子块、读数头）内，对第 1 隐藏层（或输出预激活向量 $a \in \mathbb{R}^{m}$）施加仿射调制：
    $$\gamma(h) = \mathbf{1} + W_\gamma h_S, \qquad \beta(h) = W_\beta h_S, \qquad \tilde{a} = \gamma(h) \odot a + \beta(h)$$
    其中 $h_S$ 是该块声明读取的 $h$ 子集（默认最多取 4 维，无额外偏置，严格保证 $h = \mathbf{0} \Rightarrow \gamma = \mathbf{1}, \beta = \mathbf{0}$，健康基线恒等不变！）。

### 3.2 四种块规格对照表

| 块类型 | 实例数 | 输入（及维数） | 输出 | 稀疏性约束 | 参数量目标 |
|---|---|---|---|---|---|
| **病人块 (`PatientBlock`)** | 全系统 1 个 | 年龄(1)、性别(1)、慢病/既往史特征压缩(4)、推理期个体差异隐格 $z_{\text{host}}$(1–2) $\le 8$ 维；外加病例显式 `baseline_labs` 锚定 | ① 稳态初值 $s_0$（稀疏）；② 宿主调制向量 $h \in \mathbb{R}^8$；③ 个人平时基础化验 $b_{\text{base}}$ | 只写非零 $s_0$ 格与非默认基础项；无慢病且 $z_{\text{host}}=0$ 时 $s_0=\mathbf{0}, h=\mathbf{0}$ | ~200（可拆 2 个小头：宿主态头 + 基础化验头） |
| **病块 (`DiseaseBlock`)** | 每病 1 个（独立隔离填） | ① 病灶内态 $z_k(t) \in \mathbb{R}^2$；② 轻重 $\text{sev}_k$ (1)；③ 距起病对数时间 $\ln(1+\Delta t_{\text{onset}}/24)$ (1)；④ 病因治疗输入 $a_k^{\text{etio}}(t)$ (2)；⑤ 读状态线全身格 (2，如低灌注、粒缺) $\Rightarrow \mathbf{8}$ 维 + FiLM($h$) | ① $z_k(t+\Delta t)$ 递推目标（2 维，起病前门控为 0）；② 稀疏推力 $\Delta u_k(t)$（仅写 `write_drive_slots`，通常 2–6 格）；③ 局部专属输出头（影像/培养/特异抗原等） | 只读 2 格全身态，只写 2–6 格推力，绝不存整行零 | 150–250 / 病 |
| **机制块 (`MechanismBlock`)** | 全系统 1 个（由 $M$ 个并行子块组成） | 每子块读：延迟后状态格 $s_{\text{read}}^{\text{delayed}}$ + 叠加推力 $(\sum_k \Delta u_k)_{\text{read}}$ + 生理类治疗 $a^{\text{phys}}(t)$，**每子块总输入 $\le 8$ 维** + FiLM($h$) | 每子块写状态线上一段 `write_slots` 的目标稳态值，再经指数衰减递推更新 $s(t+\Delta t)$ | 头 10 病拆 3–4 个邻近子块；加格时追加子块、不改旧子块 | 150–250 / 子块 |
| **读数块 (`ReadoutBlock`)** | 全系统 1 个（按化验/体征/症状分轻量读数头） | 每读数头读：相关状态格（含延迟缓冲）+ 读数类治疗信号（如托珠单抗、激素、退热药、ERCP 刺激），**每头总输入 $\le 8$ 维** + FiLM($h$) + 个人基础值 $b_{\text{base},i}$ | 每项同时输出：① 期望轨迹 $\mu_i(t)$（连续项经锁死半衰期积分并截断）；② 出现概率 $p_i(t) \in (0,1)$ | 每读数头仅索引相关 1–6 格；覆盖全词表 281 项 | 15–40 / 读数头（共享全身类汇总 ~1,500–2,500） |

### 3.3 病灶内态 $z_k(t)$ 与状态线 $s(t)$ 的时间递推、延迟缓冲与步长
- **统一时间步长**：$\Delta t = 2.0$ 小时（沿用 `v6/fast_kernel.py:37`）。若未来为超急性病（如过敏性休克、室颤）调整步长，须记录理由并重跑稳定扫描。
- **延迟缓冲（Ring Buffer）**：
  - 引擎维护长度为 $L = \lceil \text{max\_lag\_h} / \Delta t \rceil + 1$（默认 `48h / 2h + 1 = 25` 步）的状态线环形缓冲区 `S_buf[t_step % L, :]`。
  - 对任意声明延迟 $\delta_h$ 的读取端口，取滞后步数 $q = \text{round}(\delta_h / \Delta t)$ 的历史状态 $s(t - q\Delta t)$（$t - q\Delta t < t_0$ 时取 $s_0$）。
- **病灶内态递推（替代 V6 的 `driver_mode` 与闭腔/引流硬编码）**：
  - 当 $t < t_{\text{onset}}$ 时，$z_k(t) = \mathbf{0}, \Delta u_k(t) = \mathbf{0}$；
  - 当 $t \ge t_{\text{onset}}$ 时：
    $$z_k(t + \Delta t) = e^{-\Delta t / \tau_{z,k}} \odot z_k(t) + (1 - e^{-\Delta t / \tau_{z,k}}) \odot \operatorname{MLP}_{z,k}\big(z_k(t), \text{sev}_k, \tau_k, a_k^{\text{etio}}(t), s_{\text{global}}(t); h\big)$$
  - 通过 2 维 $z_k = (z_{k,0}, z_{k,1})$ 自然表达：快速爬坡、自限回落（$z_{k,1}$ 积累免疫清除刹车压低 $z_{k,0}$）、暴露滞后与停药后迁延（$z_{k,1}$ 作为慢释放蓄水池）、闭腔脓肿残存（抗菌药压 $z_{k,0}$ 而不清 $z_{k,1}$，引流清 $z_{k,1}$）。
- **双病叠加**：各活跃病块各自更新 $z_k(t)$，推力按格编号稀疏相加 $\Delta u_{\text{total}}(t) = \sum_{k} \Delta u_k(t)$ 送入同一个机制块；交互完全由机制块权重算出，不写规则。
- **机制块递推**：
  $$s(t + \Delta t) = \operatorname{clip}\Big(e^{-\Delta t / \tau} \odot s(t) + (1 - e^{-\Delta t / \tau}) \odot \sum_{m=1}^{M} P_m^\top \operatorname{SubMLP}_m(\cdot), \; 0.0, \; 4.0\Big)$$
  - **反馈开启规矩**：填完前馈版机制子块并通过零点/归零检查后，反馈边（如低灌注→肝/肾损伤、炎症→凝血消耗、休克→病灶恶化）**先全关，再逐条开、逐条跑稳定扫描**（确保增益裕度不震荡、双病不发散）。

---

## 4. 治疗统一表示（脉冲与阶跃）

所有临床处置统一为带时刻的外部激励信号，**不再混入 `HostModifiers`**：

```json
{
  "treatment_id": "tocilizumab",
  "t_start_h": 12.0,
  "t_end_h": null,
  "waveform": "step",
  "dose_scale": 1.0
}
```

| 治疗类别 | 波形 | 进入的块 | 典型条目与作用位置（全部记进手册） |
|---|---|---|---|
| **病因抗感染/停药** | `step`（可带 `t_end_h`） | 病块 (`a_etio`) | `start_antibiotics`, `start_betalactam_antibiotics`, `start_atypical_coverage`, `start_antivirals`, `stop_suspected_drug`（同时保留耐药/未起效隐分支概率 $p_{\text{eff}}$） |
| **解剖解除/引流** | `step`（解除病灶）+ 可选医源性 `pulse`（读数块） | 病块 (`a_etio`) + 读数块 | `ercp_biliary_drainage`（解梗阻进胆道病块；36h 乳头刺激 `pulse` 进淀粉酶/脂肪酶读数头）、`cholecystectomy_or_gallbladder_drainage`、`source_control_drainage`、`urinary_obstruction_relief`、`valve_surgery` |
| **全身生理支持** | `pulse` 或 `step` | 机制块 (`a_phys`) | `fluid_resuscitation`（脉冲/短阶跃→灌注/容量格）、`vasopressors`（阶跃→血管张力格，不直接清乳酸）、`oxygen_therapy`（阶跃→氧合格）、`start_corticosteroids`（阶跃→压炎症格 + 进 WBC/中性粒读数头诱发脱边缘） |
| **受体阻断/对症** | `step` 或 `pulse` | 机制块或读数块 | `tocilizumab`（长阶跃，从 `HostModifiers` 移出，进 CRP/IL-6 读数头，压 CRP 而病灶继续走）、`antipyretics`（短脉冲，从 `HostModifiers` 移出，压体温读数头） |

---

## 5. 读数块：$\mu(t)$ 与 $p(t)$ 联合输出、半衰期积分与 V6 两毛病根治

1. **半衰期浴缸积分**：
   - 现版 27 项连续化验/生命体征的文献清除半衰期与延迟（`v6/physiology.py:71-102`）原样继承，使用精确零阶保持指数积分（`exact_bathtub_integrate`）。
   - 其余连续词表项（共 $102 - 27 = 75$ 项）均在读数块配置表中显式指定 `(half_life_h, lag_h)`。
2. **根治第七节两处 V6 现存毛病**：
   - **毛病 1（连续局灶项 `lag_h` 未生效）**：V7 读数块对**全部连续项与二值项**在进入半衰期积分前统一经过同一个延迟移位算子（或状态线延迟缓冲），取消全身/局灶双轨代码，彻底消灭死字段。
   - **毛病 2（非对数连续项无上下限截断）**：V7 读数块在反变换回原单位后，对**全部连续项（无论 `log_scale` 为真或假）**统一执行 `np.clip(val, min_val, max_val)`。
   - **上下限 `[min_val, max_val]` 权威来源（写死优先级）**：
     1. 27 项浴缸项直接沿用 `v6/physiology.py:71-102` 的 `BathtubSpec.(min_val, max_val)`；
     2. 为 `vocab/core_vocab.json` 其余 75 个连续项追加只增不改的 `physiological_bounds: [min_val, max_val]` 字段（不修改已有 `id` 含义）；
     3. 若某新增连续项暂缺显式上下限，启用确定性安全回退：对数项 `[max(1e-4, 0.05 * healthy_lo), 50.0 * healthy_hi]`，线性项 `[healthy_lo - 10 * healthy_sigma, healthy_hi + 10 * healthy_sigma]`（物理非负项下限不小于 `0.0`）。
3. **期望轨迹 $\mu_i(t)$ 与出现概率 $p_i(t)$ 的混合观测模型**：
   - **二值项**：读数块输出全身概率 $p^{\text{sys}}_i(t)$，若活跃病块的局部输出头也声称该项则给出 $p^{\text{focal}}_i(t)$，合成：
     $$p_i(t) = \operatorname{clip}\Big(1 - (1 - p^{\text{sys}}_i(t))(1 - p^{\text{focal}}_i(t)), \; 0.005, \; 0.98\Big)$$
   - **连续项**：读数块同时输出受累期望轨迹 $\mu_i(t)$（变换空间 $T_i(\mu_i(t))$）与受累概率 $p_i(t) \in [0.02, 0.99]$。混合似然密度为：
     $$P\big(\mathbf{y}_i \mid \theta\big) = (1 - \varepsilon)\Big[p_i(\theta)\,\mathcal{N}\big(T_i(\mathbf{y}_i);\, T_i(\boldsymbol{\mu}_i(\theta)),\, \Sigma_{\text{aff}}\big) + \big(1 - p_i(\theta)\big)\,\mathcal{N}\big(T_i(\mathbf{y}_i);\, T_i(\mathbf{b}_{\text{base},i}),\, \Sigma_{\text{base}}\big)\Big] + \varepsilon\, P_{\text{outlier}}(\mathbf{y}_i)$$
     - 当做前向点预测时，在变换空间输出混合期望 $T_i(\hat{y}_i(t)) = p_i(t)\,T_i(\mu_i(t)) + (1 - p_i(t))\,T_i(b_{\text{base},i})$，并可同时输出受累分支 $\mu_i(t)$ 与 $p_i(t)$ 供医生参考。
     - 宽尾 $\varepsilon = 0.05$ 遵守报名表合同第 2 条，单条意外异常最多扣有限对数分，杜绝「未声称项扣 74 nats」式的崩塌。

---

## 6. 通用倒推诊断与两千病规模两阶段架构（含粗筛与测速）

彻底移除 V6 中绑定 6 通道的 `channel_organ_fraction_affected`、`(G, 6, T)` 形状假设与规则门槛。

### 6.1 候选隐变量空间
对每个候选病 $d$，展开离散隐变量网格：
$$\theta = \big(\text{onset\_h} \in G_{\text{onset}},\; \text{severity} \in G_{\text{sev}},\; z_{\text{host}} \in G_{\text{host}},\; \text{eff\_mask} \in G_{\text{act}}\big)$$
- 默认网格大小：$n_{\text{onset}} = 4$，$n_{\text{sev}} = 4$（`0.6, 1.0, 1.45, 2.0`），$n_{\text{host}} = 3$（个体差异格 1 维取 `{-1, 0, +1}`；若启用 2 维则用 5 点星型采样而非 $3^2=9$ 笛卡尔积，严防网格爆炸），已发生病因治疗生效/未生效分支至多展开最近 2 项（$\le 4$ 枝）。总格点数 $G \le 4 \times 4 \times 3 \times 2 = 96$（多数单动作病例 $G = 48$）。

### 6.2 面向 2,000 病的两阶段粗筛-细算（Coarse-to-Fine）
1. **阶段 1：稀疏生理指纹粗筛（Coarse Screen，覆盖 $N = 2,000 \sim 20,000$ 病）**
   - **离线/加载期指纹生成**：对每个病块 $d$，用标准健康成人（$h = \mathbf{0}$）、中度严重度（`sev = 1.0`）做一次无治疗前向模拟，在 3 个时间窗（超急性 0–24h、急性 24–96h、亚急性 96–336h）提取该病所有偏离基线超过 $0.3\sigma$ 的连续项偏移向量 $\Delta z_{d,w}$ 与显著激活的二值项概率 $p_{d,w}$，按**词表项倒排稀疏索引**存放（每病平均仅 15–30 个非零项）。
   - **在线粗筛打分**：将病人当前观测的异常向量（只取偏离健康基线的已观测项）与全部 $N$ 个病的 3 窗口稀疏指纹做一次稀疏矩阵-向量乘（匹配加分 + 强矛盾有限折减），每病取 3 窗口最大值作为粗筛上界分 $S_{\text{coarse}}(d)$，保留 Top-$K_{\text{coarse}}$（默认 $K_{\text{coarse}} = 32$）进入阶段 2。
   - **粗筛漏真率（Coarse Miss Rate）量化方法（写死）**：
     $$\text{MissRate}(K) = \frac{1}{N_{\text{in-deck}}} \sum_{c=1}^{N_{\text{in-deck}}} \mathbb{I}\Big[\operatorname{rank}_{\text{coarse}}(d^*_c) > K\Big]$$
     在十病合成互认和练习集上要求 $\text{MissRate}(K=32) = 0\%$；未来扩到 100 病 / 1,424 病时同步报告 $K \in \{16, 32, 64\}$ 的粗筛漏真率曲线与真病中位粗筛排名。
2. **阶段 2：全状态线时序细算（Fine Forward + Bounded Likelihood）**
   - 仅对进入 Top-$K_{\text{coarse}}$ 的候选（加必要时的双病组合 Top-pairs）运行完整状态线递推（跨 $G$ 个网格点向量化，时间循环 $T$ 步）与读数块，按第 5.3 节混合似然计算每个候选的边际对数似然 $\ln P(Y \mid d)$。
   - 开放世界零模型 `__unknown__` 走**同一套机制块 + 读数块**（低秩/稀疏自由推力先验），保证所有在库病与未知病共享同一套生理清除动力学，彻底杜绝无局灶证据时的假加冕。
   - 判决输出 `identified / split / expand_list` 与父组聚合，并由后验分布加权顺推产生未来化验预测轨迹。

### 6.3 计时埋点与第二步假病块三档测速（第九节第 4 条）
- 每次倒推推理强制返回结构化耗时字段：`timing_ms = {"coarse_ms", "fine_forward_ms", "likelihood_ms", "total_ms"}`。
- **第二步引擎搭好、填任何块之前必须完成的假病块测速**：
  - 自动生成随机权重的假病块（与真病块结构、层宽、稀疏写格数 `2–6` 格、局部输出头数完全相同），在标准 10 天病例上量三档单病例端到端用时（报中位数与 P95）：
    1. `10 病 × 24 格`（目标 `< 150 ms`）
    2. `2,000 病 × 1,000 格`（目标 `< 2,000 ms`，其中粗筛 `< 50 ms`）
    3. `20,000 病 × 1,000 格`（10 倍余量，目标 `< 5,000 ms`，其中粗筛 `< 250 ms`）
  - **换实现红线**：若 2,000 病档超过 2.0 s 或 20,000 病档超过 5.0 s，当场优化或把核心递推循环编译至 `rust_core` 原生核，**不留到病多了再改**。

---

## 7. 拆盲前写死的打分式子、对照协议与胜负门槛（第五节第 1 条）

本节公式与 `v7/benchmark_progressive.py` 逐符号一致，拆盲前写死，之后不改。

### 7.1 逐步揭晓切分、晚出结果回报延迟与防泄漏协议（2026-12-13 业主四条裁定定稿）
- **输入窗口与治疗揭示（裁定 B.2）**：
  - 仅暴露可揭晓时刻 $\le \text{cutoff\_day}$（默认 `cutoff_day = 1.0`）的可排名观测、暴露史与已知治疗动作。
  - **主项严格采用 `causal_cutoff` 模式**：不给 `day > cutoff_day` 才开始的治疗；
  - **参考报告并排输出 `--reveal-future-actions` 模式**（提前给出截止日后已执行的治疗），两份并排列出，不混用。
- **晚出结果检查按回报日揭晓（裁定 B.1，两边同一规则）**：
  - 练习病例 JSON 保持原样不修改；新考题整理时推荐对培养等晚出结果项在记录中直接标注结果回报日（`result_day`，或将 `day` 记为结果回报日）。
  - 在对照脚本中，V6 侧与直接问大模型侧共用同一过滤器 `filter_patient_by_result_availability`：
    1. 若病例观测记录显式带有 `result_day`，该条观测的可揭晓时刻为 `result_day`；
    2. 若只记了采样日 `day`，则按下表加上默认回报延迟 `lag_days`，仅当 `day + lag_days <= cutoff_day` 时向两边揭晓：

| 词表项 ID | 検査名（日本語 / English） | 默认回报延迟 (`lag_days`) | 临床依据 |
|---|---|---:|---|
| `blood_culture_positivity` | 血液培養陽性 / Blood culture positivity | `2.0` 天（48h） | 常规血培养阳报与初鉴周期（与 `v6/poker_decision.py` `DELAYED_CULTURE_ITEM_IDS` 对齐） |
| `gram_negative_bacteremia` | グラム陰性桿菌菌血症 / Gram-negative organism in blood culture | `2.0` 天（48h） | 血培养阳报后革兰染色/鉴定周期 |
| `urine_culture_positivity` | 尿培養陽性 / Urine culture positivity | `2.0` 天（48h） | 常规尿培养定量与菌种回报周期 |
| `csf_viral_pcr_positivity` | 髄液ウイルスPCR / CSF viral PCR positivity | `1.0` 天（24h） | 常规外送/批次脑脊液病毒 PCR 回报周期 |

  - 其余床旁迅速抗原（`legionella_urinary_antigen`、`pneumococcal_rapid_antigen`、`respiratory_viral_antigen_or_pcr`）、常规血生化、生命体征、影像与症状体征默认延迟为 `0.0` 天（当日揭晓）。
- **防泄漏硬裁剪**：构造给 LLM 的摘要（`build_clean_vignette`）强制剥离 `paper_diagnosis*`、`target_disease*`、`source_pmcid/pmid/url/doi/title/citation`、`typicality`、`confirmatory_evidence`（及所有 `use_in_ranking: false` 段落）、`treatment_and_outcome`、`outcome`、`quality_warnings` 及所有可揭晓时刻 `> cutoff_day` 的数据。
- **预测目标窗口**：`cutoff_day < day <= horizon_end_day`（默认 `horizon_end_day = 7.0`）的全部词表连续数值观测 `(item_id, day)`（同项每 0.5 天桶去重取最晚值）。
- **名单外病例范围与统一标法（裁定 B.3 & 标法统一）**：
  - 考场中所有病例（名单内与名单外）给两侧的输入/提示格式完全同构，绝不通过去掉预测项向模型泄露「此例在名单外」；
  - **打分时，主项 STE 严格只计算名单内病例（`condition == "full_deck"` 且真病在名单内）**；名单外病例只计入第二项「都不像」正确拒答率，不计入主项 STE；
  - V6 侧与直接问大模型侧的 JSON/Markdown 输出统一用字符串 `"OUT_OF_DECK"` 标识名单外病例真病。
- **双口径并报**：
  - **主口径**：27 项共享浴缸连续项（`BATHTUB_ITEM_IDS`）；
  - **全量参考口径**：词表全部 102 项连续项。

### 7.2 主项打分公式：标准化轨迹误差（Standardized Trajectory Error, STE）
对词表项 $i$，定义变换 $T_i(x)$（`log_scale=True` 时 $\ln(\max(x + \text{offset}_i, 10^{-6}))$，否则 $x$）与生理尺度 $\sigma_i = \text{item.healthy\_sigma()}$（健康范围宽度的 $1/4$，见 `vocab/vocab.py:47-52`）：
1. **单点误差**：
   $$e_{c,i,t} = \frac{|T_i(\hat{y}_{c,i,t}) - T_i(y_{c,i,t})|}{\sigma_i}$$
   若某一方漏填或输出不可解析/非正对数数值，记入缺失率并在误差计算中以健康中位数 $T_i(\text{healthy\_mid})$ 替代计罚分（同时单列仅有效点误差与覆盖率，防跳题刷分）。
2. **层级等权聚合（防密集采血单例垄断全集；仅对名单内病例聚合）**：
   $$\bar{e}_{c,i} = \frac{1}{|T_{c,i}|} \sum_{t \in T_{c,i}} e_{c,i,t}, \qquad E_c = \frac{1}{|I_c|} \sum_{i \in I_c} \bar{e}_{c,i}, \qquad \bar{E} = \frac{1}{N_{\text{in-deck}}} \sum_{c \in \mathcal{C}_{\text{in-deck}}} E_c$$
3. **临床直观辅指标**：
   - 对数项几何倍数中位误差 $\text{GMFE} = \exp(\operatorname{median}|\ln \hat{y} - \ln y|)$；
   - 方向命中率 $\text{DirAcc}$：对早期有观测且后期变化 $|T_i(y_t) - T_i(y_{t_0})| \ge 0.5\sigma_i$ 的点，预测变化方向与真实方向一致的比例。

### 7.3 第二项打分公式：名单外拒答与不误拒（完整名单 + 拿掉答案）
- **条件 A（`full_deck`）**：完整候选名单（加 `none_fit` / `__unknown__`）。对真病在名单内的病例计误拒答率 $\text{FPR}_{\text{reject}}$（以及 Top-1 命中率、假加冕率）。
- **条件 B（`leave_one_out` + 天然名单外病例 `OUT_OF_DECK`）**：对名单内病例删去 `true_leaf` 重跑；对天然名单外病例直接用完整名单跑。计正确拒答率 $\text{TPR}_{\text{reject}}$。
- **净拒答辨别度**：
  $$J_{\text{reject}} = \text{TPR}_{\text{reject}} - \text{FPR}_{\text{reject}}$$

### 7.4 直接问同一大模型的干净会话方式与自身出入（Noise Floor）胜负判定（裁定 B.4）
- **如何开干净新会话**（可替换 `LLMBackend` 接口）：
  1. **正式与练习统一走本机登录的 `agy`（无需 API 钥匙）**：每题（每例 × 每条件 × 每遍）独立启动 `agy -p <prompt> --disable-slash-commands --model gemini-4-neon-high --output-format json`（不带 `--new-project`，在固定的空目录如 `<temp>/vesmed_agy_clean_cwd` 运行且强校验目录为空，防加载仓库 `AGENTS.md`；读写明写 UTF-8；预估命令行超过 `28,000` 字符时自动切 `--input-format stream-json --output-format stream-json` 经 UTF-8 stdin 零截断传递）；解析顶层 `response` 字段，强制审计 `tool_calls` / `tool_uses` / `denied_actions` 均为空（出现即作废并记录）；连续失败 3 次即中止并返回非零退出码，存在任何失败时报告第 1 行明写失败数。
  2. **离线可审计与增量重问链路（`export_prompts`、`file_replay`、`partial_replay`、`agy_reask_missing`）**：支持按 `prompt_sha256` 逐字比对，未变提示直接重放，变动提示仅导出或仅重问变动子集。
  3. **保留备选 `gemini_api` 接口**（不作为本机默认，仅保留代码兼容性）。
- **重复询问与噪音底（$R \ge 2$ 遍）**：
  - 点对点自身轨迹出入 $\Delta_{\text{self}}^{\text{point}}$：对所有无序重复对 $(r_1 < r_2)$ 计算 $|T_i(\hat{y}^{(r_1)}_{c,i,t}) - T_i(\hat{y}^{(r_2)}_{c,i,t})| / \sigma_i$，按与 STE 相同的层级聚合。
  - 轮次总分极差 $\Delta_{\text{self}}^{\text{score}} = \max_r \bar{E}_{\text{LLM}}^{(r)} - \min_r \bar{E}_{\text{LLM}}^{(r)}$。
  - **主项噪音底**：$\tau_{\text{traj}} = \max(\Delta_{\text{self}}^{\text{point}}, \Delta_{\text{self}}^{\text{score}})$。
    - **WIN**：$\bar{E}_{\text{LLM}} - \bar{E}_{\text{sys}} > \tau_{\text{traj}}$；
    - **LOSS**：$\bar{E}_{\text{sys}} - \bar{E}_{\text{LLM}} > \tau_{\text{traj}}$；
    - **TIE_WITHIN_LLM_VARIANCE**：$|\bar{E}_{\text{LLM}} - \bar{E}_{\text{sys}}| \le \tau_{\text{traj}}$。
  - **第二项噪音底**：$\tau_{\text{reject}} = \max(\text{FlipRate}_{\text{reject}}, \Delta_{\text{self}}^{J})$，其中 $\text{FlipRate}_{\text{reject}}$ 为同一题两遍之间 `none_fit` 决策翻转的比例。
    - **WIN**：$J_{\text{reject}}^{\text{sys}} - \bar{J}_{\text{reject}}^{\text{LLM}} > \tau_{\text{reject}}$ **且** $\text{FPR}_{\text{reject}}^{\text{sys}} \le \overline{\text{FPR}}_{\text{reject}}^{\text{LLM}} + \tau_{\text{reject}}$（防「只是更爱拒答」）。

---

## 8. 填数验证协议：四张探针表、对照实验与数据调权重诊断记录

### 8.1 每填一块必看的四张探针表（`v7.validate_block` 自动化输出）
1. **表 1（轻/中/重 × 0–14 天轨迹表）**：`severity ∈ {0.6, 1.0, 1.8}` 在 `day ∈ {0, 0.5, 1, 2, 3, 5, 7, 10, 14}` 上输出关键状态格与核心化验 $\mu(t), p(t)$，检查起病爬坡、峰值合理性、器官半衰期滞后顺序（WBC/体温先于 CRP，AST 先于 ALT，ALT 先于 ALP/GGT）。
2. **表 2（治疗对照表）**：固定中度病例，分别对比「无治疗」vs「Day 1 开有效抗菌药 / 补液 / 升压药 / 托珠单抗」的 Day 1, 2, 3, 5, 7 轨迹，检查核心教科书现象（如托珠单抗压住 CRP 而体温/病灶仍进展；升压药抬高 SBP/MAP 而乳酸不随升压药凭空归零；有效抗菌药后 CRP 可惯性滞后 12–24h 再回落）。
3. **表 3（宿主压力表）**：固定中度病例，对比「标准 40 岁健康成人」vs「85 岁高龄 / 代偿与失代偿肝硬化 / CKD 与维持透析 / 粒细胞缺乏」，检查高龄发热钝麻、肝硬化 CRP 上升受限、CKD 基础肌酐上移与排泄变慢、粒缺时 WBC 不升反低且病灶易恶化。
4. **表 4（稳定性与边界扫描表）**：
   - 健康零点（无病灶、标准成人）：14 天全程状态线恒为 `0.000`，所有读数恒为基线；
   - 病愈归零（解除病灶后 14 天）：所有急性状态格衰减至 `< 0.05`；
   - 双病叠加稳定性（所有病对 × 轻/中/重）：14 天全程无 NaN、无振荡发散、状态格不锁死上限。

### 8.2 两个方法论对照实验
- **两场互不相看各填一遍**：由两场完全独立的会话共享同一份手册各填一遍同一块（如细菌性肺炎或机制子块），对比两版在表 1–4 上的最大曲线偏差 $\max |\mu^{(A)} - \mu^{(B)}|$ 和练习集 STE/拒答成绩。若两版一致，仅能排除「本次偶然填歪」，不能排除架构或同模型共同盲区。
- **A/B 匿名对照实验**：
  - A 组：填病块一方阅读完整 `state_manual.json`；
  - B 组：填病块一方只知道总格数 $D$ 与 `0/1/2` 标尺，看不到格义描述，只能通过调用机制块+读数块的黑箱探针（给 $\Delta u$ 看化验曲线）摸着填；
  - 在十病合成互认率（叶层/父组认回 + 删父组拒答）和旧校准病例集上并排对比两组通过率与填数轮次。

### 8.3 拿数据调权重诊断记录本格式（`v7/diagnostics_weight_fit_log.jsonl`）
每次使用数据拟合做容量/格数诊断（第五节第 3 条、第九节第 1 条），必须追加一条 JSONL 记录，并将临时拟合权重放入隔离目录 `v7/_diagnostic_quarantine/`（严禁被生产引擎加载）：

```json
{
  "entry_id": "DIAG-20261214-001",
  "date_utc": "2026-12-14T08:00:00Z",
  "purpose": "slot_dim_selection_16_24_48 | capacity_diagnosis",
  "state_dim_tested": 24,
  "train_practice_cases": ["PNEUMONIA_BACTERIAL_CAP_PMC13402538", "..."],
  "val_holdout_practice_cases": ["CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482", "..."],
  "blocks_tuned": ["mechanism_subblock_inflammation", "readout_block"],
  "metrics_train": {"ste_bathtub": 0.62, "dir_acc": 0.81},
  "metrics_val_holdout": {"ste_bathtub": 0.78, "dir_acc": 0.76},
  "conclusion": "24 slots improves val_holdout STE over 16 slots by 0.19; 48 slots gives <0.02 gain -> select D=24.",
  "artifact_quarantine_path": "v7/_diagnostic_quarantine/DIAG-20261214-001.npz",
  "verified_not_in_production": true,
  "production_weights_sha256_before_and_after_match": true
}
```

---

## 9. 病例 JSON 格式兼容性说明（给工头整理新考题用）

- **完全沿用现有病例 JSON 格式**（同 `research/infection_family/cases/*.json`、`research/liver_slice/cases/*.json`）：`demographics`、`symptom_onset_day`、`lab_trajectories`、`observations`、`imaging`、`exposures`、`actions`、`confirmatory_evidence (use_in_ranking: false)`、`treatment_and_outcome (use_in_ranking: false)`。
- **两项向后兼容的推荐约定（可选，不破坏 V6 加载器）**：
  1. **平时基础化验（可选）**：若原文献交代了患者发病前的平时基线化验（例如基础肌酐 1.8 mg/dL、平时血小板 8 万），可放入顶层可选字段 `"baseline_labs": [{"axis_id": "serum_creatinine", "value": 1.8, "unit": "mg/dL", "source_text_value": "..."}]`。冻结 V6 不读该字段（安全忽略），V7 病人块将直接读取它作为个人平时基线 $b_{\text{base}}$。
  2. **真值与考题文件分离**：正式考题的 `true_leaf` / `true_parent` / `cutoff_day` / `horizon_end_day` 放在考题目录外部的独立 `manifest.json` 中，病例 JSON 正文不放 `benchmark_true_leaf` 且所有诊断字段均会被 `build_clean_vignette` 严格剥离。
