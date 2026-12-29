# A：FB3 固定验证包验收与七模型最终测试后的收尾记录及证据索引（2026-12-29）

本文件只记录 A 侧数据交付、合规边界和现有证据索引，不改报告、不改快照、不改真值。

## 1. 本轮收到的 B 文件（原样归档，位于本地忽略目录 `data/handoffs/received_from_B/FB3_final_20261229/`，不入 Git）

| 文件 | 字节 | SHA256 | 要点 |
| --- | ---: | --- | --- |
| `给成员A和C_固定验证包一致性验收回执_20261228.md` | 2,753 | `5b801989ddcd147752301e51cbdcd2c2f5b673316cff386f70ae7f0ed308152c` | B 实际核验 `A_to_B_C_FB3_fixed_val_6_v1.zip` 通过；6 图/6 标注与已验收快照逐字节一致，157 行真值、金额和固定验证指纹一致；A 本轮数据交付完成，无需再导出或修改标签；C 继续使用 B 的 `fixed-val6-local-gpu-v1.zip` |
| `metrics-summary.csv` | 1,431 | `c888d5eede51d0d7270bc5a7b7fd3a39eecf0fd10cbac54392ca2343c579b645` | B 的七模型 100 图最终测试聚合结果（R0、FB1、FB2、FB3、RD1、RD2、RD3 共 7 行；字段含 AP50、OCR 行准确率、端到端、总额、CER、正确行数、bundle SHA256）；属 B 最终评估产物 |
| `给成员A_最终测试完成与报告更新清单_20261229.md` | 2,362 | `e741aad09483102bc88711895b8808131f8d6eec014cc8e78fb602bd7435e3e9` | 七模型 100 图锁定测试于 2026-12-29 14:02 完成，全部退出 0，保存预测已复算一致；数据交付与验证口径已验收，无需重做训练快照或修改测试真值；列出报告更新、效率实验偏差披露与交回内容 |

边界：最终测试的 100 图原图、标签和金额表仍由 B 保管；A 未向 C 或 Git 发送任何锁定测试真值，也不根据最终测试结果修改真值、阈值或模型。

## 2. A 侧当前状态

- **固定验证交付关闭。** B 已验收 `A_to_B_C_FB3_fixed_val_6_v1.zip`（7,913,873 字节，SHA256 `581f4d00…0a6b1`）；A 不再重做快照、不重导出、不修改标签或金额。A 包与 B 包的封装不同，6 图与逐图标注完全相同；C 使用 B 的固定验证包即可，不需要重复下载 A 包。
- **最终测试数据侧关闭。** B 已完成七模型 100 图锁定测试；A 不重跑最终测试、不向 C/Git 交付 100 图真值；C 只使用已发布的 6 图固定验证包及聚合结果。
- **报告/答题纸。** 报告更新由用户/整合方按最终测试清单处理，A 本次不改报告文件；若最终报告保留效率实验章节，其偏差披露见本文件第 3 节。
- **人工耗时。** 仍保持原规则：未逐图实测的轮次 `actual_manual_seconds=null`，不估填、不倒填、不用页面 `lead_time` 或批量确认页填写时间冒充人工标注耗时。

## 3. 标注效率实验：现有材料与偏差披露

B 在最终测试清单中明确：原分工要求另抽 20 张非测试图、两名标注者交叉分配并独立检查质量；当前材料是纯人工 6 张 + PaddleOCR 预标注 6 张的描述性试验，不能称为已完成正式对照。

A 侧现有交付未新增该 20 图双标注者正式对照的原始记录；现有材料与限制如下（报告正文见 `docs/report/A_答题纸并入版_v7.md` §4.2 与讨论第 2 条；`docs/report/A_报告初稿_v9.md` 第 5 节）：

- 项目 5 纯人工 6 张与项目 6 预标注 6 张；同一操作者先做纯人工、后做预标注，且此前已看过冷启动图片，不满足随机交叉和独立复核。
- 两组 `lead_time` 原始均值 418.255 秒 vs 485.189 秒、原始中位数 281.918 秒 vs 55.431 秒；任务 162/168 几乎同时打开，168 含后台等待，均值受污染。事后对称排除首张后各 5 张中位数差 79.37% 仅作探索性敏感性描述，不写成正式节省率或因果结论。
- 质量复核同为操作者本人，不是独立第二复核者；漏标/错字归类的口径与限制见 `docs/evidence/A_annotation_timing_review_v1.md`、`docs/evidence/A_annotation_timing_quality_check_v1.md`、`docs/evidence/A_annotation_timing_review_summary_v1.json`。
- 若后续决定补做正式 20 图对照，应另按原计时模板重测并单独留存原始记录；若最终不补做，以上偏差与样本量声明即为披露内容。两种情况下均不补造时间或独立复核人。

## 4. 数据版本索引（原始数据/快照/私有审计均不入 Git，仅保留本地与受跟踪摘要）

| 版本/范围 | train / val / pool | 新增或全量标注（框/可读/不可读） | 父版本 | 归档文件与 SHA256 | 交付/证据文档 |
| --- | --- | --- | --- | --- | --- |
| `ds-r0-v1` | 24 / 6 / 120 | train 430/430/0；val 157/157/0 | 无 | `ds-r0-v1.zip` 320,685,635 B，`541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36` | `docs/evidence/A_r0_test_lock_summary.md`、`docs/A_B首张样本交接.md` |
| `ds-rd1-v1`（及 B `dotfix1`） | 44 / 6 / 100 | 新 20 张 384/374/10 | `ds-r0-v1` | `ds-rd1-v1.zip` 320,702,487 B，`a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151` | `docs/A_RD2准备与FB1旧CPU批次核对_v1.md`、`docs/evidence/A_rd1_delivery_summary_v1.json` |
| `ds-rd2-v1` | 64 / 6 / 80 | 新 20 张 306/306/0；全量 1277/1267/10 | `ds-rd1-v1-dotfix1` | `ds-rd2-v1.zip` 320,717,031 B，`9d4b0f673970da1ec7dfb5cc19c714e89b792de78c6b7bc085e0b52b9bc5299e`（222 文件） | `docs/A_RD2完成与ds-rd2-v1交付_v1.md`、`docs/evidence/A_rd2_delivery_summary_v1.json` |
| `ds-rd3-v1` | 84 / 6 / 60 | 新 20 张 353/346/7；全量 1630/1613/17 | `ds-rd2-v1` | `ds-rd3-v1.zip` 320,732,872 B，`3df32e58ed76c2edfe468c59ef8fbf14937c3930fb7cb624918ca2fe4388b062`（242 文件） | `docs/A_RD3复核完成与ds-rd3-v1交付_v1.md`、`docs/evidence/A_rd3_delivery_summary_v1.json` |
| `ds-fb1-v1`（独立分支） | 44 / 6 / 100 | 新 20 张 305/305/0；全量 892/892/0 | `ds-r0-v1` | `ds-fb1-v1.zip` 320,700,481 B，`da5fb20464e2870d7da8c9129639d593870005273603cb1ce47614ecbf0f5681`（202 文件） | `docs/A_FB1复核完成与ds-fb1-v1交付_v1.md`、`docs/evidence/A_fb1_delivery_summary_v1.json` |
| `ds-fb2-v1` | 64 / 6 / 80 | 新 20 张 268/259/9；全量 1160/1151/9 | `ds-fb1-v1` | `ds-fb2-v1.zip` 320,713,849 B，`086d2a73846481376789a38aafe5986006946fd785e0deaee310b934a263dbb8`（222 文件） | `docs/A_FB2复核完成与ds-fb2-v1交付_v1.md`、`docs/evidence/A_fb2_delivery_summary_v1.json` |
| `ds-fb3-v1` | 84 / 6 / 60 | 新 20 张 417/407/10；全量 1577/1558/19 | `ds-fb2-v1` | `ds-fb3-v1.zip` 320,731,555 B，`ca238eb68f22106608a3d851ad9955661fa0be3c2b64c34786547ad33b094138`（242 文件） | `docs/A_FB3复核完成与ds-fb3-v1交付_v1.md`、`docs/evidence/A_fb3_delivery_summary_v1.json` |
| `locked-test-v1`（仅 B） | 100 test | 1326/1325/1；金额有效 94、`null` 6 | 无 | `locked-test-v1.zip` 207,565,370 B，`175f1f3f8037c3c6265bd20e5845a512d0bc610449425ed750fb344def067ab8`（202 文件） | `docs/A_锁定测试集交付说明_v1.md`、`docs/evidence/A_locked_test_delivery_v1.json` |
| 固定验证 6 图（B/C 重放） | 6 图 / 157 行真值 | 157 行全可读、0 不可读；6 图金额均非空 | `ds-fb3-v1` val | `A_to_B_C_FB3_fixed_val_6_v1.zip` 7,913,873 B，`581f4d0035107090ceb903853d94ea1e914787efe68b2027f74c3eaec220a6b1`（19 文件） | `docs/A_FB3固定验证6图157行真值交付说明_v1.md`、`docs/evidence/A_fb3_fixed_val_truth_delivery_v1.json` |

说明：`ds-fb1-v1` 直接父版本为 `ds-r0-v1`，不是 RD 分支后继；`ds-fb2-v1`、`ds-fb3-v1` 沿 `ds-fb1-v1 → ds-fb2-v1 → ds-fb3-v1` 迭代；所有快照的固定验证指纹均为 `af77d14f4ec71145add54cfa4ee69d1471bfc382aad30e45c6134bf792c74b11`。各快照的逐图统计、人工确认证据、导出摘要与构建脚本见对应交付说明和 `docs/evidence/A_*_delivery_summary_v1.json`，原始 CSV/原图/私有审计留在本地忽略目录。

## 5. Label Studio 操作索引

| 项目 | 用途 | 人工/导出情况 | 证据 |
| --- | --- | --- | --- |
| 项目 1 | 冷启动 30 张人工标注/预标注复核 | 30/30 提交并导出 | `evidence/A/02_`–`09_`；`docs/evidence/A_export_summary.json`、`docs/evidence/A_review_v1_export_summary.json` |
| 项目 2 | 冷启动 30 张二次复核 | 30/30 完成 | `evidence/A/11_第二轮三十张复核完成.jpg` |
| 项目 3 | 锁定测试 100 张预标注/复核 | 100 张导入并完成 100/100；仅用于真值构建，未交 C | `evidence/A/12_`、`13_`；`docs/A_锁定测试集100张复核说明.md`、`docs/A_R0_v1构建与测试锁待办.md` |
| 项目 4 | 反馈回流（本机联调 Mock 任务 161；FB1 正式批任务 234–253） | Mock 1 条提交，不并入任何快照；FB1 20 张复核后导出构建 `ds-fb1-v1` | `evidence/A/14_`–`16_`、`24_`；`docs/A_C本机联调回流_v1.md`、`docs/evidence/A_feedback_local_integration_summary.json`、`docs/A_FB1复核完成与ds-fb1-v1交付_v1.md` |
| 项目 5 | 纯人工计时 6 张 | 6/6 提交并导出；详见第 3 节限制 | `evidence/A/18_`、`19_`；`docs/evidence/A_annotation_timing_review_v1.md` |
| 项目 6 | PaddleOCR 预标注计时 6 张 | 6/6 提交并导出；详见第 3 节限制 | `evidence/A/17_`、`20_`；`docs/evidence/A_annotation_timing_quality_check_v1.md` |
| 项目 7 | RD1 20 张预标注/复核 | 20 张首轮提交、标记行修正、金额独立确认后导出构建 `ds-rd1-v1` | `evidence/A/21_`–`23_`；`docs/evidence/A_rd1_delivery_summary_v1.json` |
| 项目 8 | RD2 20 张复核 | 经确认表复核写入并导出，构建 `ds-rd2-v1` | `docs/A_RD2完成与ds-rd2-v1交付_v1.md`、`docs/evidence/A_rd2_review_export_summary_v1.json`、`A_rd2_human_confirmation_v1.json`、`A_rd2_task_mapping_v1.csv` |
| 项目 9 | RD3 20 张复核（任务 254–273） | 写入最终标注并导出，构建 `ds-rd3-v1` | `docs/A_RD3复核完成与ds-rd3-v1交付_v1.md`、`docs/evidence/A_rd3_review_export_summary_v1.json`、`A_rd3_human_confirmation_v1.json`、`A_rd3_task_mapping_v1.csv` |
| 项目 10 | FB2 20 张复核 | 写入最终标注并导出，构建 `ds-fb2-v1` | `docs/A_FB2复核完成与ds-fb2-v1交付_v1.md`、`docs/evidence/A_fb2_review_export_summary_v1.json`、`A_fb2_human_confirmation_v1.json`、`A_fb2_task_mapping_v1.csv` |
| 项目 11 | FB3 20 张复核 | 写入最终标注并导出，构建 `ds-fb3-v1` | `docs/A_FB3复核完成与ds-fb3-v1交付_v1.md`、`docs/evidence/A_fb3_review_export_summary_v1.json`、`A_fb3_human_confirmation_v1.json`、`A_fb3_task_mapping_v1.csv` |

说明：RD2/RD3/FB1/FB2/FB3 的人工判断通过本地 HTML 确认页/确认表由 A 完成，再由脚本经公开 API 写入 Label Studio 并导出核对，未由 AI 自动填真值；因此这些轮次没有新增 LS 界面截图，证据以确认 CSV 归档哈希、人工确认摘要、导出摘要、任务映射和交付摘要为准。本次只建立索引，未重演任何 LS 操作。

## 6. 人工修订与关键界面截图索引（本地 `evidence/A/`，`.gitignore` 忽略，不入 Git）

| 文件 | 内容 |
| --- | --- |
| `02_预标注纠错前.png` | PaddleOCR 预标注结果纠错前界面 |
| `03_任务1人工复核待提交.png`、`04_任务1提交成功.png` | 任务 1 待提交与提交成功 |
| `05_任务2误画框删除前.png`、`06_任务2人工修改中.png`、`07_任务2模型原始预测.png`、`08_任务2人工修改并提交.png` | 任务 2 误画框、模型原始预测、人工修改及提交过程 |
| `09_三十张全部完成.png` | 冷启动 30 张完成状态 |
| `10_可读性复核控件.png` | 逐框可读性复核控件界面 |
| `11_第二轮三十张复核完成.jpg` | 第二轮 30 张复核完成 |
| `12_测试集预标注导入100张.jpg`、`13_锁定测试集100张复核完成.png` | 锁定测试 100 张预标注导入与复核完成（仅界面状态，测试内容不交 C） |
| `14_反馈回流任务161原图可见.jpg`、`15_反馈回流任务161人工提交完成.jpg`、`16_反馈回流项目1任务1提交1预测.jpg` | 本机 Mock 回流任务 161 可见、提交及预测展示（非正式 FB 结果） |
| `17_预标注计时项目6张预测待校正.png`、`20_预标注计时项目6张提交完成.png` | 预标注计时项目初始与提交完成 |
| `18_纯人工计时项目6张无预测待标注.png`、`19_纯人工计时项目6张提交完成.png` | 纯人工计时项目初始与提交完成 |
| `21_RD1冻结20图导入待标注.png`、`22_RD1预标注20图待人工复核.png`、`23_RD1二十张全部提交.png` | RD1 冻结 20 图导入、预标注待复核及全部提交 |
| `24_RD1文字修正后导出核对.png` | RD1 文字修正后导出叠加原图核对（渲染核对图，非 LS 界面截图） |

补充：`docs/evidence/A_报告配图清单.md` 保存更早的配图说明；截图只证明界面状态/操作节点，逐图真值与金额以对应交付摘要、导出摘要和人工确认摘要为准。

## 7. 交回结论

- 数据交付与固定验证包验收已完成，最终测试已由 B 完成；A 无需再重做快照、标签、金额或导出固定验证包。
- 最终测试 100 图真值仍仅由 B 保管；A 未上传 Git、未交 C、未据测试结果改阈值/模型/真值。
- 效率实验按第 3 节如实披露，不以 6+6 描述性材料冒充正式 20 图双标注者对照；如需补做另行留存原始记录。
- 本索引文件与 `PROGRESS.md` 为 A 侧受跟踪收尾记录；原始数据、ZIP、截图、私有导出、确认 CSV 和回执归档均不入 Git。
