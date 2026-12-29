# A：FB2 复核准备完成与待 A 人工确认（2026-12-27）

> 状态更新（2026-12-28）：本文件为准备阶段记录（项目 10 已建、草稿与 3 个确认页待 A 填写）。A 已交回三份 `*_filled.csv`，复核已应用项目 10 并构建交付 `ds-fb2-v1`；执行结果与证据见 `docs/A_FB2复核完成与ds-fb2-v1交付_v1.md`，交付摘要见 `docs/evidence/A_fb2_delivery_summary_v1.json`。

## 1. B 的 FB2 冻结与交付包已核验归档

- 来源：B 的 `feat/b-training-experiments` 分支提交 `355416952308056f0b61a0a75935a5a971b524ec`，`handoffs/A/FB2-local-gpu-v1-for-A.zip` 与 `handoffs/A/README.md`；包内原字节已归档到 `data/handoffs/received_from_B/FB2_local_gpu_v1_20261227/`（不入 Git）。
- ZIP：**400,765 字节**，SHA256 `35512cebd8e96fde433215da14d2562f1e3db66b7392a7f0788683d1a5ff0cff`；解压 15 个文件，内部 `SHA256SUMS.txt` 14 个文件全部匹配，ZIP CRC 通过。
- 冻结文件 `FB2.json` SHA256 `7fc6c0b7c19f035cc4870a2a80429ae63c2e6f855ae72b93007537db8c61beeb`：`branch=FB, round=2, model_version=FB1, protocol_sha256=35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`，绑定 FB1 历史 SHA256 `5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05`；20 张入选，顺序与 B 文档一致。
- C 原始交付：`FB1_official_events.jsonl` 20 条（SHA256 `cf35820a5549eba6dcd2918f23ec98d2e72e55441ca89e34c2349d8d834245a6`）、`FB1_official_predictions.jsonl` 100 条、`FB1_image_digest_map.jsonl` 100 条；20 事件全部 `model_version=FB1`、`bundle_sha256=4946de60599f309d1888d6e0e590135c5ff75592a3af91faee5d8e0cf0dc6313`、`error_type=total_amount`，与 20 张冻结 ID、预测及原图 SHA256 一致。
- 父版本 `ds-fb1-v1` 的 150 行 manifest 核对：20 张全部为无真值 `usage=pool`，无 `annotation_path`，图像与候选池原图哈希一致；不读取或使用测试内容。
- 重叠与新增：**9 张**与 `ds-rd3-v1` 重叠（0158/0373/0381/0400/0506/0536/0541/0579/0595；其中前 6 张亦在 RD2 体系中），可复用并复查；**11 张为新图**（0087/0102/0286/0308/0310/0338/0457/0461/0483/0493/0554）。

## 2. Label Studio 项目 10 与预标注

- 新增 `scripts/prepare_a_fb2_review.py`，建立独立项目 10「CORD v2 FB2 反馈回流复核 v1」（<http://127.0.0.1:8080/projects/10/data>），20 个任务，**0 条人工标注**；任务 data 保留 `sample_id`、`feedback_id`、`prediction_id`、`error_type`、`corrected_text`。私有计划 `data/handoffs/a_fb2_review_plan.json`。
- 新增 `scripts/preannotate_a_fb2_paddleocr.py`：
  - 11 张新图用本机缓存 PaddleOCR 3.2.0 预训练 `PP-OCRv5_server_det` + `en_PP-OCRv5_mobile_rec`（CPU、英文、显式本地权重）生成草稿，共 **161 条检测行**；
  - 9 张重叠图复用 A 在 `ds-rd3-v1` 已复核的标注生成预测（`model_version=reused-ds-rd3-v1-reviewed-v1`），共 **137 行**；
  - 20/20 任务各 1 条预测。设置摘要 `docs/evidence/A_fb2_setup_summary_v1.json`。
- 这些预测只是草稿，不是真值；FB1 本轮 AP50 为 66.82%，未达 70%，仅受控实验，不切入生产。

## 3. 草稿统计与 3 个待 A 填写页面

新增 `scripts/prepare_a_fb2_ai_draft.py`、`scripts/make_a_fb2_amount_confirm.py`；摘要 `docs/evidence/A_fb2_ai_draft_summary_v1.json`：

- 总草稿行 **298** = 自动草稿 **229** + 待 A 确认 **69**。其中 9 张重叠图 137 行复用 `ds-rd3-v1`（以蓝色自动行进入整图检查，仍需 A 在本轮整图页面复查并独立确认金额）；11 张新图草稿 161 行 = 自动 92 + 待确认 69。
- 待确认原因计数：`low_score` 60、`short_text` 16、`punct_heavy` 3、`repeat_run` 1、`confusable_token` 1。
- 逐图（总数/自动/待确认）：0087 9/8/1；0102 22/2/20；0158 14/14/0；0286 14/4/10；0308 24/11/13；0310 9/8/1；0338 11/4/7；0373 17/17/0；0381 12/12/0；0400 24/24/0；0457 12/8/4；0461 17/15/2；0483 11/9/2；0493 16/11/5；0506 8/8/0；0536 12/12/0；0541 9/9/0；0554 16/12/4；0579 9/9/0；0595 32/32/0。
- 金额候选 `data/audits/a_fb2_amount_confirm_v1.csv`：20/20 有候选；17 张明确总额按 B 逐图核对建议标“高”并预填，**3 张标“需你判”且 final_amount 留空**：
  - `cord_train_0102`：原图 Total 29,999，C 修正 79,000（Cash 50,000、Change 20,001 可旁证 29,999），候选 29999 待 A 判定；
  - `cord_train_0338`：仅见 THAI TEA 22,000 与 CASH 22,000，无明确 Total/Due 行，候选 22000 或 null 待 A 判定；
  - `cord_train_0541`：仅见 Sub Total 30,000、Tunai 30,000、Kembalian 0，无明确最终总额行，候选 30000 或 null 待 A 判定。
- 禁止为了“20 张均非空”补造金额；不可靠时可留 null 并写原因。B 的金额意见不是 A 的最终标签，A 需逐张对照原图独立确认。

## 4. A 现在唯一需要做的人工步骤

打开下面 3 个本地 HTML 页面，逐项选择并导出 CSV，把 3 个 `*_filled.csv` 放到项目根目录的上一级 `C:\Users\MR\Desktop\人工智能大作业\`（文件名保持导出的 `a_fb2_*_filled.csv`）：

1. 不确定文字确认：`data/audits/a_fb2_text_confirm_v1.html`（**69 行**，仅 11 张新图；含放大裁片/上下文/整图定位；导出 `a_fb2_text_confirm_v1_filled.csv`）
2. 整图扫漏检查：`data/audits/a_fb2_image_check_v1.html`（**20 图**；蓝框=自动/复用行，橙框?=待确认行；9 张复用 RD3 已复核标注的图也在此页复查；导出 `a_fb2_image_check_v1_filled.csv`）
3. 金额独立确认：`data/audits/a_fb2_amount_confirm_v1.html`（**20 图**；0102/0338/0541 标记“需你判”且金额留空；导出 `a_fb2_amount_confirm_v1_filled.csv`）

说明：
- 页面引用的本地资源已校验无缺失（文字页 138、整图页 40、金额页 40 个引用全部存在）。
- 前瞻计时模板 `data/handoffs/a_fb2_timing_log_v1.csv`（20 行，`branch_round=FB2`，其余空白）保持不填；未知或未记录的有效耗时保持空白，不把批量确认页时间或服务器时间当作人工耗时。
- 当前项目 10 仍为 0 条人工标注；未伪造任何人工确认。在 A 交回 3 份 CSV 之前，不写项目 10 最终标注、不构建 `ds-fb2-v1`、不宣称 B 已验收或 FB2 已训练。

收到 3 份 CSV 后：应用脚本写入项目 10 标注与导出 → 构建 `ds-fb2-v1`（**64 train / 6 val / 80 无真值 pool，父版本 `ds-fb1-v1`**，保留原 44+6 字节与锁定测试摘要不变）→ 产出 ZIP/摘要 → 交 B 验收、`receipt_b validate`、预检并安排 FB2 GPU 训练。
