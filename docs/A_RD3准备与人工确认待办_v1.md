# A：RD3 准备完成与待 A 人工确认（2026-12-27）

## 1. B 的 FB1 验收回执与 RD3 冻结

- B 的《给 A：FB1 验收通过并开训；RD3 可并行准备》已归档为 `data/handoffs/received_from_B/给成员A_FB1验收开训与RD3准备_20261227.md`，3,334 字节，SHA256 `c1ced5964fa84494bbecd47aaab08c3ac6a608d7b902b0b553cc44b1c7c4180b`；来源远端提交 `05f8935c056101e0c38068a55b21c277cc6c032e`。
- B 已实际核验 `ds-fb1-v1.zip`（320,700,481 字节，SHA256 `da5fb20464e2870d7da8c9129639d593870005273603cb1ce47614ecbf0f5681`）：CRC/清单/snapshot/samples 通过，独立父链 `ds-r0-v1`、44 train / 6 val / 80 无真值 pool、20 图 305 可读框与 20 个非空金额一致；`receipt_b validate` 退出 0，735 训练裁图与 157 验证裁图预检通过；A 确认的 `0182=18000` 等未被改写。FB1 正式 GPU 训练于 2026-12-27 12:34:22 启动（PID 14624，协议 `35791aa0…4cff`、源码 `3fea6f2`）；完整结果尚未生成，A 不提前写成已训练完成/FB1 精度结论。
- RD3 选样文件已按原始字节从 B 远端 `artifacts/local-gpu-v1/selections/RD3.json` 取出到 `docs/data/RD3_selection.json`：2,510 字节，SHA256 `17a64ef3625d22fcceff64e4dfa09c93c294cbfc2f39c428bb2dcee2004ee375`，与 B 文档及回执哈希一致；`branch=RD, round=3, model_version=RD2, protocol_sha256=35791aa0…4cff`，`created_at=2026-12-27T04:35:52.809011+00:00`，前两轮选样哈希 `1878acdf…`、`9ca5bc86…`；20 ID 顺序与 B 回执完全一致。B 说明 RD3 随机选样 seed 2029，不使用模型预测；无模型/金额标签泄漏。
- 父版本为 `ds-rd2-v1`。核对 20 张全部在 `ds-rd2-v1/samples.jsonl` 中为 `usage=pool`、无 `annotation_path`，图像 SHA256 与冻结清单/候选原图一致。本轮目标：84 train / 6 val / 60 无真值 pool，原 64+6 图与标注字节不动；仅新增 20 图入训；不提前交测试内容。
- `cord_train_0037` 与 FB1 重叠（B 明确可按名单复用并复查）：本轮作为 RD3 20 张之一，草稿直接复用 `ds-fb1-v1` 中 A 已确认的 12 行与金额候选 13,500，但**全部 12 行进入待复查队列**，不自动写成 RD3 最终标注；A 需在 RD3 确认页逐行确认/改字/删除并重新确认金额（可复用 FB1 结果，但需 A 本次明确确认）。

## 2. Label Studio 项目 9 与预标注

- 启动本机 Label Studio 服务后，新增 `scripts/prepare_a_rd3_review.py`：校验选样哈希、protocol、父快照 100 图身份（pool 无真值、图像 SHA 一致）后，建立项目 9「CORD v2 RD3 随机对照增量复核 v1」（<http://127.0.0.1:8080/projects/9/data>），20 个任务 **task_id 254–273**，无人工标注；私有计划 `data/handoffs/a_rd3_review_plan.json`。
- 新增 `scripts/preannotate_a_rd3_paddleocr.py`：19 张新图用本机缓存 PaddleOCR 3.2.0 预训练 `PP-OCRv5_server_det` + `en_PP-OCRv5_mobile_rec`（CPU、英文，显式本地权重目录，未联网下载）预测并导入，共 **401 条非空检测行**；`cord_train_0037` 复用 `ds-fb1-v1` 已确认 12 行生成预标注（`model_version=reused-ds-fb1-v1-reviewed-v1`，非新模型预测）。20/20 任务各有 1 条预测、0 条人工标注。
- 设置摘要 `docs/evidence/A_rd3_setup_summary_v1.json`。
- 预标注只是草稿，不是真值，也不是 R0/RD1/RD2 模型推理。

## 3. AI 草稿与 3 个待 A 填写页面

新增 `scripts/prepare_a_rd3_ai_draft.py`（仿 RD2 流程）：对 19 张新图按清晰图 `score>=0.90` 自动写入草稿、对低清晰/模糊/小票/淡印 6 张（0579、0509、0506、0503、0671、0795）使用严格门槛 `0.995`；对上文疑似 OCR 错字行加 `manual_watch`，并把 0037 复用 12 行全部列为待复查；暂不写回 Label Studio。

草稿统计（`docs/evidence/A_rd3_ai_draft_summary_v1.json`）：
- 总草稿行 **413** = 自动草稿 **222** + 待 A 确认 **191**（含 0037 复用 12 行）。
- 待确认原因计数：`strict_low_score` 75、`low_score` 60、`short_text` 54、`manual_watch` 17、`punct_heavy` 6、`confusable_token` 4、`suspicious_char` 3、`reuse_fb1_recheck` 12。
- 逐图（总数/自动/待确认）：0603 29/20/9；0579 10/6/4；0241 23/20/3；0783 14/9/5；0509 14/5/9；0660 30/18/12；0671 12/2/10；0191 35/24/11；0400 28/21/7；0450 16/11/5；0725 18/13/5；0506 17/3/14；0574 35/18/17；0503 20/4/16；0795 23/1/22；0304 29/19/10；0324 10/3/7；0454 13/8/5；0037 12/0/12；0630 25/17/8。

新增 `scripts/make_a_rd3_amount_blind.py`、`scripts/make_a_rd3_amount_confirm.py`：
- 原图预览 `data/handoffs/a_rd3_previews/`；金额盲表 `data/audits/a_rd3_amount_review_blind_v1.csv`（20 行空白，未改动）。
- 金额候选表 `data/audits/a_rd3_amount_confirm_v1.csv` + 确认页 `data/audits/a_rd3_amount_confirm_v1.html` + 20 张总额区放大裁图 `data/audits/a_rd3_amount_confirm_crops/`，20/20 有候选（14 张标“高”预填；6 张标“需你判”不预填：`0579/0509/0671/0506/0503/0037`）。**A 仍须逐张对照原图独立确认，候选不是认定值。**
- 候选摘要：0603=81000；0579=20000(需判)；0241=49500；0783=50000；0509=53999(需判)；0660=115500；0671=20000(需判)；0191=33500；0400=110000；0450=21000；0725=72500；0506=20000(需判)；0574=57900；0503=40000(需判)；0795=48000；0304=35000；0324=39200；0454=45000；0037=13500(需判,复用FB1)；0630=574255。

**A 待做的唯一人工步骤**：打开下面 3 个本地 HTML 页面，对照原图/放大裁图逐条选择并导出 CSV，把 3 个 `*_filled.csv` 放到项目根目录上一级 `C:\Users\MR\Desktop\人工智能大作业\`（文件名保持导出的 `a_rd3_*_filled.csv`）：

1. 不确定文字/复用复查：`data/audits/a_rd3_text_confirm_v1.html`（191 行；含 0037 的 12 行复用复查；导出 `a_rd3_text_confirm_v1_filled.csv`）
2. 整图扫漏检查：`data/audits/a_rd3_image_check_v1.html`（20 图；蓝框=自动行，橙框?=待确认行；导出 `a_rd3_image_check_v1_filled.csv`）
3. 金额独立确认：`data/audits/a_rd3_amount_confirm_v1.html`（20 图；导出 `a_rd3_amount_confirm_v1_filled.csv`）

说明：
- 3 个页面引用的 382 个本地相对资源已校验无缺失；页面导出 CSV 带复核人/复核时间列，由 A 实际填写。当前项目 9 仍为 0 人工标注，**未伪造任何人工确认**。
- 前瞻计时模板 `data/handoffs/a_rd3_timing_log_v1.csv`（20 行预填 sample_id/task_id/branch_round=RD3/operator_code=A，其余空白）；A 可如实记录操作起止/暂停/有效秒数，未知或未记保持空白，不用提交时间倒填。
- 本次只做“准备+草稿+待人工确认”；在 A 交回 3 份 CSV 之前，不写项目 9 最终标注、不构建 `ds-rd3-v1`、不宣称 B 已验收。收到 CSV 后由脚本应用文字/补删框/金额与计时、写项目 9 标注与导出、构建 84/6/60 快照、生成 ZIP/摘要并交 B 预检与安排 GPU 训练。
