# 第六步之二冻结记录（换版时写下；此前没有在任何病例上跑过这套块）

- bundle_sha256: `d0bcb21e0f17f13437c1a1f0b6a018ab02cae98cbef4871aa8315439dbd98c2d`
- 冻结时刻: 2026-12-14 10:35 JST（Gemini 两趟铺完、机械关卡 3888/3888、tests/v7 64/64、tests/v6 59/59 之后；此前没有在任何病例上跑过这套块）
- 填数对话: 6ca7bf97-f640-4d30-be58-ab528ff43d94（第六步之一出拆法方案的那场，接着做；工作目录在仓库外 `~/.yakuai/scratch/vesmed_step6b_20261214/fill_ws`；只见规矩、格式、病名单、词表、拆法方案、整套块；没见过任何病例或结果）
- 这一张两趟：p3（1718 秒，照方案一口气铺完）、p4（22 秒，只回了两条机械报错原话：词表追加两个新 id 撞旧词别名）。没换场。
- 机械关卡 3888/3888；一格一名只命中 ギラン・バレー症候群（一个病名）。对话审计：读写全在工作目录，这两趟 0 条命令、0 次网页搜索。
- 撤掉的卡（文件删除）：acute_heart_failure（急性心不全）、interstitial_pneumonia（間質性肺炎（薬剤性を含む））。

| 块文件 | sha256 |
|---|---|
| `v7/blocks/diseases/acute_aortic_dissection.json` | `9233a44b76d293b3e5b8930f24fdf8f09822ba7e8a34aa6683f120936eb49874` |
| `v7/blocks/diseases/acute_asthma_exacerbation.json` | `0e2b9715dfbb4c2f70530c06d89ee00aa6c181290c8e7ab40951768a489c2247` |
| `v7/blocks/diseases/acute_bronchitis.json` | `9b748a6ae40d084b177d698cdd68ab6e985d0608c2fda66a2e45bd7591634ae5` |
| `v7/blocks/diseases/acute_cholangitis.json` | `8bfcce44e67c7275632f80e8b11e0d9cee4f937b692785efd74fbb93dfe3944f` |
| `v7/blocks/diseases/acute_eosinophilic_pneumonia.json` | `6a44c9068372babd2afaccdd796c87ec0938a94b51fef5bc3061be5acbdbeb9e` |
| `v7/blocks/diseases/acute_epiglottitis.json` | `9760a2adfb9d8b75c44f8e38d10fa28796b1c395a6de95e34e0c521656cc3d40` |
| `v7/blocks/diseases/acute_exacerbation_of_copd.json` | `34c5e27e2b32d15a03512caf806c07fec04af6519e951d7992fb3ba1c4a15b95` |
| `v7/blocks/diseases/acute_exacerbation_of_ipf.json` | `528ed5d9ce5cf4c75822036940632759ab943a1c0698284ab48b20e9f03fcb9b` |
| `v7/blocks/diseases/acute_hemorrhagic_anemia.json` | `210d82a60652ee93efea4b46d3e1ca57bbebfe90694a83d2b16b09a794fb0921` |
| `v7/blocks/diseases/acute_mitral_regurgitation.json` | `e78157c48d285d4858babcb7de27e7e4741f974b2b7bf9ac2d5ad26b7bff58ab` |
| `v7/blocks/diseases/acute_myocardial_infarction.json` | `931a8d74c206648d17ede2d4d47cee716e406c5e55703af28b7d9e9d3a001e54` |
| `v7/blocks/diseases/acute_myocarditis.json` | `0a746b1dc71d8c3821551013a874234ae982fcb0e081e530df9e8a0ad41f940a` |
| `v7/blocks/diseases/acute_pericarditis.json` | `fb2a53c6dcc68f8d1d91f38cdade06cf9811becded1533f0762e62433316ca38` |
| `v7/blocks/diseases/acute_pyelonephritis.json` | `df28eb9dc800283d5d8e2c4b02fe88d4b52eb37d5c9c2256fe068251b71234fd` |
| `v7/blocks/diseases/anaphylaxis.json` | `dd31f3654d50df76922595beca7b7f9b3a87a5bf1d5b362261c778a6f7cca575` |
| `v7/blocks/diseases/aspiration_pneumonia.json` | `ad752d97805f2e1c2d213096406a60a940eea0ada4441ce00164283bdac4b904` |
| `v7/blocks/diseases/aspiration_pneumonitis.json` | `f696ab13d0274ed6c0281c0b9ca1cbfc8a4c350383c4b9fb71357e378e4695c9` |
| `v7/blocks/diseases/bacterial_pleuritis.json` | `b6ee1be52c0d1bd314974451d82dc77125ab5c63eafc7ad0916d53a631a49dd5` |
| `v7/blocks/diseases/bacterial_pneumonia.json` | `f241b920d2bdac8b30ebcfc3c829ea7073e60513099b2976e668d2fa448fdb21` |
| `v7/blocks/diseases/cardiac_tamponade.json` | `2ed396ac3e64df8efe55d8aace090907c05624dda96a52ee1fd3af6bdf23bfd4` |
| `v7/blocks/diseases/chronic_thromboembolic_pulmonary_hypertension.json` | `d22224bddbd53dfb935b706739e4152cf1fee5effb20242cbaf3af947b379207` |
| `v7/blocks/diseases/complete_av_block.json` | `5575c4d41e19a291be05a0bcd9df2bafb2a903b2d5c72e87902bb629bb6ed4ce` |
| `v7/blocks/diseases/covid19_pneumonia.json` | `9d519050db92a5f0ef76dc76741b08a8af2fb761b03558bf5a389f910a4eb3d5` |
| `v7/blocks/diseases/cryptogenic_organizing_pneumonia.json` | `b716abc5459dc0858ca5445a24043e4a114d58be7ca339dae302b0822d1794cc` |
| `v7/blocks/diseases/ctd_interstitial_lung_disease.json` | `ca564b854ed727d7533836b04a6d4e9cd5cfd84c09fb8af1820d5fa649f94898` |
| `v7/blocks/diseases/decompensated_liver_cirrhosis.json` | `363dd0a60067c96d1189d7283da28fbb8e965aef2d7f64b3907540099e3a40fb` |
| `v7/blocks/diseases/diabetic_ketoacidosis.json` | `c8795aac14b7096308e31000896f55553adb33b44411c918d185723e66f35ae7` |
| `v7/blocks/diseases/diastolic_heart_failure_decompensation.json` | `0fc5260fa3e937f68d46c91299e58c2f2b71f1f7bd1899103ffb650d0ebc420b` |
| `v7/blocks/diseases/diffuse_alveolar_hemorrhage.json` | `6079a424789c8491003641299504bfc94e41f6174be4323a0f89007b414c6dde` |
| `v7/blocks/diseases/dilated_cardiomyopathy_decompensation.json` | `a1316ba2200b5255ec44c2ba9484ffa4bd7c0c1826be1dc5f1d5983aefb703af` |
| `v7/blocks/diseases/drug_induced_pneumonitis.json` | `071fdb9615ddd04b5cd21efbd00a1a41c51f8d67fd06e1327deb4eac2aa9341b` |
| `v7/blocks/diseases/empyema.json` | `ea6eb5a3710bc2687a641480ab0857c433ab6998b34f7426004e21b7f6aac5f1` |
| `v7/blocks/diseases/end_stage_renal_disease.json` | `f3923219f8eba0996671efe1de319460952892921015401071975105ac6b65c4` |
| `v7/blocks/diseases/foreign_body_aspiration.json` | `9de84363daf083ab65aeec0ae30b88bed44232b4bd629b6d18207df3cd1d2f14` |
| `v7/blocks/diseases/guillain_barre_syndrome.json` | `97af22ee28a1a8ce80005a7447ec49ca266c5bf55463ea922c245d20c665bf09` |
| `v7/blocks/diseases/hemolytic_anemia.json` | `f6eb796a36484a42ce9d12d29520d61a95d0af944d8029eea833e3e962a53a1d` |
| `v7/blocks/diseases/hypersensitivity_pneumonitis.json` | `77d97a5a0108233b1db06d2e7e91f4af4a41bac78ad2ab5e8b92937a6e1872c5` |
| `v7/blocks/diseases/hypertensive_emergency.json` | `e1a8eff454fd212dcbaadd928ad8077a39f922d2321af2fa94d9596e47612335` |
| `v7/blocks/diseases/hyperventilation_syndrome.json` | `e0120ce122ed6b62ddf1ccfb0a929913b8e71f588018589856d7303859ad83a8` |
| `v7/blocks/diseases/idiopathic_pulmonary_fibrosis.json` | `e7a5b5aa59c459bb26a0984179f5b632de6a53665e0a456d193be4fe81d4f27b` |
| `v7/blocks/diseases/influenza_pneumonia.json` | `e041fab81d3fb4ddc4875bf39ee0fb4eb51723087f7e6fb8b669abe8f1e12f69` |
| `v7/blocks/diseases/invasive_pulmonary_aspergillosis.json` | `176d8b286493c3bd21f7048b41047d776fa2f5312b9176be7844275fa1d145b1` |
| `v7/blocks/diseases/iron_deficiency_anemia.json` | `85627e80643405767e37e89d8962a29d426df547514391514e8023571c4a8a2b` |
| `v7/blocks/diseases/ischemic_cardiomyopathy_decompensation.json` | `18ea1b131074233f56a1042b5650713176c99773f2b63be1c666105dd2bb53ad` |
| `v7/blocks/diseases/legionella_pneumonia.json` | `f86a2ca2c98c4edeeb5ec08368fa900a75662c2002d49abcd1c852c5d53bfaf2` |
| `v7/blocks/diseases/lung_abscess.json` | `c154026431f1bfad2560ea3213150e80cf3465004abbab6aaad7397e1e36bf8e` |
| `v7/blocks/diseases/malignant_pleuritis.json` | `ec8aeb0cd708428f1c75db10e71b361c83b89d676b910549c7b52850bf99f63b` |
| `v7/blocks/diseases/myasthenic_crisis.json` | `fa7ddd38c355318e29dc4e080be530c5c59e3e3d0509a8b51895347d17a144fc` |
| `v7/blocks/diseases/mycoplasma_pneumonia.json` | `bbb5ee9e244082ca6026047781f3c079e8d99641b99481860c6aa96450e42f09` |
| `v7/blocks/diseases/nontuberculous_mycobacterial_disease.json` | `5e04285f0ea5aa779f1fefe25c2537c39e293a3c745c96f732c9cc247962c06e` |
| `v7/blocks/diseases/paroxysmal_supraventricular_tachycardia.json` | `ee641abcf70b6e8b7a67f56f4b1a36127b2a30ce92cd78c7c2213986f6839118` |
| `v7/blocks/diseases/pneumocystis_pneumonia.json` | `3bac90e8485ee7917da5805ef1890ebb7f73ee6ef677b438a8b9cf2d734ca808` |
| `v7/blocks/diseases/primary_lung_cancer.json` | `bcf6072afd9aa432b3718c452da088ec848389a322d5d920d2ba48d643f5efe4` |
| `v7/blocks/diseases/pulmonary_arterial_hypertension.json` | `2028ac5a0ae9ca5909671273d94da2b50ab0b3083c122d8bab3eb25dcb2dfb54` |
| `v7/blocks/diseases/pulmonary_embolism.json` | `0a199391cf49e7df53924aac764de7a13b806ef3c3ff19ae1afbcfd4969a85be` |
| `v7/blocks/diseases/pulmonary_lymphangitic_carcinomatosis.json` | `3fb28c3a900018a21eef18fd6f53e2f30274d411125c0abc9f0d5c651a331089` |
| `v7/blocks/diseases/pulmonary_sarcoidosis.json` | `fd93e467bfe8a862ae133e6a888bd3b87a226a4e6b660364847feea3024ec038` |
| `v7/blocks/diseases/pulmonary_tuberculosis.json` | `ab696a3c9b45cc8c136d2bf9800f882de8edc2b73adf5eb3f87e1f453cb3dc8f` |
| `v7/blocks/diseases/rapid_atrial_fibrillation.json` | `a0fb276a11efad55a7f0edbbd2ba0505907428ee5c1c8fbf34d0cde5065cbf12` |
| `v7/blocks/diseases/severe_aortic_stenosis.json` | `7503771ad43b4ff3d630ae8e50812f1ff5d5fad01b2d53a53a77162eab8fe8e2` |
| `v7/blocks/diseases/spontaneous_pneumothorax.json` | `cdc13a0ad1de9270f568ff0abe499d73a1e0ab9f9fcbec129320fa90ef6c94a9` |
| `v7/blocks/diseases/tension_pneumothorax.json` | `31c435ad20be2a35775c52dae2144405fd4fbcfa924a2aad3b4dd446fe85b9a5` |
| `v7/blocks/diseases/thyrotoxicosis.json` | `b7292ffdc591af1c5aebefcea31361f2d77fde7d415f1bc4da253f04b7e2b72b` |
| `v7/blocks/diseases/tuberculous_pleuritis.json` | `89334367ee1059016ac0006ded46fff6ab899f8d3851d88d2601f4c421b77fb3` |
| `v7/blocks/diseases/ventricular_tachycardia.json` | `dcac429f423a013468cbe6a58936776e3fe7eec924565697bfeaa37ad91aa418` |
| `v7/blocks/diseases/viral_pleuritis.json` | `42eeba8442ecd36db6ede827230a0a5ec70827391fb09800f12e17233d4fb4c8` |
| `v7/blocks/mechanism_block.json` | `b59aaf1e0614b4e75ca751925fe994ae4bf0e65ceac11d0daa77febdd4d5c44b` |
| `v7/blocks/patient_block.json` | `46b6d14d67da326dddad02cfbb19c0c616a6418979c77cfa0c3d6ac8ba75f761` |
| `v7/blocks/readout_block.json` | `6153bd26ccbd43ed5a1c8ec9072ade310086b50757043f12d559fbdab2d6a8dd` |
| `v7/blocks/state_manual.json` | `0f9f9d7e6d29e2b563c2d2e42ad980580bc33a64fe3dffcab7a910a9c4565c62` |
| `v7/blocks/vocab_additions.json` | `990d76afe4156dbf2f428aa25ee787131c48263465e13b6648b7f270540fe118` |

填数用的提示原话（冻结后不再动）：

| 文件 | sha256 |
|---|---|
| `v7/step6c_dyspnea_run/prompts/p3_prompt.md` | `eac1ba24005f01bda0226fc6c7ffbdaa54d318f39a579a93f70b604ed453e9b8` |
| `v7/step6c_dyspnea_run/prompts/p4_prompt.md` | `38c2160c7d4a4f23307fe3c3ae4dbd6092a36f7cc32bd4003991521fcff58089` |
| `v7/step6c_dyspnea_run/prompts/ws_卡的格式.md` | `b2a354baf1ffcda6e9ec9685c4bbc7a1a858035e36b899fac72968073f3b54ca` |
| `v7/step6c_dyspnea_run/prompts/ws_填数规矩.md` | `2844f2552e2d878d37e67a51898287e437b03c63beb1eebe243a7649afa0b0c5` |
