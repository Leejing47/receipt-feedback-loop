# A FB1（local-gpu-v1）复核完成与 `ds-fb1-v1` 交付（2026-12-27）

本文件记录 A 完成 B 冻结的 GPU 版 FB1 20 图复核、本机项目 4 回填导出、以及独立快照 `ds-fb1-v1` 构建自检的证据。旧 CPU 批次仅作历史材料，不计入本 FB1；本次运行身份为 `local-gpu-v1` + R0 GPU 反馈。

## 1. 输入与溯源

- B 冻结包：`FB1-local-gpu-v1-to-A.zip`，bundle SHA256 `ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c`
- protocol SHA256：`35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`
- 冻结选样 `FB1.json`（副本已受控归档 `docs/data/FB1_selection_gpu_runtime.json`）：SHA256 `5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05`，20 图（amount 9 / wrong_text 11）
- 归档内 `R0_official_events.jsonl` SHA256 `a571b8bd373aa86a4e6d21e35bf6213bbf5aee546b8e579b5557fd26a81fae6e`（20 行独立事件）；预测/图片映射及 20 张 pool 原图逐张 SHA/尺寸/反馈一致性已核对通过

## 2. 用户交回的 3 份确认 CSV（归档副本字节未改）

A 将三份导出表放在工作区根目录，脚本只读取并复制归档到忽略目录 `data/handoffs/received_from_user/fb1_confirm_20261227/`：

| 文件 | 行数（不含表头） | 字节 | SHA256 |
| --- | ---: | ---: | --- |
| `a_fb1_text_confirm_v1_filled.csv` | 80 | 13,442 | `ce63644d72144960406724c268f9bdc2ff848f91b2e62460da092b9722fb3ab2` |
| `a_fb1_image_check_v1_filled.csv` | 20 | 1,113 | `99d1e217175966e793e8ae092227f5ecb5fddd452de0f565976b718cabbf268a` |
| `a_fb1_amount_confirm_v1_filled.csv` | 20 | 7,333 | `05f6713dc66967e8a4ca05084231e0c6d0f29ecbc92c3dda64be4de34c20a626` |

- 原始 CSV 无 `reviewer` 列、无 `reviewed_at` 列；提交与操作者为 A 本人，规范化审计按提交者补记 `reviewer=陈泳锟`，`reviewed_at` 保持空白/`null`，不使用文件 mtime 或服务器提交时间冒充人工时间。
- 计时模板 `data/handoffs/a_fb1_timing_log_v1.csv` 20 条保持空白，`actual_manual_seconds=null`；C 的 20 条服务器提交跨 0.631353 秒是系统提交时间，不是人工耗时。

## 3. 人工确认结果与规则

### 3.1 文字确认（80 行全部有决定：确认可读 48 / 删除框 32；无标记不可读）

- 80 行 = 12 张新图的 78 条 OCR 不确定行 + 2 条复用反馈行（`0080` L6、`0244` L3）。
- 7 行改字（均按 A 确认表原样应用）：
  - `0037` L8 `-13,500` → `.13,500`
  - `0182` L2 `1ROASTED MT (R )` → `1 ROASTED MT (R )`；L17 `+` → `1`
  - `0214` L5 `26.000` → `26,000`；L11 `5.300` → `5,300`；L19 `190.400` → `100,000`
  - `0244` L3 `BASO TAHU BIHLN` → `BASO TAHU BIHUN`
- 复用反馈行：`0244` L3 更新为 B 反馈候选 `BASO TAHU BIHUN`；`0080` L6 复核保留既有 `Jumlan Item`（不采用反馈候选 `Jumlah Item`）。
- A 确认的 `0214` L7 `Dendens PDS`、L10 `TAX 102`、L15 `2.00 ITEMS`、`0182` L8 `SUBAR HALF`、`0058` L25 `15,000,00` 等疑似/特殊印刷内容均按 A 最终文字保留，不擅自改写。

### 3.2 整图检查（20 行：通过/复用通过 9，需修正 11）

- 通过：`0012/0030/0058/0069/0070/0074/0080/0195/0244`。
- 需修正：`0017/0037/0059/0182/0183/0205/0214/0114/0120/0157/0015`。
- 删除草稿多余/噪声框共 **32 个**：整图备注列明 30 行（`0017` 1-4,21；`0037` 1；`0059` 1-5；`0182` 1；`0205` 1-4；`0214` 1-4,22-24；`0114` 1-5；`0120` 1；`0157` 1），另有文字确认页明确 `删除框` 的 `0214` L9/L14 两行，共 32。
- 补 **6 个可读漏框**（按原图放大与像素定位核对，确认不与既有框重叠）：
  - `0015` L1/L3 左侧各补 `1`：`[330,2130,405,2211]`、`[329,2220,403,2306]`（与既有数量框留白风格一致）
  - `0183` L1 左侧补 `1`：`[340,2126,428,2204]`
  - `0205` L8/L12 左侧各补 `1`：`[86,786,138,830]`、`[84,832,136,872]`
  - `0114` L26 `CHANGE` 同行右侧补 `0`：`[800,1120,834,1168]`
- 草稿补漏候选中，`0114` 底部 `Barang yang` 残缺行与 `0182` 底部撕口残缺行未被 A 整图备注要求加入，按人工决定不补框；记录于 `missing_hints_not_added`。

### 3.3 金额确认（20/20 确认金额，0 null）

- `a_fb1_amount_confirm_v1_filled.csv` 20/20 均选 `确认金额`；规范化审计表 `data/audits/a_fb1_amount_review_v1.csv`（SHA256 `18d27402ea07274d45fdc07bb7f7236ff4125736b76113aa2ef50c36f77112c5`）20/20 非空可靠。
- `cord_train_0182`：A 独立核对确认 **18,000**，未采用 B 反馈候选 22,500（原图 TOTAL SALES 22,500 − T-CASH DISC 4,500 = T-CASH 18,000）。其余 19 张与候选一致。
- 明细：`data/audits/a_fb1_amount_apply_v1.json`。

### 3.4 口径声明

`visual_text_accuracy_certified=false`：A 逐条确认 80 行并完成 20 张整图检查/补漏/改字与 20/20 独立金额确认；12 张新图的 132 条高置信自动行与 8 张复用图沿用既有 121 框按整图级检查保留，未逐字重新转写，不宣称全量视觉文字准确率已认证。PaddleOCR 3.2.0 仅作草稿，非 R0/RD1/RD2 推理。

## 4. 项目 4 回填与受控导出

- 新增 `scripts/apply_a_fb1_review.py`：校验三份回传 CSV 与草稿/template 的逐行对应及复用先验快照 SHA；构建 `rectanglelabels(text_line)` + `textarea(transcription)` + `choices(legibility)` region，通过公开 API 写入本机 Label Studio 项目 4 的 FB1 20 个任务（234–253，1 条 R0 预测/任务保留），回读核对后导出。
- 项目 4 共 41 任务 = 旧 21 个（标注未改动）+ FB1 20 个；最终标注 20/20 非取消。
- 受控导出：
  - `data/handoffs/a_fb1_review_export_final_v1.json`（FB1 20 任务，本地私有）：SHA256 `fabf911ffba0f1eec5873c143717c3e8d4a2238093caf88e0e692a8026934dbb`
  - `data/handoffs/a_fb1_project4_export_full_v1.json`（项目 4 全量 41 任务，本地私有）：SHA256 `9c82475c7811bfbf89fe26a223023856e91ef5e3504b745350582833c16f2679`
- 映射保留：`docs/evidence/A_fb1_task_mapping_v1.csv`（20 行，含 task_id/feedback_id/prediction_id/idempotency_key/annotation_id），并嵌入交付摘要与受控导出 task data。
- 受跟踪证据：
  - `docs/evidence/A_fb1_review_export_summary_v1.json`（SHA `49413730977e4562f840c64ba52c8c16278d7f00dadc21caad9e873fd60466e0`）
  - `docs/evidence/A_fb1_human_confirmation_v1.json`（SHA `961ca0c3ca8a97a7335bcc47fc709e091ab2a7c39aea19adabd24e9e4a63500a`）
  - `docs/evidence/A_fb1_task_mapping_v1.csv`（SHA `023a6d893fdf2e4d8376e7691e0f8a9914d73c859200eeb344f1170325510ea4`）
- 私有审计：`data/audits/a_fb1_review_apply_v1.json`、`data/handoffs/a_fb1_final_plan.json`、`data/handoffs/a_fb1_project4_export_full_v1.json`。

## 5. `ds-fb1-v1` 构建与自检

新增 `scripts/build_a_fb1_v1.py`，以本地 `ds-r0-v1` 为直接父版本（独立 FB1 快照，**不**基于 RD1/RD2 父链）：

- `parent_version=ds-r0-v1`，沿用 `source_revision` / `label_schema_version=text_line-v1` / `locked_test_sha256`；未加入测试内容。
- 规模：**44 train（初始 24 + FB1 20）/ 6 val / 100 pool（无真值）**，共 150 图 / 50 标注 / 202 ZIP 文件。
- 初始 24 train 图及标注、固定验证 6 图与标注与父快照逐字节一致（30 旧标注统计 587 框 = 587 可读 + 0 不可读）；余 100 pool 图逐字节保留且无任何真值字段。
- FB1 新 20 标注：**305 框 = 305 可读 + 0 不可读**（全 ASCII）；12 新图 181 框（新增补框 3、删草稿噪声 32），8 复用图 124 框（沿用既有框 121、新增补框 3）；金额 20/20 非空。总计快照 892 框 = 892 可读 + 0 不可读。
- 产物（本地未入 Git 原始数据）：
  - 快照目录：`data/snapshots/ds-fb1-v1/`
  - ZIP：`C:\Users\MR\Desktop\人工智能大作业\receipt-feedback-loop\data\snapshots\ds-fb1-v1.zip`，**320,700,481 字节**，SHA256 `da5fb20464e2870d7da8c9129639d593870005273603cb1ce47614ecbf0f5681`
  - `samples.jsonl` SHA256 `522d2b0d27eaa0d8ef8467f483bd14b716655800955e3c4de6c247363052d4f3`
  - `snapshot.json` SHA256 `21f04f89195c01a383fff217cfd194975c4db9c594fbc954c85f32e8be88ea4c`
  - 交付摘要（受跟踪）：`docs/evidence/A_fb1_delivery_summary_v1.json`

## 6. 交付动作与后续

- 给 B 的说明已放本地忽略目录 `data/handoffs/outbox/给B_ds-fb1-v1交付与FB1复核结果_20261227.md`；需把 `data/snapshots/ds-fb1-v1.zip` 与已推送 Git 的交付摘要/证据交给 B。
- B 收到后自行 validate 与训练预检，通过即 GPU 开训 FB1；A 尚未收到 B 预检或训练结果，不写成已验收。
- 原始反馈 JSONL 未入 Git；未共享任何 Token；旧 CPU FB1 不追补。
