# 第四步冻结记录（跑任何病例之前写下）

- bundle_sha256: `aa01202c4a751b688f034a49d1127aa4d2fda1cbc561ed7366df58cfd2bfa0df`
- 冻结时刻: 2026-12-13 21:16 JST（三张卡凭直觉重填完、提交 ae720bf 之后；此前没有在任何病例上跑过新卡）
- 填数对话: f7a5abc1-b0a5-4cc3-b6df-45ae8eef1e6a（新开、工作目录在仓库外 `~/.yakuai/scratch/vesmed_step4_20261213/fill_ws`，只见规矩、手册、块、`v7.fill_context` 拼的材料；对话记录审计：读写全在工作目录内、0 条命令、0 次网页搜索）
- 改的只有三张病卡；共享三块与手册与第三步冻结（1e4b1876…）逐字节相同。

| 文件 | sha256 |
|---|---|
| `v7/blocks/diseases/acute_cholangitis.json` | `26e20a9612a7cd0c6beee5aefab81d5de0dba320582bfa571b89279749aa1498` |
| `v7/blocks/diseases/bacterial_pneumonia.json` | `92120d313670a6834fd04d7f9880dc4f2d697675bcd26bca65cd13b63505149e` |
| `v7/blocks/diseases/legionella_pneumonia.json` | `05e34af94eaacf442b29be1423d5cdd1fcf153dda4413b62306fc6dbb2948cd7` |
| `v7/blocks/mechanism_block.json` | `b72973710ceec50f02573a1e5c704cb3b0642d4a6f605aee73a57e90695f7087` |
| `v7/blocks/patient_block.json` | `46b6d14d67da326dddad02cfbb19c0c616a6418979c77cfa0c3d6ac8ba75f761` |
| `v7/blocks/readout_block.json` | `a9e432ce26f9833a89e0a4c332dd6b3cfd958360b6229eaae01e94d910f4171d` |
| `v7/blocks/state_manual.json` | `f7ab4ca6fdc856a20d705d18a3f678c2b1573c1b0cf01f9874d051c2c5f4b509` |

填数用的提示（改后原话，冻结后不再动）：

| 文件 | sha256 |
|---|---|
| `v7/step4_intuition_run/prompts/after/card_prompt_template.md` | `9e8c2fc4ed1af000d4e70f9532b44a4016b68d7a0eb95d7aa1ee5196d5232cd0` |
| `v7/step4_intuition_run/prompts/after/g1_prompt.md` | `21beb2ad543cc483a6964fbeed0dbb936112d867f48d124ccb06fa1fce913249` |
| `v7/step4_intuition_run/prompts/after/g2_prompt.md` | `08f27476dfb25df82cdeaab34b76971c03587c89fcc11a8ffa6410e8659c6d17` |
| `v7/step4_intuition_run/prompts/after/g3_prompt.md` | `cde63e61ee17f6126c814efe1889b570e0e80599889105a6c2f60d5025561a38` |
| `v7/step4_intuition_run/prompts/after/填数规矩.md` | `d2c1baf98e8586723cdb117e42451c5d2542fe60ef4ee5c8856cbde18318728c` |

冻结之后才跑病例（原有 6 个练习病例、新找的真实病例）；看到比分后不再改任何块、卡、提示、引擎参数。
