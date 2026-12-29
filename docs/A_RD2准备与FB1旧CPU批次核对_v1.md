# A：RD2 准备与 FB1 旧 CPU 批次核对（2026-12-26）

## 1. 本轮来源与归档

- B 的 `给成员A和C_并行推进RD2与FB1_2026-12-26.md`、`给成员A_RD1回执确认与训练状态更新_2026-12-26.md`、`给成员A和C_当前待交付清单_2026-12-26.md` 归档在 `data/handoffs/received_from_B/`；当前待交付清单 SHA256 `e096aaed2e9167a8a5d9e82579c3ffd95daedcd4d408623f0e7ebe73fc8e4def`。
- C 的 `给A_FB1真实反馈批次交付_v1.md` 归档为 `data/handoffs/received_from_C/给A_FB1真实反馈批次交付_v1_2026-12-26.md`，4,697 字节、SHA256 `c39061e34978c9316976a4eb29b9247927e50e4a9ecadffdb0f969042640f31e`；ZIP `FB1_C交付_A_20261226.zip` 36,177 字节、SHA256 `23df297e9ee1b94b074016751fcd32c78790b74255781074a82b47218f4cf043`，解包到 `data/handoffs/received_from_C/FB1_C交付_A_20261226/`。
- 原始反馈事件/预测 JSONL 只留在本地忽略目录和组内私有渠道，不进 Git；交付摘要中仅保留哈希与结构化统计。

## 2. B 最新状态与规则

- B 远端 `feat/b-training-experiments` 已更新到 `8fd16a4e957e65be324fe0a7d3c8f6fc2353b94c`；本机只读核对其提交包含 `artifacts/local-gpu-v1/`、GPU 版 R0/RD1 完成记录与最新待办。B 称 `local-gpu-v1` 的 R0、RD1 训练/Torch ONNX 导出/固定验证/计时已完成，队列已结束，具体指标以 B 文档为准；A 的 RD1 标注与旧 CPU 结果保留，新旧协议分开记账。
- **当前最短路径是 RD2**：B 要 A 交付冻结新增 20 张标注及 `ds-rd2-v1`（累计 64 train / 6 val / 80 pool、ZIP/SHA256/交付摘要）。父快照为 `ds-rd1-v1-dotfix1`，保留 `cord_train_0650` 行 `7af1e20597e3` 的 ASCII 句点修订，来源/测试锁不变；已有 44 张图像与固定验证集字节不动；新增 20 张继续用 `text_line-v1`，金额单独复核，未知耗时留空，**不追加全量逐字复读门槛**。本轮要求使用已确认计时模板前瞻记录真实操作。
- **FB1 规则更新**：B 尚未验收任何新运行时原始反馈批次；旧 CPU 批次的 20 张、20 事件与预测快照保留为**旧实验材料**。新 FB1 只认新运行时 R0（bundle `ee521eae58276e048eef0531fde1f0b558af1b89fa8e0f4959bb4a9fd064fe49`、protocol `35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`）产生的真实错误反馈；先由 C 采集新模型真实反馈，B 核验原始批次、去重并冻结 20 个入选 ID，再通知 A 标注并交包。不得把旧 CPU 模型/协议摘要改写成新摘要来过验收。
- C 远端 `feat/c-feedback-api` 已到 `36d00b6be1c5f02accbb580d115e8a5a36eceb08`；A 只读核对到 `requirements-c.txt` 已含 `pillow>=10.4.0,<12`，`service/app.py` 有 `CORSMiddleware` 与 `/predictions/export`，`service/config.py` 有 `C_EXPERIMENT_MODE`。这是代码/依赖核对，A 未在 C 机器重跑 17 项测试。

## 3. RD2 选样与 Label Studio 准备

- B 原 CPU 协议 RD2 选样 `artifacts/selections/RD2.json` 已保存为 `docs/data/RD2_selection.json`，2,438 字节、SHA256 `82198e8614ffd13ce8be9a6dc136299d92963e608e0894f384235227c925cd3a`（逻辑 protocol `27f03d85…`）；GPU 运行时选样 `artifacts/local-gpu-v1/selections/RD2.json` 保存为 `docs/data/RD2_selection_gpu_runtime.json`，2,438 字节、SHA256 `9ca5bc86a369f0ec6e6636a89ef3e518594dc73df43eec8a8859c1ab5b4a242f`（protocol `35791aa0…`，previous selection 为 GPU RD1 `1878acdf…`）。两份 JSON 的 `selected_ids` 及顺序完全一致，共 20 张，全部属于 `ds-rd1-v1` 的 100 张冻结 pool 且图像 SHA256 与清单一致；`Random(2028)` 复算一致。实际标注身份以 GPU 运行时清单的相同 20 ID 为准。
- 新增 `scripts/prepare_a_rd2_review.py`：校验选样、父快照 pool 身份/无真值、图像 SHA 后，通过公开 API 建立项目 8「CORD v2 RD2 随机对照增量复核 v1」并幂等导入 20 任务（project 8）。私有计划 `data/handoffs/a_rd2_review_plan.json`；项目 URL <http://127.0.0.1:8080/projects/8/data>。
- 新增 `scripts/preannotate_a_rd2_paddleocr.py`：使用本机缓存的 PaddleOCR 3.2.0 预训练 `PP-OCRv5_server_det` + `en_PP-OCRv5_mobile_rec`（CPU、英文）为 20 张原图预测，经公开 API 导入。结果：20/20 任务各有 1 条预测、0 条人工标注，共 370 个预测行（逐图 8–32 行），其中 `cord_train_0373` 等首图不是 0 行；这是预训练 PaddleOCR 预标注，**不是 R0/RD1 模型推理**，也不是真值，必须由 A 逐图检查、补漏、改字、标不可读并独立复核金额。
- 新增 `scripts/make_a_rd2_amount_blind.py`：生成 20 张原图预览 `data/handoffs/a_rd2_previews/` 与金额盲表 `data/audits/a_rd2_amount_review_blind_v1.csv`（只含 sample_id/split/task_url/preview 空列，不含 OCR 文本或金额候选）；A 对照原图填 `visual_total_amount`、`reviewer`、`reviewed_at`、`review_note`，未知留空/注明。
- 已建前瞻计时表 `data/handoffs/a_rd2_timing_log_v1.csv`（20 行预填 `sample_id/task_id/branch_round=RD2/operator_code=A`，其余空白）；A 在操作 Label Studio 时记录真实起止/暂停时间与有效人工秒数，未知/未记留空，不得以 `lead_time` 或估算倒填。
- 设置摘要 `docs/evidence/A_rd2_setup_summary_v1.json`。当前 RD2 标注、金额复核、导出与 `ds-rd2-v1` 构建尚未完成；完成后再写交付摘要交 B。
- 新增 `scripts/prepare_a_rd2_ai_draft.py`：从项目 8 的 370 条 PaddleOCR 预标注行生成“明确行自动写入草稿 + 不确定行送 A 确认”。规则：清晰图 `score>=0.90` 且通过明显异常检查的行自动写入（共 224 行）；8 张模糊/马赛克/淡字图（0183、0706、0030、0381、0320、0589、0557、0536）用更严门槛 `0.995`，另对低分/单字过短/标点异常/数字字母混淆及目视疑似 OCR 错读行共 146 行全部列入待确认，不自动当可读。生成 `data/handoffs/a_rd2_ai_draft_plan.json`（私有草稿计划）、受跟踪证据 `docs/evidence/A_rd2_ai_draft_summary_v1.json`、不确定文字确认页 `data/audits/a_rd2_text_confirm_v1.html` + CSV + 146 张单行放大裁片 `data/audits/a_rd2_line_crops/`，以及 20 张整图叠加检查页 `data/audits/a_rd2_image_check_v1.html`（蓝框自动行/橙框?待确认行；0183 另附 OCR 漏掉的 `15,000` 补框提示，0706 标注扫描水印）。**尚未写回 Label Studio、尚未伪造人工确认。**
- 新增 `scripts/make_a_rd2_amount_confirm.py`：生成 20 张总额区放大裁图 `data/audits/a_rd2_amount_confirm_crops/`、金额候选确认 CSV `data/audits/a_rd2_amount_confirm_v1.csv` 与确认页 `data/audits/a_rd2_amount_confirm_v1.html`（仿 RD1，AI 只给候选，A 必须逐条对照原图确认/改数/不可靠 null；`0183`、`0030` 两张标“需你判”不预填，其余 18 张候选预填但每行仍需 A 选择）。原金额盲表 `data/audits/a_rd2_amount_review_blind_v1.csv` 保持空白未改动。
- 待 A 本机打开上述 3 个确认页并导出 CSV（文字、整图、金额）后，再应用箱/文字修正、补 0183 `15,000` 行、写项目 8 最终 20 条标注/金额/计时、导出并构建 `ds-rd2-v1`。

## 4. C 旧 CPU FB1 批次（仅归档旧材料，不启动新 FB1）

- C 交付 ZIP 含 `R0_official_events.jsonl`（20,158 字节，SHA256 `cf73d81a22a8e6bc13f9b6edd1a0181d4d911256013114c69c97daa196183cd4`，20 行）与 `R0_official_predictions.jsonl`（110,620 字节，SHA256 `8614ea71d38fb24d2684b4a4df5f15d5494629af7208381a0e9cb456d63489c0`，20 行），哈希与 C 回执一致。
- A 用 `scripts/import_a_feedback_batch.py` dry-run：`validation.passed=true`、`errors=[]`、`warnings=[]`；20 事件、20 张不同候选图、`total_amount=7`、`wrong_text=13`、20/20 有合法旧预测；事件全部 `model_version=R0`、`review_status=pending`、`correct=false`、金额格式/时区符合契约。按旧规则 20 张达到旧 FB1 门槛，但其中 `cord_train_0012` 事件与既有样例 `feedback-af97105d…` 完全相同（`feedback_id` 一致），仅 19 张是新增候选；按 B 最新规则整批为旧 CPU 材料，不计入新 FB1，因此不向 C 追补旧批缺口。
- 仅作旧材料归档，A 执行 `--apply` 幂等导入本机项目 4：新建 20 任务（任务 194–213），20 条旧预测全部附上并回读核对，项目 4 由 1 条（任务 161 Mock）变为 21 条；20 条均 0 人工标注。审计 `data/audits/a_fb_import_FB1-candidate-v1_20261226T064028Z.json`；受跟踪摘要 `docs/evidence/A_fb1_old_cpu_batch_receipt_v1.json`。这些任务不用于新 FB1 冻结/训练，A 未据此启动正式标注。
- 新 FB1 等 C 按 B 的新运行时 R0 bundle `ee521eae…` / protocol `35791aa0…` 重新采集并走受控文件导出；B 验收原始反馈并冻结 20 个候选 ID 后，A 再复核/标注并交付。

## 5. 下一步（按 B 最新优先级）

1. A 先打开并填写 3 个确认页（`data/audits/a_rd2_text_confirm_v1.html`、`a_rd2_image_check_v1.html`、`a_rd2_amount_confirm_v1.html`）导出确认 CSV；把 CSV 交回后由脚本应用文字/框修正（含 0183 漏框 `15,000`）、在项目 8 写最终 20 条标注，并填金额确认记录与前瞻计时表；未知字段留空。
2. A 导出项目 8 提交，核对 20 图框数/可读/不可读与金额，再按 `ds-rd1-v1-dotfix1` 父版本构建 `ds-rd2-v1`（64 train / 6 val / 80 pool），核对原 44 图字节、固定验证集与 `cord_train_0650` ASCII `.` 修订，生成 ZIP/SHA256/交付摘要交 B。
3. FB1 暂缓；收到 B 冻结的新运行时 FB1 入选 ID 与 C 的新批次文件后，再按项目 4 导入校验→A 逐条复核→FB1 交付。
