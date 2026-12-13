# 第五步冻结记录（跑任何病例之前写下）

- bundle_sha256: `67dfae7d92a2f371a14e098ebe4006818717cd4136b38b8561b03f1b82a02bd2`
- 冻结时刻: 2026-12-13 23:0x JST（十个病由填数那场一趟铺完、机械关卡 1191/1191 过、提交 fe39a4a 之后；此前没有在任何病例上跑过这套块）
- 填数对话: 86fcac2c-5575-4991-83b9-0b2548702777（新开、工作目录在仓库外 `~/.yakuai/scratch/vesmed_step5_20261213/fill_ws`，只见规矩、格式、病名单、词表、整套块；对话记录审计：读写全在工作目录内、试过 1 条列目录命令被拒绝表挡掉、0 次网页搜索）
- 一共 1 趟（f1，863 秒）；它自己说整张做完；机械关卡一次过，没有回过话。

| 块文件 | sha256 |
|---|---|
| `v7/blocks/diseases/acute_cholangitis.json` | `26e20a9612a7cd0c6beee5aefab81d5de0dba320582bfa571b89279749aa1498` |
| `v7/blocks/diseases/acute_heart_failure.json` | `264f29b2c793e8262acf499691a7a999ab7e9d979de3874f639c0430f7a2ca3a` |
| `v7/blocks/diseases/aspiration_pneumonia.json` | `265fb26e29cbb02c113bc3e041f1578d99d20de5447676a54fe0436304426c7a` |
| `v7/blocks/diseases/bacterial_pneumonia.json` | `44825513fc130d35a7b546a77c3582396adc68c48d6eb73c404d41e9b682c6e1` |
| `v7/blocks/diseases/covid19_pneumonia.json` | `8cab3c5466aa0477689d25744aec5c69bb560c8f74651af8963836588d910f39` |
| `v7/blocks/diseases/influenza_pneumonia.json` | `82c705d987ee5f636fb39678c92b85bbcda10af562cc63ad372ef249539d0b81` |
| `v7/blocks/diseases/interstitial_pneumonia.json` | `643c9c373ce62d8cbda5c01d5ea1a7a311aa6526ddda8e370b3c376c073f9b6b` |
| `v7/blocks/diseases/legionella_pneumonia.json` | `27a8836152fb029d83f9c674f497ea907f84495b31d9a67f2620f3b66b2a848d` |
| `v7/blocks/diseases/pneumocystis_pneumonia.json` | `dae39c39597d8f642a4e1bf16e1823d4d166aa23f8a26798a0d8f2099061e413` |
| `v7/blocks/diseases/pulmonary_embolism.json` | `6e16840c199bff29e5d4cd6121af36e76e61661f467a902f9f79d5575c7c844e` |
| `v7/blocks/diseases/pulmonary_tuberculosis.json` | `167e495b1afb0d43ee50b3327d5e54cfb63ede4402c2604bdd4b3f539630c860` |
| `v7/blocks/mechanism_block.json` | `2fb09a7b53dba474efc19fc294522d0cf38039c805bee052651290953ea75970` |
| `v7/blocks/patient_block.json` | `46b6d14d67da326dddad02cfbb19c0c616a6418979c77cfa0c3d6ac8ba75f761` |
| `v7/blocks/readout_block.json` | `d5f9638d30e52149eea95638b4e2b556c4bcf4c7849da4d615df5979950335eb` |
| `v7/blocks/state_manual.json` | `044a068986be0755c46f3512a4a89a9dd65e7927d09980f882ccc2dcab39463e` |

填数用的提示（改后原话，冻结后不再动）：

| 文件 | sha256 |
|---|---|
| `v7/step5_ten_diseases_run/prompts/after/f1_prompt.md` | `fde4e0c2f2a87fb6ee3a647b780cb9d3e2ddcb659255eb87f6afe80509ce0312` |
| `v7/step5_ten_diseases_run/prompts/after/卡的格式.md` | `bda6e94050df1094db5b7f37549bcf861ed11edf1849ed840737791252eae4aa` |
| `v7/step5_ten_diseases_run/prompts/after/填数规矩.md` | `485e75a36145998939345b8dd276ed4fe0f2404b97b5bdd00f46ea4d5b704191` |
| `v7/step5_ten_diseases_run/prompts/after/病名单.md` | `65fcabc0ed8fe01c8d3bd928b6adc8fc93e81eccbaf7ed7c130170847bf3bcdd` |
| `v7/step5_ten_diseases_run/prompts/after/词表.md` | `52deb67ee5310157ee5d90305e9161fea3ac9270ea7ee66a1841c1b998880a24` |

入口和引擎代码（看病例时用的就是这一版）：

| 文件 | sha256 |
|---|---|
| `v7/ask.py` | `85dd94d54342a8e121b0722f3f7bb44e9d970992fc11e68f8558891474789628` |
| `v7/mechanical_check.py` | `de7b3682478192bc712b781e41f102373e3db20a549dd4a5018fa94687598187` |
| `v7/medical_expectations.py` | `ad1003a68c5472011d2799e752f4264720f76ddb2ea259ee890cc5939d5bc07a` |
| `v7/engine_inference.py` | `640b0ab85c864b174b9d1ad1ff971ad34dccd9fb42355415fa15d9d9797854ed` |
| `v7/engine_forward.py` | `7c99d053ac53ed98541a9c2ac0b0f24537c1b19ac253fdcd0c654c891fb6337e` |
| `v7/engine_blocks.py` | `d0c788400c316b00e9d0f453a055f402bb180d8a947a061b0e689f88935c7f80` |
| `v7/block_io.py` | `cdad24f4077a91fd35d126ccd5c9138cf574a1765387e7d079ed41d75eabb90c` |

冻结之后才跑病例（原有 6 个练习病例、第四步新收并复核过的 2 例真实病例、自由文字抽取演示）；看到结果后不再改任何块、卡、提示、引擎参数。
