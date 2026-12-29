# A：B/C 回执核对与 C 真实反馈样例确认 v1

- 日期：2026-12-26
- 处理：成员 A（陈泳锟）
- 来源归档（本机 Git 忽略目录，不进 Git）：
  - `data/handoffs/received_from_B/给成员A_ds-rd1-v1_验收结果与修正需求_2026-12-26.md`（SHA256 `62dcc6a1495c835a606d95afce841261198c64a9860f9983e472c4f01a1157e4`）
  - `data/handoffs/received_from_C/给A_固定验证回执_R0状态与真实反馈样例_v1_2026-12-26.md`（SHA256 `b7ee9f25cf1a8f1b3a5b146a4887ccd0e8f53710ed2944ee1932b0ca4912eb66`）
  - `data/handoffs/received_from_C/R0_sample_feedback_cord_train_0012_v1.jsonl`（SHA256 `dcae43075f7676d4ab166e9fe3409fc961af11bcbe8485deb94852a64998bdce`，1000 字节；原始用户反馈不提交 Git）

## 1. B：`ds-rd1-v1` 验收结果与 `ds-rd1-v1-dotfix1`

- B 报告：原 v1 ZIP（320,702,487 字节，SHA256 `a2bece7e…499151`）CRC、202 个文件、冻结 ID 与 `receipt_b validate` 通过（`status=validated`，44 train / 6 val / 100 pool）；初始 30 张及全部 150 张原图字节不变；新 20 张 384 框=374 可读+10 不可读；训练集 814 检测框 / 804 可读行；验证集 157 可读行；pool 100 无真值。
- 唯一预检问题：`cord_train_0650` 行 `7af1e20597e3` 文字 `·100,000` 的 `U+00B7` 中点不在冻结英文 OCR 字典。A 在提交 `483d9b8` 已确认按 ASCII 句点 `.` 转写；B 据此在训练副本建立 `ds-rd1-v1-dotfix1`（父版本仍为 `ds-r0-v1`，`revision_of=ds-rd1-v1`，全包仅 3 个文件变化，原 v1 字节与 ZIP 保留）。**A 接受该处理，不需要重出包或重传图片。**
- B 不追加“326 条高置信行逐字人工复读”门槛，保留 `visual_text_accuracy_certified=false`；A 已把该字段与说明直接补入 `docs/evidence/A_rd1_delivery_summary_v1.json`（同步补到 `scripts/build_a_rd1_v1.py`，不重写已验收的 snapshot/ZIP，ZIP SHA 仍为 `a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151`）。
- 耗时：同意本轮真实人工耗时留 `null`、不换算 LS `lead_time`；下一轮按 B 要求前瞻记录：每图 `sample_id`/`task_id`、分支/轮次、操作者代号、计时开始/结束、暂停/恢复、实际有效人工秒数，模型等待/加载/闲置单列。A 已准备本机模板 `data/handoffs/a_timing_log_template_v2.csv`。
- B 报告：RD1 已于 B 机 2026-12-26 01:55:24 启动（PID 5428，YOLO GPU 40 轮、OCR CPU 4 线程 30 轮，原协议/源码 `3fea6f2`）；训练中，尚未宣称完成或通过准入。
- 固定验证包由 B 侧组员转发给 C；C 已回执收到并核验（见下），A 不再重打包。
- 观察：A 执行 `git fetch` 后 `origin/feat/b-training-experiments` 仍停在 `5040571`（2026-12-25 22:18），本次 B 的 dotfix1、`acceptance.json`、`training-start.json` 等工件未在远端；A 记录以收到文件为准，若需代码/工件复核请 B 推送或另发文件。

## 2. C：固定验证回执与 R0 状态

- C 回报已收到 `ds-r0-v1.zip`：320,685,635 字节、SHA256 `541ff8b1…5d36` 与 A 交付一致；`receipt_b validate` 退出码 0、`status=validated`、`counts train=24 val=6 pool=120`；`validation_sha256=af77d14f…c74b11`、`locked_test_sha256=b76ccb8c…1d5c27` 均与协议一致；遵守 6 张 val 不用于页面反馈、pool 仅作候选、train/val 真值不写页面/反馈库。
- C 已从 B 的 `b-r0-v1` 取得 R0 包与 wheel（SHA 与 `SHA256SUMS.txt` 一致）；A 侧交叉核对：`protocol.json` 文件 SHA256 `90950bd6c941a1588222e0f1fbe9dd23bc71beaf68635bdf8ddb4d4cd0986999` 与 B 分支原件一致，逻辑摘要 `27f03d85…b4a2`、`validation_sha256=af77d14f…`、`bundle_sha256=505529bf…53ef`（B 分支 R0 记录）均一致。
- C 机固定验证重放：AP50 60.20% fail、GT 行文字 93.63% pass、e2e 51.59% fail、总额 66.67% fail、P95 Torch 39.64s / ONNX 39.17s fail、`eligible=false`；与“R0 未准入，仅受控实验 8001/独立库，生产 8000 仍 R0-mock”一致。
- **待核验**：C 称已把 Pillow 固定、CORS、`C_EXPERIMENT_MODE` 等修复推送 `feat/c-feedback-api`，但 A 在 2026-12-26 fetch 后 `origin/feat/c-feedback-api` 仍为 `e86474e`（2026-12-25 15:35:31）；远端 `requirements-c.txt` 无 pillow、`service/app.py` 无 CORS 中间件。已请 C 确认推送目标/提交哈希后再复验，不能把 C 的文字描述当成已复验。

## 3. C 真实反馈事件样例字段核对

样例：`cord_train_0012`（pool，576×864），R0 torch 预测 `prediction_id=e24096f2-b281-4dcc-bc35-68ba04223c05`（`total_amount=null`），人工核对原图 `Total 96,000` / `DEBIT BCA : 96,000` 后提交 `error_type=total_amount`、`corrected_text="96000"`、`correct=false`。

| 检查项 | A 侧要求 | 样例实际 | 结论 |
| --- | --- | --- | --- |
| 文件与格式 | UTF-8 JSONL、一行一事件、LF，附 size/sha | `R0_official_events.jsonl` 样例副本 1000 字节、LF、单条事件、SHA256 `dcae4307…9bdce` 与 C 回报一致 | 通过 |
| 必需字段 | `feedback_id`、`prediction_id`、`idempotency_key`、`sample_id`、`model_version`、`image_sha256`、`protocol_sha256`、`created_at`（带时区）、`error_type` | 均存在且非空；`created_at=2026-12-26T04:21:43.021119+00:00`；`review_status=pending`；`label_studio_*` 为 null | 通过 |
| 建议追踪字段 | `queue_feedback_id`、`deployment_id`、`bundle_sha256`、`backend`、`confidence_threshold`、`correct` | 均存在；`backend=torch`、`confidence_threshold=0.25`、`deployment_id=dep-d9c05e…` | 通过 |
| 候选与图像 | `sample_id` 为 pool 图；`image_sha256` 与 A 快照清单一致 | `cord_train_0012` 在 `ds-r0-v1` 为 `usage=pool`；`image_sha256=79d2dc2e…597b` 与 `samples.jsonl` 一致 | 通过 |
| 协议/版本 | `model_version=R0`；`protocol_sha256` 为冻结逻辑摘要 | `27f03d85…b4a2`；`bundle_sha256=505529bf…53ef` 与 B R0 记录一致 | 通过 |
| 错误类型 | 四类之一：`total_amount`/`missing_box`/`wrong_box`/`wrong_text` | `total_amount` | 通过 |
| 金额格式 | `corrected_text` 为 ASCII 十进制、无货币符号/千分位、最多两位小数 | `"96000"` | 通过 |
| 导出过滤 | `GET /feedback/export?model_version=R0&official_only=true&include_correct=false` | C 回报使用该导出；样例 `correct=false`、`model_version=R0` | 通过 |
| 台账状态 | 样例不计入 FB1 正式批次，不把未推送写成已回流 | `review_status=pending`、未推 LS；C 明确样例不计入 FB1 | 通过 |

**结论：字段、文件名/格式、时间范围与错误类型契约符合 A 侧导入要求，无需调整字段；A 确认接收并按批处理正式反馈。** 说明：A 未连接 C 的 8001 服务，无法独立复算该条预测的 37 个框/`total_amount=null`，此部分以 C 的回执为来源记录。

## 4. 跨机 Label Studio 回流路径决定

- A 本机 Label Studio 为 `http://127.0.0.1:8080`（仅本机可达）；C 无法访问 A 的 `172.29.43.87:8080`，A/C 局域网实测不通。
- **决定：不走 C→A 跨机推送，也不向 C 提供 A 的 LS API Token。** 改为文件式受控交接：C 在 C 机通过 `/feedback/export` 导出正式批原始事件 JSONL（附 size/SHA256、导出行数/不同候选数/时间范围），经组内私有渠道发给 A；A 在本机把事件映射到 A 侧 pool 原图并导入项目 4（`CORD v2 反馈回流复核 v1`）复核，复核通过前不纳入任何训练快照。
- 旧预测附件：原始事件只有 `prediction_id` 没有预测框。请 C 在每批同步导出预测快照 JSONL（按 `prediction_id` 索引，含检测框、行文字、置信度、`total_amount`、模型/协议/bundle 摘要）；A 导入时据此附旧预测。若 C 服务现有导出不含预测 payload，请给出可导出字段/接口。
- 原始用户反馈 JSONL 不进 Git；Git 仅留不含原始事件内容的核验记录与统计。

## 5. FB1 前置条件与当前进度（按 B 协议）

- 首轮正式 FB 要求：至少 **20 张不同候选图**的真实有误反馈（同一候选多条反馈只算 1 张；四类错误；只取 R0 正式协议与受控实验部署；排除 mock、旧版本、非正式部署、测试与已入选其他分支等不符合项；本样例不计入）。当前 C 已审阅 1 张、不同错误图 1 张，缺口至少 19 张不同候选图。
- 顺序：C 批量采集并导出正式批次 → B 按协议冻结 FB1 候选清单 → A 导入项目 4 逐条复核并保留审计 → 仅在 A 复核后进入后续数据快照与增量标注。C 的 1 条样例不会重复计为新增。
- 另：`cord_train_0012` 同时在 RD1 随机抽样清单中；B 的 `selection-policy-v1.json` 允许跨分支重叠（`cross_branch_overlap_allowed=true`，`exclude_other_branch_selections=false`），因此该候选属 FB1 允许范围；如后续进入 FB1，其 FB 复核真值独立生成，不复用 RD1 标注。

## 6. 给 B/C 的回复文件

- 给 B：`data/handoffs/outbox/给B_ds-rd1-v1验收与开训回执确认_2026-12-26.md`
- 给 C：`data/handoffs/outbox/给C_固定验证回执与反馈样例字段核对回复_2026-12-26.md`
