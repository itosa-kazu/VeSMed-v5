# VeSMed V7 状态线格数三档（16 / 24 / 48）容量诊断报告

- 生成时间 (UTC)：`2026-12-13T00:52:19Z`
- 参与调共享块（Train，3 例）：`PNEUMONIA_BACTERIAL_CAP_PMC13402538, CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482, DILI_AZITHROMYCIN_PMC13578465`
- 留出不调共享块（Val，2 例）：`PNEUMONIA_VIRAL_COVID19_PMC7008073, PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164`（仅用 Day ≤ 1 化验配自身病块与隐变量，再用 Day > 1 真实化验算 STE）
- 优化器：纯 NumPy 手写 `SPSA + Adam`（Train `180` 步，Val `90` 步/例）
- 拟合权重隔离目录（仓库外）：`C:\Users\wangw\.yakuai\scratch\vesmed_step2_20261213\diag_out` | 成品指纹未变校验：`True`
- 结论：`Holdout val future STE across dims=[16, 24, 48]: {16: 2.5604, 24: 2.5571, 48: 2.4042}; min_val_dim=48, plateau_selected_dim=48 (tolerance 0.05 STE). Note: only 5 in-deck cases (3 train / 2 holdout val); confidence is low-to-moderate and serves as an engineering sizing check only.`

## 1. 三档总表

| 格数 D | 机制子块数 | 共享+Train 参数数 | 用时 (s) | Train 全程 STE | Train 未来 STE | **Val 留出早期 STE (Day≤1)** | **Val 留出未来 STE (Day>1)** |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `16` | 3 | 3690 | 71.3 | 4.0731 | 3.4947 | 4.2272 | **2.5604** |
| `24` | 4 | 3950 | 72.3 | 4.0065 | 3.5597 | 4.2752 | **2.5571** |
| `48` | 8 | 4886 | 72.3 | 4.2485 | 3.7144 | 4.0808 | **2.4042** |

## 2. 逐档逐例明细（Day > 1 未来浴缸 STE）

| 病例 | 角色 | D=16 | D=24 | D=48 |
|---|---|---:|---:|---:|
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | Train | 5.6928 | 5.7312 | 5.6524 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | Train | 2.5717 | 2.2378 | 2.2923 |
| `DILI_AZITHROMYCIN_PMC13578465` | Train | 2.2196 | 2.7102 | 3.1985 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | **Val Holdout** | 2.8136 | 2.6419 | 2.7606 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | **Val Holdout** | 2.3072 | 2.4722 | 2.0477 |
