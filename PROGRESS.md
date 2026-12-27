# 开发进度

核查时间：2026-12-25 UTC。本文件依据本机 A 工作区、远端 A/B/C 分支、现有快照摘要和组员交接文件整理；计划、提案、合成测试和正式实验结果分别标明。新任务开始前先读本文件，任务结束前更新。下文涉及 B 旧提交 `e711694` 的文字为历史时点，最新 RD1 状态以本次更新为准。

## 已完成的工作（有代码或执行证据）

| 范围 | 实际结果 | 证据/限制 |
| --- | --- | --- |
| A 来源/划分 | CORD v2 固定 revision `7f0115a4b758a71d6473b8d085751692da2fef98`；冷启动 24 train + 6 val，pool 120；测试 100 隔离 | `docs/data/split_v1.json`、`docs/data/text_line_v1_scope.md`、A 脚本；均为公开数据，本项目没有自采场景证据 |
| A 标注 | Label Studio 项目 1 冷启动 30/30、项目 2 二次复核 30/30；正式 R0 为 train 430 框、val 157 框，合计 587 个可读行 | `docs/evidence/A_review_v1_export_summary.json`、`docs/evidence/A_r0_test_lock_summary.md`、本机 `evidence/A/` |
| A 数据快照 | `ds-r0-v1` 为 24/6/120，pool 不含真值；ZIP 320,685,635 字节，SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36` | 本机 `data/snapshots/ds-r0-v1/`、ZIP；B 的验收文件记录 ZIP CRC、182 文件一致和 `receipt_b validate=validated` |
| A→C 候选池交接包 | 已从正式 R0 精确筛出 120 张 pool 原图，ZIP 247,755,443 字节、SHA256 `781f22f1af85c9019d4336bdbcb1a6818122e1629850d8aa8d1a5099dab2ead0`；清单仅 ID/路径/图片 SHA256；C 回传称已收并逐图核验通过 | `scripts/package_a_c_pool_v1.py`、`docs/A_C候选池交接_v1.md`、组员回传 `../给A_候选池核验与反馈回流接口修复回传_v1.md`；C 的核验是其回传结果，A 未在 C 机器重跑 |
| A 测试锁 | 100 图，1326 检测框、1325 可读行、1 自然不可读行；94 图有可靠最终金额、6 图 `null`；`samples.jsonl` 锁摘要 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27` | 本机 `data/snapshots/locked-test-v1/`，不进入 Git；B/C 尚未接收内容 |
| B 工程代码 | B 分支存在训练、选样、评估、协议、模型打包与 Label Studio 预测适配实现；正式 R0 数据包已由 B 结构验收 | `origin/feat/b-training-experiments` @ `e711694` 与 B 验收文件；本次未重跑 B 测试 |
| B→C 联调 | Git 标签 `b-c-integration-v000-e1`、wheel/模型 ZIP 清单存在，模型用途 `integration_only`；C 文档记录本机真实加载、合成小票识别、反馈、回滚 | `artifacts/c-integration-v000-e1/manifest.json`（B 分支）、C 分支 `README_C.md`；不是正式 R0 或正式准入 |
| C 工程代码 | C 分支有 FastAPI/网页/反馈事件与合并去重/队列/导出/准入切换回滚；`7580920` 已增加任务导入 ID 解析、按 `feedback_id` 幂等和预标注状态记录；C 回传 16 项测试通过 | 主机网络下已拉取 `origin/feat/c-feedback-api` @ `888a2b8` 并只读核对代码；A 未重跑 C 测试，真实 A Label Studio 尚未联调 |
| A 反馈项目准备 | 通过公开 API 建立独立 Label Studio 项目 4，沿用 `review_config.xml`；重复运行脚本未重复建项；现有 1 条本机联调任务（161）和 1 条已提交人工标注 | `scripts/prepare_a_feedback_project.py`、`docs/A_C反馈回流接口交接_v1.md`；该任务是 Mock 联调 |
| A 电脑本机 C→Label Studio 联调 | 独立 C 工作树运行 `R0-mock`，用 pool 图 `cord_train_0009` 识别并上报漏框；推送到项目 4 生成任务 161，附旧预测；重复推送不增任务；用户已提交 1 条标注，A 已经 API 导出并将 C 队列置为 reviewed；`official_only=true` 复核前导出 0 条 | `docs/A_C本机联调回流_v1.md`、`docs/evidence/A_feedback_local_integration_summary.json`；**本机 Mock 集成，非 C 电脑跨机推送，不计正式 FB，未作独立标注质量复核** |
| A 反馈图像修复与截图 | C 图片 URL GET 200 但无跨域响应头，Label Studio 页面加载失败；A 经两份原图 SHA256 一致核验，通过公开 API 将任务 161 图片改为同源本地图像 URL 并保留原 C URL；刷新后原图可见 | `scripts/repair_a_feedback_task_image.py`、`evidence/A/14_反馈回流任务161原图可见.jpg`；旧预测 1、人工标注 0，截图仅为联调可见性证据 |
| A 反馈标注导出与回写 | 用户提交任务 161；公开 API 返回 1 条 annotation、12 个文本框、36 个结果项；单任务导出身份和图片摘要一致，原 C URL 保留；C 队列 reviewed=1 | 忽略目录 `data/handoffs/a_c_local_integration_task161_export.json`，SHA256 `42b0c1efde8bd345ecf3812466c0b263f3cce8df18ed2f4b2cbe5e8a1e2307c7`；截图 `15_`、`16_`；结构已核对，转写准确性未独立复核 |
| A 正式协议提案核对 | 已对照 B 提案文件、提案 JSON、正式配置和 A 快照，确认 24/6/120 及文本行口径一致；列出 FB 样本、跨组 ID 规则、训练预算和 C 准入设备等冻结前问题 | `docs/A_正式实验协议提案核对_v1.md`；这是技术核对，不是 A/B/C 签名或协议冻结 |
| A→C 固定验证数据交接准备 | 复核现有 `ds-r0-v1.zip` 为 320,685,635 字节、SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`；182 条目 CRC 全通过；清单 24/6/120 | `docs/A_C固定验证数据交接准备_v1.md`；尚未实际发送给 C，待 C 回传其机器上的哈希与 validate 结果 |
| A 预标注效率计时准备 | 通过公开 API 创建项目 5 纯人工 6 图/0 预测、项目 6 PaddleOCR 预标注 6 图/6 预测；两组图片互不重复；准备阶段均 0 条已提交标注，重跑脚本幂等 | `scripts/prepare_a_annotation_timing.py`、`docs/A_预标注效率计时操作_v1.md`；初始界面截图 `evidence/A/17_`、`18_`；操作者曾看过冷启动图片，报告须披露记忆效应 |
| A 计时自动提取准备 | 已确认既有 Label Studio 标注导出含 `lead_time`；新增脚本可把已提交任务的界面用时填入原始表，保留已有人工填值。准备阶段运行返回 updated=0/pending=12 | `scripts/sync_a_annotation_timing.py`；后续已在全部提交后同步 12 行；`lead_time` 包含页面停留，操作者若中断须告知任务 ID |
| A 计时任务提交与原始证据 | 项目 5/6 各 6/6 提交；公开 API 两组各导出 6 张；12 行 `lead_time` 已同步，重跑不重复改写；自动参考差异已计算。操作者说明首张两任务很可能同时打开，168 含后台等待；已生成原始与对称排除首张的描述性统计 | `docs/evidence/A_annotation_timing_review_v1.md`、`docs/evidence/A_annotation_timing_summary_v1.json`、私有导出和审计、`evidence/A/19_`、`20_`；统计存在事后排除、先后顺序和记忆效应，不作因果结论 |
| A 计时标注差异诊断 | 自动匹配在 IoU 0.5/0.3/0.1 下，纯人工参考未匹配为 18/3/1（96 框），预标注为 1/1/0（89 框）。已核查 `cord_train_0426` 的窄小数字框边界与 `cord_train_0486` 的模糊商户名旧参考，确认严格 IoU 未匹配不能直接称人工漏标 | `docs/evidence/A_annotation_timing_quality_check_v1.md`、更新后的私有审计；自动差异不等于最终漏标/错字率 |
| A 计时对照最终逐行复核 | 操作者陈泳锟按确认页（12 张整图预览 + 51 张单行裁片）逐行确认 63 条差异/整图检查行。纯人工（6 图 / 95 原图行 / 101 提交框）：漏标 0、错字 8（7.92% 提交框，8.42% 原图行）、多余/误框 0、口径差异 14、旧参考有误 9；PaddleOCR 预标注（6 图 / 89 原图行 / 91 提交框）：漏标 0、错字 2（2.20%）、多余/误框 1、口径差异 2；12/12 整图检查未见漏行。确认更正 3 条归类：0255 `HOOR`/原图 `HOUR` 改提交错字；0426 `SUB.TOTAL`、`~ BCA EDC` 纯空格差异统一为口径差异 | `docs/evidence/A_annotation_timing_review_summary_v1.json`、`docs/evidence/A_annotation_timing_quality_check_v1.md`、`scripts/apply_a_timing12_review.py`、原始表已填 `ground_truth_boxes`/`missed_boxes`/`wrong_text_lines`/`reviewer`；**复核者为操作者本人，非独立第二复核者**；用时原值不变 |
| A→B RD1 验收回执 | B 报告：原 v1 ZIP 完整性/validate 通过（202 文件匹配、44/6/100、新 20 张 384 框=374 可读+10 不可读、训练集 814 框/804 可读行、验证 157 可读行）；唯一预检问题 `cord_train_0650` 行 `7af1e20597e3` 的 U+00B7 中点按 A 确认改 ASCII `.`，B 建 `ds-rd1-v1-dotfix1`（3 文件变化、原 v1 保留）并于 2026-12-26 01:55:24 开训（PID 5428）；不追加全量复读门槛 | 归档 `data/handoffs/received_from_B/…`；`docs/A_BC回执核对与C反馈样例确认_v1.md`；`A_rd1_delivery_summary_v1.json` 补 `visual_text_accuracy_certified=false`（ZIP SHA 不变）；B 远端分支仍 `5040571`，验收/开训工件未在远端 |
| A→C 固定验证回执与反馈样例核对 | C 收到 `ds-r0-v1.zip` 并核验大小/SHA/validate/指纹一致；C 机重放 R0 `eligible=false`；C 给 1 条真实 R0 反馈样例（`cord_train_0012`，`total_amount`，`96000`，`pending`），A 核对字段/格式/哈希与契约一致；跨机 LS 决定文件式回流（C 导 JSONL → A 本机导入项目 4，不出 Token） | `docs/A_BC回执核对与C反馈样例确认_v1.md`、归档 `data/handoffs/received_from_C/`、回复 `data/handoffs/outbox/给C_…`；C 远端仍 `e86474e`，其声称的 Pillow/CORS 修复未见，待推送复验；FB1 真实反馈尚未采集（1/20 张不同候选） |
| A 项目 4 正式批导入框架 | 新增 `scripts/import_a_feedback_batch.py`：默认 dry-run 离线校验 events JSONL（UTF-8 无 BOM/LF、必需字段、R0/protocol/bundle 摘要、四类错误、金额 ASCII 格式、`pending`/`correct=false`、pool 清单与本地原图 SHA）、可选预测快照（按 `prediction_id` 索引、转 LS prediction 结构）与 FB1 不同候选缺口；`--apply` 才连接项目 4，预检标题/XML、按 `feedback_id` 幂等复用/导入、映射本地原图 URL、附旧预测并回读核对，审计写 `data/audits/`。已用 C 样例（1 条）与临时合成预测快照 dry-run 通过（未入库、未改 LS；预测字段若与 C 实际导出不同，仅需适配 `build_ls_prediction()`） | `scripts/import_a_feedback_batch.py`；验证命令 `python scripts/import_a_feedback_batch.py --events data/handoffs/received_from_C/R0_sample_feedback_cord_train_0012_v1.jsonl --batch-id sample-check`（warnings 提示缺预测、缺口 19，无 errors） |
| A 报告初稿（负责模块） | 新增 `docs/report/A_报告初稿_v1.md`（约 5100 汉字）：可直接并入答题纸的摘要/贡献、数据来源与许可、`text_line-v1` 口径与隔离、R0/RD1 版本规模与摘要、Label Studio 标注流程与质量边界、6+6 计时/质量对照表与局限、反馈回流设计/FB1 1/20 现状、A 侧讨论与结论、建议插图对照、A 参考文献、合并前待办；未改动答题纸 `.doc`；B/C 最终结果处均用【待回填】占位 | `docs/report/A_报告初稿_v1.md`；数字来源 `A_r0_test_lock_summary.md`、`A_rd1_delivery_summary_v1.json`、`A_annotation_timing_review_summary_v1.json`、`docs/A_BC回执核对与C反馈样例确认_v1.md` |
| A RD2 准备（12-26 阶段，已完成并被 12-27 行覆盖） | B 最新待办将 RD2 列为最短路径（父 `ds-rd1-v1-dotfix1`，64/6/80，新增 20 张 `text_line-v1` + 金额独立复核 + 真实计时模板）。A 保存原协议 RD2 选样（2,438B，SHA `82198e86…cd3a`）与 GPU 运行时 RD2 选样（2,438B，SHA `9ca5bc86…a242f`，protocol `35791aa0…`），二者 selected_ids/顺序完全一致（20 张均在 `ds-rd1-v1` pool）。新增 `scripts/prepare_a_rd2_review.py`、`scripts/preannotate_a_rd2_paddleocr.py`、`scripts/make_a_rd2_amount_blind.py`；公开 API 建项目 8 并导入 20 任务，PaddleOCR 预训练预标注 20/20（370 行，8–32 行/图，非 R0/RD1 推理），0 标注；金额盲表 `data/audits/a_rd2_amount_review_blind_v1.csv`、预览 `data/handoffs/a_rd2_previews/`、计时表 `data/handoffs/a_rd2_timing_log_v1.csv` 已备。新增 `scripts/prepare_a_rd2_ai_draft.py`：224 行明确项自动写入草稿、146 行低置信/模糊/疑似异常列待确认，生成 146 张单行裁片+文字确认页/CSV、20 张整图叠加检查页（含 0183 `15,000` 补框提示、0706 水印提示）；新增 `scripts/make_a_rd2_amount_confirm.py`：20 张总额裁图与金额确认页/CSV（18 张预填、0183/0030 需人判）。**待 A 在 3 个确认页复核并交回导出 CSV；尚未写回 LS 标注/最终金额/导出/`ds-rd2-v1` 构建** | `docs/A_RD2准备与FB1旧CPU批次核对_v1.md`、`docs/evidence/A_rd2_setup_summary_v1.json`、`docs/evidence/A_rd2_ai_draft_summary_v1.json`、`docs/data/RD2_selection*.json`；项目 URL http://127.0.0.1:8080/projects/8/data（LS 本机已启动） |
| A RD2 完成与 `ds-rd2-v1` 构建（2026-12-27） | 用户交回 3 份确认 CSV 后，A 原样归档并应用：文字 146 行（确认可读 84 含改字 20、删除框 58、标记不可读 4；另按用户确认改正 3 行明显 OCR 笔误：0374 L15 `Total Item:`、0595 L32 `Kembalian`、0060 L6 `Pocky Chocolate`）；整图 20 张（通过 3/需修正 17，删 68 多余框，补 0183 `15,000`、0541 `0`、0557 `1`、0536 两个 `1` 共 5 框；0706 L2 按较晚整图检查删除）；金额 20/20 确认非空（0183=15000、0030=9000）。公开 API 写入项目 8 并导出核对：**20 图 / 306 框 = 306 可读 + 0 不可读**，全 ASCII，导出 SHA `5b8e38fa…2e83`。构建 `ds-rd2-v1`（父 `ds-rd1-v1-dotfix1`，本地 `ds-rd1-v1` + 0650 单字节修订 SHA `910bf2e2…28ce` 与 B 一致）：**64 train（44 旧 + 20 新）/6 val/80 pool 无真值**，150 图/70 标注/222 ZIP 文件，ZIP **320,717,031B SHA `9d4b0f67…5299e`**；旧图/验证/其余旧标注字节不变；新旧总计 1,277 框 = 1,267 可读 + 10 不可读；`visual_text_accuracy_certified=false`；计时未知留空。**待用户把 ZIP+摘要交 B 预检；A 未收到验收/训练结果** | 新增 `scripts/apply_a_rd2_review.py`、`scripts/build_a_rd2_v1.py`；`docs/A_RD2完成与ds-rd2-v1交付_v1.md`、`docs/evidence/A_rd2_review_export_summary_v1.json`、`docs/evidence/A_rd2_human_confirmation_v1.json`、`docs/evidence/A_rd2_delivery_summary_v1.json`；私有最终导出/计划/审计在 `data/`（不入 Git） |
| A RD3 完成与 `ds-rd3-v1` 构建（2026-12-27） | 用户交回 3 份 RD3 确认 CSV 后原样归档并应用：文字 191 行（确认可读 127 含改字 34、删除框 57、标记不可读 7）；整图 20 张（通过 3/需修正 17，删 64 框含 54 与文字删除重叠、文字表独删 3，草稿 413 共删 67 留 346；补 7 框：0579 `1`、0241 三个 `1`、0450 `0`、0795 `Z`、0630 `574,255`；0574 L10 扩展改字 `43`→`43.636`）；金额 20/20 确认非空（6 张需你判均由 A 确认）；0037 复用 ds-fb1-v1 12 行作草稿，A 复查订正 5 行前导点、line_id/bbox 不变、金额 13500 再次确认。公开 API 写入项目 9（任务 254–273，标注 234–253）并导出核对：**20 图 / 353 框 = 346 可读 + 7 不可读**，全 ASCII，导出 SHA `eb761df7…86d7`。构建 `ds-rd3-v1`（父 `ds-rd2-v1`，锁测试 SHA 不变）：**84 train/6 val/60 无真值 pool**，150 图/90 标注/242 ZIP 文件，ZIP **320,732,872B SHA `3df32e58…b062`**；旧 70 标注/图与剩余 60 pool 字节不变；总计 1,630 框 = 1,613 可读 + 17 不可读；`visual_text_accuracy_certified=false`；计时未知留空。**待把 ZIP+摘要交 B validate/预检/开训；A 未收到 B 验收或训练结果** | 新增 `scripts/apply_a_rd3_review.py`、`scripts/build_a_rd3_v1.py`；`docs/A_RD3复核完成与ds-rd3-v1交付_v1.md`、`docs/evidence/A_rd3_review_export_summary_v1.json`、`docs/evidence/A_rd3_human_confirmation_v1.json`、`docs/evidence/A_rd3_task_mapping_v1.csv`、`docs/evidence/A_rd3_delivery_summary_v1.json`；私有导出/计划/审计与归档 CSV 在 `data/`（不入 Git） |
| B 回执核对：RD3 验收开训与 FB1/RD2 完成结果（2026-12-27） | fetch B 分支至 `255490c`（另有 `8e35359` FB1 完成、`7bbb931` RD2 完成）：RD3 ZIP 320,732,872B/SHA `3df32e58…b062`、242 文件、父 `ds-rd2-v1`、84/6/60、新 20 图 353 框=346+7、0037 的 12 行与 FB1 一致且旧标注未改，`receipt_b validate` 退出 0、预检 **1456 训练裁图/157 验证裁图**，**14:28:09 启动 RD3 GPU 训练（PID 20100）**，结果待回。FB1 于 12:56:42 完成（Torch/ONNX 一致）：AP50 66.82%、GT 150/157（95.54%）、端到端 100/157（63.69%）、总额 5/6（83.33%），仅 AP50 未过 70% 不认定准入；同 44 图对 RD1：端到端 +9 行/+5.73pp、总额 +2 张、AP50 −1.63pp、GT 相同；B CPU4 P95 Torch 10.71s/ONNX 12.00s，C 目标机 FB1 待复评。RD2 完成：AP50 67.02%、GT 148/157（94.27%）、端到端 99/157（63.06%）、总额 5/6（83.33%），仅 AP50 未过线；C 目标机 RD2 待复评。R0 GPU：AP50 60.20%、GT 148/157、端到端 82/157、总额 3/6。B 下一步：C 用 FB1 实际模型在 FB 分支余 100 图采 FB2（≥20 张），B 冻结后 A 复核生成 `ds-fb2-v1` 64/6/80 父 `ds-fb1-v1`；A 暂无需补原始 CSV 或重做 RD3、不提前交锁定测试 | 归档 `data/handoffs/received_from_B/B_latest_20261227/`（B 回执/结果/待办/B 工作记录与 RD3 验收、FB1/RD2 摘要、`validation-ledger.csv`，`_sources.txt` 记 SHA）；A 回复 `data/handoffs/outbox/给B_确认RD3验收开训与FB1完成结果及FB2待办_20261227.md`；报告更新 `docs/report/A_报告初稿_v3.md` |
| A FB1 旧 CPU 批次归档（不启动新 FB1） | C 交付 ZIP 36,177B SHA `23df297e…f043`：events 20,158B SHA `cf73d81a…83cd4`（20 事件/20 图，total_amount 7、wrong_text 13）、predictions 110,620B SHA `8614ea71…489c0`；A dry-run 无 errors/warnings，20/20 旧预测合法。按旧规则达到 20 张但其中 `cord_train_0012` 为既有样例（仅 19 新增）；按 B 17:35 待办整批仅作旧 CPU 材料，不计入新 FB1。已 `--apply` 归档导入本机项目 4：任务 194–213、20 条预测已附、0 标注（项目 4 由 1 变 21 项）；未据此启动正式标注 | `docs/evidence/A_fb1_old_cpu_batch_receipt_v1.json`、私有审计 `data/audits/a_fb_import_FB1-candidate-v1_20261226T064028Z.json`；新 FB1 只认新运行时 R0 bundle `ee521eae…`/protocol `35791aa0…` 且须 B 先验原始批次并冻结入选 ID |
| B/C 远端与最新规则核对 | B 远端 `8fd16a4e` 已含 GPU 版 R0/RD1 结果与最新待办（B 称 local-gpu-v1 训练/导出/固定验证/计时已完成，A 未重跑指标）；C 远端 `36d00b6b` 已见 `pillow` 依赖、`CORSMiddleware`、`/predictions/export`、`C_EXPERIMENT_MODE`（A 只读核对，未在 C 机重跑 17 tests）。旧 CPU FB1 不视为 B 已验收新批次；A 的 RD1 标注保留但与新协议分开记账 | `docs/A_RD2准备与FB1旧CPU批次核对_v1.md`、归档 `data/handoffs/received_from_B/给成员A和C_当前待交付清单_2026-12-26.md`（SHA `e096aaed…4def`） |
| 本机图片 404 定位 | 项目 3 缺少 local-files storage，图片文件本身存在；经公开 API 补挂载后单图 HTTP 从 404 变为 200 `image/png` | `scripts/prepare_a_locked_test_review.py` 与 `scripts/diagnose_local_image.py`（已随 `3d35bc6` 提交）；服务重启或当前在线状态未再次保证 |

## 当前正在进行的工作

- **最新停点（2026-12-27 晚，覆盖下方旧停点）：**A 已从 B 远端 `feat/b-training-experiments` 拉取 `255490c` 并归档核对：**RD3 已验收通过**（ZIP/SHA/242 文件、父 `ds-rd2-v1`、84/6/60、新 20 图 353 框=346 可读+7 不可读、0037 复用一致、`receipt_b validate` 退出 0、1456 训练裁图/157 验证裁图），**2026-12-27 14:28:09 启动 GPU RD3（PID 20100）**，最终结果待回传；A 暂不补原始 CSV、不重做 RD3、不提前交锁定测试。B 开启训回执同步：**FB1 已完成**（AP50 66.82%、GT 150/157、端到端 100/157、总额 5/6，仅 AP50 未过 70% 不认定准入；同 44 图对 RD1 端到端 +9 行、总额 +2 张、AP50 −1.63pp、GT 相同）；**RD2 已完成**（AP50 67.02%、GT 148/157、端到端 99/157、总额 5/6，仅 AP50 未过 B 机预检）。C 下一轮用 FB1 实际模型在 FB 分支余 100 图采 FB2（≥20 张），B 冻结后 A 复核生成 `ds-fb2-v1`（64/6/80，父 `ds-fb1-v1`）。A 侧等待：B 冻结 FB2 名单、RD3 最终结果、C 目标机对 RD2/FB1 复评。报告已更新 `docs/report/A_报告初稿_v3.md`，给 B 回复在 `data/handoffs/outbox/给B_确认RD3验收开训与FB1完成结果及FB2待办_20261227.md`。
- **旧停点（2026-12-26 晚）：**B 将 **RD2** 列为最短路径，要求 A 交 `ds-rd2-v1`（64 train / 6 val / 80 pool；父 `ds-rd1-v1-dotfix1`，保留 `cord_train_0650` ASCII `.`；新增 20 张 `text_line-v1`、金额独立复核、真实计时模板、ZIP/SHA256/交付摘要）；包到后 B 直接训练不必等 C。A 已建项目 8（20 任务 + PaddleOCR 预训练预标注 370 行，0 标注），生成金额盲表、20 张预览与 20 行计时表；已生成 AI 草稿（224 行明确项自动写入 / 146 行待确认）、3 个本地复核页（不确定文字、20 张整图叠加、金额候选）供用户确认。**下一步等用户交回 3 份确认 CSV，再应用到项目 8 标注/金额/计时并导出构建 `ds-rd2-v1`**。FB1 规则已变：旧 CPU 20 事件/预测仅作旧实验材料（A 已归档校验并导入项目 4 任务 194–213，不启动正式标注）；新 FB1 只认新运行时 R0 bundle `ee521eae…`/protocol `35791aa0…`，由 C 先采集新模型真实反馈、B 验原始批次并冻结 20 ID 后再通知 A。C 远端 `36d00b6b` 已见 Pillow/CORS/`/predictions/export`/实验模式，A 只读核对；B 并请用户把 43MB 新运行包转交 C（非 A 任务）。
- **旧停点（2026-12-26 早）：**B 已验收 `ds-rd1-v1`（原 v1 完整性与 validate 通过），并按 A 在 `483d9b8` 对 `cord_train_0650` 行 `7af1e20597e3` 的单字符 ASCII `.` 确认建立 `ds-rd1-v1-dotfix1`（仅 3 个文件变化，原 v1 字节与 ZIP 保留）；RD1 已于 B 机 2026-12-26 01:55:24 启动训练（PID 5428，尚未有结果）。A 已把 `visual_text_accuracy_certified=false` 及说明补进 `docs/evidence/A_rd1_delivery_summary_v1.json` 与构建脚本（ZIP SHA 不变）。
- 固定验证包已由 B 侧转发 C；C 回执收到并核验一致（320,685,635 字节、SHA256 `541ff8b1…5d36`、`receipt_b validate` 通过、`validation_sha256=af77d14f…`、`locked_test_sha256=b76ccb8c…` 一致）；C 机 R0 重放 `eligible=false`（AP50/e2e/总额/P95 未达门槛）；A 不再重打包。
- 真实反馈：C 给出 1 条真实 R0 样例（`cord_train_0012`，`error_type=total_amount`，`corrected_text="96000"`，`review_status=pending`）；A 已核对字段/格式/哈希符合项目 4 导入契约，并回复 C 按批采集 ≥20 张不同候选图的真实有误反馈（样例不计入 FB1）。跨机 Label Studio 决定走受控文件导出 JSONL + A 本机导入项目 4，不向 C 出 Token、不直推。
- 待核验：A 于 2026-12-26 fetch 后 `origin/feat/c-feedback-api` 仍为 `e86474e`、`origin/feat/b-training-experiments` 仍为 `5040571`；C 所称 Pillow/CORS/`C_EXPERIMENT_MODE` 修复与 B 的 dotfix1/验收工件均不在远端，已请 C 推送，B 可推送或发文件。
- 历史记录：C 的项目 4 任务 161 为本机 Mock 联调，仅用于校验导入/导出/回写链路，不能并入快照或证明跨机推送；此前“协议原件未取得 / 固定验证包未发送 / 等待 B/C 回执”等旧状态均已被上述更新覆盖。
- 操作者已完成项目 5/6 共 12 张提交，A 已同步界面用时和 API 导出；首张两任务同时打开导致预标注任务 168 的 `lead_time` 含后台等待，原值保留，事后对称排除两组首张作描述性敏感性检查。A 已定位严格 IoU 误判的主要原因；最终漏标/错字已于 2026-12-26 由操作者陈泳锟按原图逐行复核完成（见上表与 `docs/evidence/A_annotation_timing_review_summary_v1.json`；复核者为操作者本人）。两组实际是纯人工 6 张先做、预标注 6 张后做，须披露顺序效应。

## 尚未完成的工作

0. RD1 项目 7 首轮提交（20/20）、48 条标记行文字修正、20 张金额独立复核与 `ds-rd1-v1` 构建自检已完成并交 B 验收：**B 已通过原 v1 完整性与 validate（44/6/100，ZIP SHA `a2bece7e…499151`）；按 A 对 `cord_train_0650` 行 `7af1e20597e3` 的单字符 ASCII `.` 确认，B 已建 `ds-rd1-v1-dotfix1`（仅 3 文件变化，原 v1 字节/ZIP 保留）并于 B 机 2026-12-26 01:55:24 启动 RD1 训练（PID 5428，尚无结果）。** `visual_text_accuracy_certified=false` 已补入 A 交付摘要与构建脚本；`amount_review_complete=true`；真实人工耗时仍为 `null`。A 尚未收到 RD1 训练结果或准入结论。
1. ~~C 还需拿到固定验证数据作本地评测~~ **已完成：C 已收到 B 侧转发的 `ds-r0-v1.zip`，回执 320,685,635 字节、SHA256 `541ff8b1…5d36` 与 A 交付一致、`receipt_b validate` 通过（24/6/120）；C 机固定验证重放已完成，R0 `eligible=false`（保持受控实验，不宣称准入）。**
2. 任务 161 的人工提交与 API 导出已经完成，但转写准确性没有第二人独立复核；若要证明 C 电脑跨机推送，还需另解决双向地址可达。正式模型与真实 FB 事件需在协议冻结后重新采集，本机 Mock 联调任务不能并入训练快照。
3. 协议与 R0：B 的 `protocol.json`（文件 SHA `90950bd6…86999`、逻辑摘要 `27f03d85…b4a2`）与 `selection-policy-v1.json` 已核对，R0 双模型/Torch+ONNX 评估与 C 机重放均完成（R0 `eligible=false`，未准入）；RD1 已开训。**但首轮正式 FB 真实反馈尚未取得：**C 目前仅 1 条真实 R0 样例（`cord_train_0012`），缺口至少 19 张不同候选图的真实有误反馈；需 C 采集导出正式批次 → B 冻结 FB1 → A 本机导入项目 4 复核 → 复核后才纳入快照。
4. 后续多轮训练/部署与账本：RD1 训练中（尚无结果/准入）；**RD2 数据包 `ds-rd2-v1.zip` 已构建自检，待用户交 B 预检开训（A 未收到 B 验收/训练结果）**；FB1 需等 C 在 GPU 新运行时 R0 采集的 20 张不同候选真实反馈并由 B 冻结 ID，旧 CPU 批次不计入；RD3、FB2/FB3 及各轮模型账本、锁定测试统一评估均未完成；旧一轮兼容权重不计入正式实验。
5. A 的纯人工与预标注纠错对照已完成 12 张提交、界面用时提取和 63 条差异的逐行人工复核：纯人工漏标 0、错字 8/101 提交框（8/95 原图行）、多余/误框 0；预标注漏标 0、错字 2/91（2/89）、多余/误框 1；12/12 整图未见漏行。仍有局限：复核者为操作者本人（非独立第二复核者）、首张并行打开导致 `lead_time` 污染、纯人工先做/预标注后做顺序效应、样本仅 6+6 且曾看过冷启动图；报告不得把描述统计写成严格因果效率收益。数据版本、交接验收、AI 协作表仍需按真实记录填写。
6. 更新过时的 README 和 A 历史状态文档；图片挂载修复改动已随 `3d35bc6` 提交，仍需核对项目 2 对项目 1 图片 storage 的依赖在迁移/重启后是否可靠。不要覆盖已冻结测试或正式 R0/RD1 数据字节。

## 已知 Bug 和风险

- **RD1 当前限制：**项目 7 图片从同机 Label Studio API 返回 200、页面缩略图正常；还未逐任务打开全部 20 张验证完整图片。导入脚本初版误用 pool 行必含 `annotation_path`，首次运行触发 KeyError，已改为 `row.get` 并成功重跑。隔离命令行访问 8080 超时；主机网络执行成功。B 提供的 R0 Release 链接在未认证 GitHub API 下返回 404；本次实际预标注为本机已有 PaddleOCR。首张 0 行与 `cord_train_0544` 的 81 行均是待纠错的模型结果，不作真值计数。
- **已确认但代码未提交：**项目 3 在原代码未注册 local-files storage 时图片接口返回 404。已通过公开 API 给本机项目 3 挂载目录，运行时单图返回 200；若在新实例按旧提交初始化，问题可能重现。未提交改动见下节。
- **待验证风险：**项目 2 的建项脚本没有单独注册本地图片 storage，但复用项目 1 的图片和账号，可能由项目 1 的挂载覆盖；迁移或变更项目 1 后需重验。项目 2 当前页面状态未核查。
- **集成缺口：**C 的 `POST /api/projects/{id}/import` 与 `POST /api/predictions` 尚未对 A 的真实 Label Studio 实例实测；C 图片 URL 从 A 的服务环境能否读取未知。
- **接口修复已读代码、待实测：**旧 C 分支导入响应 ID 解析与 Label Studio 1.22.0 不兼容；新 `7580920` 已加 `return_task_ids=true`、按 `feedback_id` 幂等查重和预标注状态记录。C 回传 16 项测试通过，A 尚未重跑 C 测试或执行真实 C→A 调用。
- **环境边界已定位：**普通命令行沙箱看不到桌面 v2rayN 的 `127.0.0.1:10808` 和主机 Label Studio 的 8080，导致之前误判为服务未运行；主机网络下两端口有监听，GitHub 代理可达，公开 API 复查项目 4 为 0 任务。后续本机网络/Label Studio 操作需在主机网络环境执行；C 跨机器可达性仍未验证。
- **跨机实测阻断：**C 回传其从 `10.57.145.187` 访问 A `172.29.43.87:8080` 超时；A 重新启动 Label Studio 后，本机通过 `172.29.43.87:8080` 得 HTTP 302，但访问 C `10.57.145.187:8000/health` 4 秒超时、图片 URL 亦超时。双方仍不能互访，A 未向 C 电脑交付令牌；任务 161 来自 A 电脑本机运行的 C 代码。见 `../给C_A地址实测回传_v1.md`。
- **本机集成后的边界：**项目 4 现有任务 161 是 A 电脑运行 C 代码所推送；跨机仍不可达。该任务旧预测来自 Mock 且 0 行，现有 1 条已提交人工标注并经 API 导出；尚未独立核验标注质量。C 的 `requirements-c.txt` 缺 Pillow，A 本地额外安装后可运行，待 C 修复其分支。
- **C 图片跨域缺口：**`/uploads/...` 的 GET 200 响应未带 `Access-Control-Allow-Origin`，Label Studio 跨源加载失败。A 已对任务 161 使用 SHA256 一致的本地候选图和同源 URL 修复可见性；C 后续异机图像分发仍需 C 修复 CORS 或与 A 约定受控本地转存，不可把本机补救视为 C 服务通用修复。
- **性能/实验限制：**联调包默认阈值 0.25 的样例为 0 框；低阈值 0.001 可能出现 300 噪声框和约 90 秒 CPU HTTP 识别。该结果不能证明正式模型时延、精度或准入。
- **文档漂移：**旧 `README.md` 和若干 A 文档仍称测试未冻结或正式包未交付，见 [HANDOFF.md](HANDOFF.md)。`main` 只有初始化，三角色代码未合并。
- **实验真实性：**本项目目前仅有公开 CORD 数据和合成反馈验证；没有真实候选反馈达到首轮 FB 的至少 20 张不同图，也没有严格计时对照及正式测试指标。
- **A 配图核查：**`evidence/A/` 有 `02` 至 `16` 的界面截图；`13_` 显示测试项目 100/100，`14_` 至 `16_` 记录本机 Mock 回流可见、提交和项目统计。正式真实回流与后续迭代尚无截图。详见 `docs/evidence/A_报告配图清单.md`。

## 本轮修改过的重要文件与工作区状态

- 上一轮建立：`AGENTS.md`、`HANDOFF.md`、`PROGRESS.md`、`DECISIONS.md`。
- 本轮新增：`scripts/package_a_c_pool_v1.py`、`docs/A_C候选池交接_v1.md`、`scripts/prepare_a_feedback_project.py`、`docs/A_C反馈回流接口交接_v1.md`；更新本进度和交接/决策文档。私有输出为 `data/handoffs/a_to_c_pool_v1/`、同名 ZIP、`.audit.json` 及 `a_feedback_project_v1.json`，均不入 Git。
- 本次截图清点更新：`docs/evidence/A_报告配图清单.md`，补记 `13_` 和仍缺的真实回流/计时证据；没有新截图。
- 本次 C 回传核查更新：`PROGRESS.md`、`HANDOFF.md`、`DECISIONS.md`；没有新截图，也没有业务代码改动。
- 本次网络边界修复：主机网络下拉取并核对 C `7580920`，公开 API 验证项目 4 为 0 任务；更正先前代理/服务误判。无新截图。
- 本次跨机地址实测：重启 A 的 Label Studio，A 本机 IP 访问返回 302，A→C 健康检查/图片超时；新增给 C 的实测回传文件并更新本进度/交接记录。无新截图。
- 本次本机联调新增：独立 B/C 工作树和 C 虚拟环境（在仓库同级目录，未改分支业务代码）、`docs/A_C本机联调回流_v1.md`、`../给C_本机回流联调结果与依赖缺口_v1.md`；保存忽略目录 API 审计。当前尚无新截图。
- 本次任务 161 图片修复新增：`scripts/repair_a_feedback_task_image.py`、`evidence/A/14_反馈回流任务161原图可见.jpg`；更新报告配图清单和 C 联调记录，截图保存后已立即告知用户。未改 C 业务代码。
- 本次任务 161 提交与导出新增：`evidence/A/15_反馈回流任务161人工提交完成.jpg`、`evidence/A/16_反馈回流项目1任务1提交1预测.jpg`，保存时均已立即告知用户；私有导出在 `data/handoffs/a_c_local_integration_task161_export.json`。跟踪摘要 `docs/evidence/A_feedback_local_integration_summary.json`；更新本文件、交接、决策和本机联调记录。未改业务代码。
- 本次协议核对新增：`docs/A_正式实验协议提案核对_v1.md`；只读核对 B 提案 JSON 与正式配置，未写入任何成员签名、阈值或协议产物，未修改业务代码，无新截图。
- 本次 B 回复核查：只读 `../给成员A和C_A提案核对回复与选样口径_v1.md`，更新本进度和决策记录；未拿到并本机核对其最新协议文件或训练日志，无新截图，无业务代码改动。
- 本次 A→C 固定验证数据准备：只读核验 `data/snapshots/ds-r0-v1.zip` 的大小、SHA256、182 个 ZIP 条目 CRC 和 24/6/120 清单；新增 `docs/A_C固定验证数据交接准备_v1.md`。远端 B 分支经 fetch 仍为旧提交，协议原件缺失；无新截图、无业务代码修改。
- 本次效率对照准备：新增 `scripts/prepare_a_annotation_timing.py`、`docs/A_预标注效率计时操作_v1.md`；原始 CSV 增加 12 条未计时任务；通过公开 API 建项目 5/6，分别为 6/0 与 6/6 任务/预测，均 0 标注。保存截图 `evidence/A/17_`、`18_` 时均已立即告知用户；不修改 R0/测试快照。
- 本次自动计时准备：新增 `scripts/sync_a_annotation_timing.py`，更新计时操作说明；对 12 张未提交任务运行得到 updated=0/pending=12，原始时间字段仍空。无新截图，无业务模型代码修改。
- 本次计时提交核查：原始 CSV 的 12 行用时由 Label Studio `lead_time` 填入；新增 `scripts/export_a_annotation_timing.py` 和 `scripts/audit_a_annotation_timing.py`、`docs/evidence/A_annotation_timing_review_v1.md`；私有两组导出与自动审计在 `data/handoffs/`。截图 `evidence/A/19_`、`20_` 保存时均已立即告知用户。任务 162/168 用时效度待确认，未形成最终效率结论。
- 本次计时异常解释：操作者说明 162/168 很可能同时打开；提交时间验证 168 含后台等待，原始 CSV 不改写。新增 `scripts/summarize_a_annotation_timing.py`、`docs/evidence/A_annotation_timing_summary_v1.json`，更新核对记录；不新增截图、不修改模型业务代码。
- 本次质量差异诊断：`scripts/audit_a_annotation_timing.py` 加入 IoU 0.3/0.1 敏感性；新增 `docs/evidence/A_annotation_timing_quality_check_v1.md`，检查 `cord_train_0426` 的小框和 `cord_train_0486` 原图顶部模糊区域，更新审计哈希。未更改任何提交标注、冻结快照或业务模型；无新截图。
- 本次计时逐行复核：新增 `scripts/apply_a_timing12_review.py`；操作者填表 `../a_timing12_confirm_v1_filled.csv` 校验后复制到 `data/audits/a_timing12_confirm_v1_filled.csv`，经复核者确认更正 3 条归类（0255 `HOOR`/原图 `HOUR` 改为提交错字；0426 `SUB.TOTAL`、`~ BCA EDC` 纯空格差异改为口径差异），写 `data/audits/a_timing12_confirm_v1_applied.csv` 与 `docs/evidence/A_annotation_timing_review_summary_v1.json`；回填 `小票闭环_三人协作包/表格/预标注效率原始表.csv` 的 `ground_truth_boxes`/`missed_boxes`/`wrong_text_lines`/`reviewer`/复核备注；更新 `docs/evidence/A_annotation_timing_quality_check_v1.md`、`A_annotation_timing_review_v1.md` 与 `A_annotation_timing_summary_v1.json` 复核状态。不改用时原值、不改快照或业务代码，无新截图。
- `scripts/prepare_a_locked_test_review.py`、`scripts/diagnose_local_image.py` 已随 `3d35bc6` 提交，当前工作区无遗留未提交业务改动。
- 当前本机分支为 `feat/a-data-foundation`；本轮核查前的 A 业务代码基线是 `bc83af5`，本轮另提交交接文档。远端 B `e711694`、C `4d76466`、main `1b1f4d2`（时点信息）；最新文档提交以 `git log -1` 为准。
- 2026-12-27 FB1 收尾与验收：A 按回传三份 confirm CSV 应用复核、回填项目 4 任务 234–253 并构建独立 `ds-fb1-v1`（父 `ds-r0-v1`，44 train/6 val/100 pool，新 20 图 305 可读框、金额 20/20 非空，0182=18000），交付 `ds-fb1-v1.zip` 320,700,481 字节 SHA `da5fb204…f5681`，提交 `8fd8204`；B 回执确认 validate 退出 0、验收通过并于 12:34:22 启动 FB1 GPU 训练，完整结果未回、不写精度结论。
- 2026-12-27 RD3 准备：从 B 远端 `05f8935` 取 `RD3.json` 原始字节到 `docs/data/RD3_selection.json`（SHA `17a64ef3…ee375`，20 图全为 `ds-rd2-v1` 无真值 pool，0037 与 FB1 重叠）；新建项目 9（任务 254–273），19 新图 PaddleOCR 预标注 401 行 + 0037 复用 FB1 12 行作待复查；草稿 413 行 = 222 自动 + 191 待 A 确认；三份 RD3 确认页/金额裁图/盲表/计时模板已生成。详见 `docs/A_RD3准备与人工确认待办_v1.md`。
- 2026-12-27 RD3 收尾与交付：A 按回传三份 filled CSV 应用复核，写入项目 9 最终标注并导出，构建独立 `ds-rd3-v1`（父 `ds-rd2-v1`，84 train/6 val/60 无真值 pool，新 20 图 353 框 = 346 可读 + 7 不可读、金额 20/20 非空，0037 复查 5 处前导点）；交付 `ds-rd3-v1.zip` 320,732,872 字节 SHA `3df32e58…b062`，受跟踪证据与交付说明见 `docs/A_RD3复核完成与ds-rd3-v1交付_v1.md`，发件箱 `data/handoffs/outbox/给B_RD3复核完成与ds-rd3-v1交付_20261227.md`；等待 B validate/预检/开训，不写未收到的结果。
- 2026-12-27 报告初稿 v2：新增 `docs/report/A_报告初稿_v2.md`（v1 保留；补 RD2/RD3/FB1 规模与复核、交付/验收/开训状态、边界与待回填），同字节副本放 `data/handoffs/outbox/A_报告初稿_v2.md`，并在给 B 的 RD3 说明中顺路附上；未写入任何 B/C 未回传的模型指标或收益数字。
- 2026-12-27 报告初稿 v3 与 B 最新结果：新增 `docs/report/A_报告初稿_v3.md`（v2 保留；补 B 的 RD3 验收开训回执与 R0/RD1/RD2/FB1 四个已完成模型 B 机固定验证初步结果表、首次同 44 图 FB/RD 对照与限制、FB2 后续计划；最终锁定测试/C 目标机/正式准入仍留待回填），同字节副本 `data/handoffs/outbox/A_报告初稿_v3.md`（39,215B SHA `12b4de58…24a8`）；新建回复 `data/handoffs/outbox/给B_确认RD3验收开训与FB1完成结果及FB2待办_20261227.md`。
- 2026-12-27 A 答题纸并入版 v1：新增 `docs/report/A_答题纸并入版_v1.md` 与 `.docx`（按答题纸模板章节摘要/正文·简介/相关工作/系统设计/性能分析定量+定性/讨论/小组分工/参考文献压缩，约 3,200 汉字 + 3 张表；保留学号、贡献比例待填；全部 A 侧数据与 B 机初步结果注明来源、未正式准入与 C 目标机待复评）。
- 2026-12-27 FB2 复核准备：从 B 的 GitHub 提交 `3554169` 拉取并核验 `handoffs/A/FB2-local-gpu-v1-for-A.zip`（400,765B SHA `35512ceb…0cff`，内部 14 项全匹配）与冻结 `FB2.json`（SHA `7fc6c0b7…beeb`，FB2 20 张、9 张与 ds-rd3-v1 重叠可复用、11 张新图）；建 Label Studio 项目 10（20 任务、0 人工标注），11 新图 PaddleOCR 161 行 + 9 重叠图复用 ds-rd3-v1 137 行；草稿 298 行 = 229 自动 + 69 待 A 确认；生成 3 个确认页（文字 69 行、整图 20、金额 20 其中 0102/0338/0541 标“需你判”且不预填），详见 `docs/A_FB2准备与人工确认待办_v1.md`。

## 下一步具体做什么

**最新下一步（2026-12-27）：** B 已冻结 FB2 20 张并经 GitHub `handoffs/A/` 交付；A 侧准备已完成（项目 10、草稿与 3 个确认页，详见 `docs/A_FB2准备与人工确认待办_v1.md`），现在只等 A 填写 3 个本机 HTML 页面并导回 `a_fb2_*_filled.csv`，再应用项目 10、构建 `ds-fb2-v1`（64 train / 6 val / 80 无真值 pool，父 `ds-fb1-v1`）。RD3 已由 B 验收并于 14:28:09 开训（PID 20100），不重交 RD3、不提前交锁定测试；FB1/RD2 结果已入报告 v3；C 目标机 RD2/FB1 复评待回执。历史 RD3 本地命令：`scripts\apply_a_rd3_review.py`、`scripts\build_a_rd3_v1.py`；需本机 Label Studio 与 `.env`（本次 8080 在线）。

**本次修改的重要文件与验证：**新增 `docs/data/RD1_selection.json`（保留 B 原始字节）、`scripts/prepare_a_rd1_review.py`；更新 `PROGRESS.md`、`HANDOFF.md`、`DECISIONS.md`。首次导入 20、第二次重跑导入 0，项目保持 20 任务；首图授权图片接口返回 200/image/png，浏览器缩略图和 20/20 计数正常。未触碰原有未提交的 `scripts/prepare_a_locked_test_review.py` 和 `scripts/diagnose_local_image.py`。本次未运行 RD1 模型预测、标注、快照构建或 B 的训练与验证。

**预标注追加验证：**新增 `scripts/preannotate_a_rd1_paddleocr.py`，从原图像素调用本机已缓存的 PaddleOCR，经公开 API 导入 20/20 条预测；本机私有逐图预测保存在 `data/handoffs/a_rd1_paddleocr_predictions/`。浏览器显示 20 预测/0 提交，截图 `evidence/A/22_RD1预标注20图待人工复核.png` 保存时已立即告知用户。上段“未运行 RD1 模型预测”仅指首次导入阶段，已由本段更新。未运行 B 正式 R0 权重、RD1 训练/评估。

候选池包已由 C 回传核验通过；A 项目 4 的本机 Mock 联调任务 161 已提交、导出、状态回写并保存截图。A 已复核可交 C 的完整固定验证快照，但尚未发送。B 已回传分组规则和技术冻结状态，远端仍无协议原件供 A 复验；R0 在回传时未完成。A 计时对照两组各 6 张均已提交并 API 导出，首张并行打开问题和严格 IoU 误判已记录，**当前 A 侧停在按原图确认最终漏标/错字；跨组依赖停在 C 的正式反馈计划、B 协议原件/R0 模型及 C 验证快照接收验收。**下一条任务见 [HANDOFF.md](HANDOFF.md) 末尾。

## 如何验证当前成果

```powershell
# 在仓库根目录执行；检查工作区，不改数据
git status --short --branch
git branch -a
Get-FileHash -Algorithm SHA256 -LiteralPath 'data/snapshots/ds-r0-v1.zip'
Get-FileHash -Algorithm SHA256 -LiteralPath 'data/snapshots/locked-test-v1/samples.jsonl'
Get-FileHash -Algorithm SHA256 -LiteralPath 'data/handoffs/a_to_c_pool_v1.zip'

# 若 Label Studio 正在本机 8080 运行，检查图片接口；正常为 200 image/png
& .\.venv\Scripts\python.exe scripts\diagnose_local_image.py
& .\.venv\Scripts\python.exe scripts\prepare_a_feedback_project.py  # 重复运行应报告项目 4、newly_created=false；需本机服务与私有 .env
```

B 的结构验收命令为 `python -m receipt_b validate --snapshot data/snapshots/ds-r0-v1/snapshot.json`；本轮没有在 A 分支运行它，因为 A 分支不含 `receipt_b`。B 验收文件记录已实际运行且退出码 0。对 B/C 的最新代码，本轮只做只读分支和文件核查，没有宣称在本机重新通过全部测试。
