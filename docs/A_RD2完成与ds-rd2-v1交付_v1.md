# A RD2 复核完成与 `ds-rd2-v1` 交付（2026-12-27）

本文件记录 A 完成 RD2 人工确认应用、项目 8 最终标注导出与 `ds-rd2-v1` 构建自检的证据。旧准备记录见 `docs/A_RD2准备与FB1旧CPU批次核对_v1.md`；FB1 规则不变：旧 CPU 批次仅作旧材料，不计入新 FB1。

## 1. 用户交回的 3 份确认 CSV（源文件未修改）

用户将以下文件放在工作区根目录 `C:\Users\MR\Desktop\人工智能大作业`，脚本只读取并复制归档到忽略目录 `data/handoffs/received_from_user/rd2_confirm_20261227/`，不修改源文件：

| 文件 | 行数 | 字节 | SHA256 |
| --- | ---: | ---: | --- |
| `a_rd2_text_confirm_v1_filled.csv` | 146 | 16,452 | `f32765fbaf38150c282ce0452fc25e7df1b037807edb89badb7912a59201d707` |
| `a_rd2_image_check_v1_filled.csv` | 20 | 1,362 | `23e87d4509647a9f320d174b4729b0a76a212e0321e5fe77558a2ba25827df32` |
| `a_rd2_amount_confirm_v1_filled.csv` | 20 | 1,359 | `51f8bdac7acc723b1daec1b89efd72420a98ca2c6b620c1cbf5d6943cc6d4ace` |

三份 CSV 的 `reviewer` 列均为空；提交与操作者为 A 本人陈泳锟，因此在规范化审计记录中补记 `reviewer=陈泳锟`，原始 CSV 未改动。`reviewed_at` 分别为 `2026-12-26 23:36`（文字）、`2026-12-26 23:50`（整图）、`2026-12-26 23:57`（金额）。

## 2. 人工确认结果与应用规则

### 2.1 文字确认（146 行全部有决定）

- `确认可读` 84 行（其中确认时改字 20 行），`删除框` 58 行，`标记不可读` 4 行（均在 `cord_train_0706` 的 L1/L3/L7/L8）。
- 按 A 2026-12-27 确认，对 3 处放大原图后可明确看出的 OCR 笔误做覆盖修正：
  - `cord_train_0374` L15 `lotal Item:` → `Total Item:`
  - `cord_train_0595` L32 `Kesbalian` → `Kembalian`
  - `cord_train_0060` L6 `Pocky Chacolate` → `Pocky Chocolate`
- 其余保留的疑似行尊重 A 确认表原样，不擅自改写。

### 2.2 整图检查（20 行：通过 3 / 需修正 17）

- 通过 3 张：`cord_train_0373`、`cord_train_0271`、`cord_train_0595`。
- 需修正 17 张共删除 68 个多余框（含 0706 的 1–8、18–22，0030 的 18–25，0195 的 8/10/12/14/19 等自动噪声框）。
- 后发生的整图检查对 `cord_train_0706` L2 `JUICE`（文字表曾选“确认可读”）判定为多余框，最终按较晚的整图检查删除；其余文字表删除/不可读行与整图多余框一致。
- 共补 5 个可读 `text_line` 框（均有放大预览核对）：
  - `cord_train_0183` `15,000` `[1490, 2645, 1775, 2765]`（A 于 2026-12-27 明确确认补框）
  - `cord_train_0541` `0` `[329, 610, 351, 651]`（L8 `Kembalian` 右侧漏框）
  - `cord_train_0557` `1` `[107, 770, 124, 813]`（L7 `STRAWBERRY` 左侧漏标）
  - `cord_train_0536` `1` `[67, 763, 85, 794]`、`1` `[67, 797, 86, 829]`（L6、L8 左侧各漏一个 `1`）
- 370 条 PaddleOCR 预标注草稿行经文字决定、整图删框和补框后，最终为 **306 个框，全部可读，0 个不可读框**（4 个“标记不可读”框均位于 0706 被整图判定为多余的 L1/L3/L7/L8，最终删除）。306 框全部为 ASCII 字符。

### 2.3 金额确认（20/20 确认）

- `a_rd2_amount_confirm_v1_filled.csv` 20/20 均选 `确认`，无 `不可靠(null)`；`0183=15000`、`0030=9000` 由 A 独立判定，其余 18 张也逐行确认。
- 规范化审计表 `data/audits/a_rd2_amount_review_v1.csv`（SHA256 `ef24c7478295f445b3fd8f3df5201c4a11e78702b98dfbfd2c5e27dedd20b20c`）保持 20/20 可靠非空；最终金额写入快照标注与私有最终计划。
- 三份金额确认表/审计审计细节：`data/audits/a_rd2_amount_apply_v1.json`。

### 2.4 计时

- A 使用本地 HTML 确认页批量填写 3 份表，未逐图记录起止、暂停和恢复时间；`data/handoffs/a_rd2_timing_log_v1.csv` 保持空白，`actual_manual_seconds=null`。按约定未知留空，未使用 LS `lead_time` 或估算倒填。

## 3. 项目 8 最终标注与导出

- 新增 `scripts/apply_a_rd2_review.py`：校验 3 份 CSV 与草稿的逐行对应、应用删除/改字/补框、构造 `rectanglelabels(text_line)`+`textarea(transcription)`+`choices(legibility)` 三部分 region，经公开 API 写入本机 Label Studio 项目 8 的 20 个任务，并回读、导出核对。
- 项目 8 现有 20/20 非取消人工标注（无预测混入标注）；预标注仍为 PaddleOCR 预训练模型草稿，不是 R0/RD1 推理。
- 最终导出 `data/handoffs/a_rd2_review_export_final_v1.json`，SHA256 `5b8e38fa32866bead88eca83b9bcd82b92f2f6920ecdf92580b52ca74bb42e83`；20 图 / 306 框 = 306 可读 + 0 不可读。
- 受跟踪证据：
  - `docs/evidence/A_rd2_review_export_summary_v1.json`
  - `docs/evidence/A_rd2_human_confirmation_v1.json`
  - 私有完整审计：`data/audits/a_rd2_review_apply_v1.json`、`data/handoffs/a_rd2_final_plan.json`

## 4. `ds-rd2-v1` 构建与自检

新增 `scripts/build_a_rd2_v1.py`，从本地 `ds-rd1-v1` 快照出发：

- 父版本声明为 `ds-rd1-v1-dotfix1`；在训练副本对 `cord_train_0650` 的 `annotations/cord_train_0650.json` 做与 B 回执相同的单字节修订：行 `7af1e20597e3` `·100,000` → `.100,000`，修订后标注 SHA256 `910bf2e272f8042a6dee4bbc4c9e93ff53c23f683987e6be41e05b0a19ac28ce` 与 B 目标完全一致；其余字节变动仅 3 文件（快照元数据、`samples.jsonl`、该标注）。未把未修订本地包冒称 dotfix1。
- 规模：**64 train（原 44 + 新增 20）/ 6 val / 80 pool（无真值）**，共 150 图 / 70 标注 / 222 个 ZIP 文件。
- 原有 44 张训练图像、固定验证集 6 张图与标注（除 0650 单字符修订）、80 张保留 pool 图像均与父快照字节一致；原 50 张已有标注统计 971 框 = 961 可读 + 10 不可读；加 RD2 新 20 张 306 框后总计 1,277 框 = 1,267 可读 + 10 不可读。
- 新 20 张全部 `text_line-v1`；金额 20/20 非空；无 pool 真值字段；ZIP CRC 测试通过且 222 文件与目录字节逐项一致。
- 产物（本地，不入 Git 原始数据）：
  - 快照目录：`data/snapshots/ds-rd2-v1/`
  - ZIP：`C:\Users\MR\Desktop\人工智能大作业\receipt-feedback-loop\data\snapshots\ds-rd2-v1.zip`，**320,717,031 字节**，SHA256 `9d4b0f673970da1ec7dfb5cc19c714e89b792de78c6b7bc085e0b52b9bc5299e`
  - `samples.jsonl` SHA256 `c066f4599f191e5d597e420c6345cfea7925794e1b0f343e67337aa9002ece7c`
  - `snapshot.json` SHA256 `55f3ab96e9e90cfc5a3a2b923dd931f0316569106b567a239f1533c19483951e`
  - 交付摘要（受跟踪）：`docs/evidence/A_rd2_delivery_summary_v1.json`
- **口径声明：**`visual_text_accuracy_certified=false`。A 已逐条确认 146 条不确定行并完成 20 张整图删框/补框检查，但高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。

## 5. 交付动作与后续

- 用户需把 `data/snapshots/ds-rd2-v1.zip` 与已推送的交付摘要（或整个最新 A 分支）交给 B；B 预检通过后即可直接开训 RD2。A 尚未收到 B 的预检/训练结果，不写成已验收。
- 新 FB1 仍等待 C 在新 GPU 运行时 R0（bundle `ee521eae…fe49`、protocol `35791aa0…4cff`）采集真实错误反馈并由 B 验批冻结 ID；旧 CPU FB1 不追补、不标注。
- RD3/FB2/FB3 及报告最终合并待后续轮次结果。
