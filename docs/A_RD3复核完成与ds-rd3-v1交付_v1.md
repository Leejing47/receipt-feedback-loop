# A：RD3 复核完成与 ds-rd3-v1 交付（2026-12-27）

## 1. 本轮来源与输入

- B 的回执 `data/handoffs/received_from_B/给成员A_FB1验收开训与RD3准备_20261227.md`（归档副本 `data/handoffs/received_from_B/给成员A_FB1验收开训与RD3准备_20261227.md`，3,334 字节、SHA256 `c1ced5964fa84494bbecd47aaab08c3ac6a608d7b902b0b553cc44b1c7c4180b`）给出 RD3 冻结要求：父版本 `ds-rd2-v1`，目标 **84 train / 6 val / 60 无真值 pool**，保留既有 64 train + 6 val 图与标注原字节，保留来源与测试锁，不加入测试内容；使用 `text_line-v1`；金额独立确认，未知耗时留空；`cord_train_0037` 与 FB1 重叠，可按名单复用并复查。
- RD3 选样原件保存为 `docs/data/RD3_selection.json`（2,510 字节，SHA256 `17a64ef3625d22fcceff64e4dfa09c93c294cbfc2f39c428bb2dcee2004ee375`）：`branch=RD, round=3, model_version=RD2, protocol_sha256=35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff, created_at=2026-12-27T04:35:52.809011+00:00`，20 张按冻结顺序（`cord_train_` 前缀）：`0603,0579,0241,0783,0509,0660,0671,0191,0400,0450,0725,0506,0574,0503,0795,0304,0324,0454,0037,0630`。选样理由为 `strategy=random, seed=2029`；20 张在 `ds-rd2-v1` 全部为无真值 pool，图像 SHA256 与父快照一致。
- 用户交回三份 RD3 确认 CSV（工作区根目录，原件未改），已校验后原样归档到本地忽略目录 `data/handoffs/received_from_user/rd3_confirm_20261227/`（原始 CSV 不入 Git）：

| 文件 | 字节 | SHA256 | 行数 |
| --- | ---: | --- | ---: |
| `a_rd3_text_confirm_v1_filled.csv` | 21,530 | `baf780c8f5d423e9eaa65ac85b257710a908f71c215e74fd827cbb3fe37a05a2` | 191 |
| `a_rd3_image_check_v1_filled.csv` | 1,439 | `0e2ae681afc0174f6b5af2aa4335e08cc50ef4e1141fedc189c71f49cf88c632` | 20 |
| `a_rd3_amount_confirm_v1_filled.csv` | 1,381 | `e9f9ee2652b654627c92d5151b9348131a865d4fb5ba30ada7154f779d39fcc4` | 20 |

三份原始 CSV 的 `reviewer` 列均为空；提交者/操作者为 A 本人，按与 FB1/RD2 相同的规范在规范化审计记录中补记 `reviewer=陈泳锟`，原始 CSV 未修改。`reviewed_at` 保留 CSV 原值（文字全 `2026-12-27 13:34`、整图全 `2026-12-27 13:21`、金额全 `2026-12-27 13:32`）。

## 2. 人工确认决定（A 陈泳锟）

### 2.1 不确定文字行：191 行

草稿计划 413 行 = 222 自动行 + 191 待确认行（`scripts/prepare_a_rd3_ai_draft.py`）。A 对 191 行逐行决定（`decision`）：

- `确认可读` 127 行（其中 **改字 34 行**）；
- `删除框` 57 行（`final_text` 为空）；
- `标记不可读` 7 行（保留框、`legible=false`、`text=""`）：`0671` L5 `ototal`、L7 `stal`；`0795` L11 `DIHUN CAFUR`、L23 `KEIALI`；`0454` L3 `|2,500`、L5 `|2,500`、L11 `!50,000`。

34 行改字（草稿 OCR 文本 → A 确认文本）：

- `0603`：L14 `-` → `1`
- `0509`：L10 `me63,` → `53,`；L13 `64,000` → `54,000`
- `0660`：L9 `WHE M` → `WH3 M`；L14 `2` → `1`；L16 `Offer dise 45 X` → `Offer dise 45 Z`；L18 `RES M` → `RE5 M`
- `0191`：L5 `p` → `1`；L8 `-` → `1`
- `0450`：L4 `r` → `1`
- `0506`：L10、L12 `-20,000` → `.20,000`
- `0574`：L7 `RASD` → `RASO`；L11 `spoef` → `1`；L12 `NASI RUTIH` → `NASI FUTIH`；L15 `equruef` → `1`；L18 `A.NINERAL GOLAS` → `A.MINERAL GELAS`；L22 `=` → `,`；L26 `TAX 10.00 X` → `TAX 10.00 %`；L34 `KEBALI` → `KEMALI`
- `0503`：L10 `TAXI ST` → `TAX1 ST`；L18 `Te40000` → `40000`
- `0795`：L10 `143,636` → `1 43,636`；L15 `4.34` → `4,364`；L18 `48.000` → `48,000`；L19 `GRAD TOTAL` → `GRAND TOTAL`
- `0324`：L5 `I medium tub` → `1 medium tub`；L9 `TOTALI` → `TOTAL`
- `0454`：L4 `1 ReaL MIlK CHOCO BREad` → `1 REAL MIlK CHOCO BREAD`
- `0037`（复用 FB1 草稿复查，5 行）：L1 `13,500` → `.13,500`；L4 `12,273` → `.12,273`；L6 `1,227` → `.1,227`；L9 `14,000` → `.14,000`；L11 `500` → `.500`

### 2.2 整图检查：20 张

- `通过` 3 张：`0660`、`0671`、`0037`（备注为空，无增删改）。
- `需修正` 17 张：备注已转写为显式框号集合（`scripts/apply_a_rd3_review.py` 中 `IMAGE_DELETIONS`/`ADDITIONS`/`AUTO_BOX_EDITS`，并对每条备注做关键字校验）。
- 整图备注共标记删除 **64** 个草稿标注行；与文字确认表的 `删除框` 重叠 **54** 行（均为同一删除决定，无“确认可读被整图删除覆盖”的行），仅整图删除的自动行 **10** 条：`0783` L1 `XXI`、L2 `cafe`；`0400` L2 `SOLARIA`；`0450` L1 `20/3/2017`、L14 `52%19:26`；`0725` L1 `Ch`；`0574` L4 `AFUNG`、L6 `AFUNGAFUNG`、L29 `AFUN`；`0324` L1 `llaollao.`。另有文字表独有的 `删除框` 3 条：`0725` L18 `3`；`0630` L21 `Yo0 0`、L25 `500 044 900 4002 1004 2040 429`。
- 草稿 413 行共删除 **67** 行（54 重叠 + 10 仅整图 + 3 仅文字），保留原草稿 **346** 行（339 可读 + 7 不可读）。

**补框 7 个**（均为 A 整图备注要求；bbox 经放大裁图 PaddleOCR 与像素连通域定位；所有新框不与保留框重叠）：

| 样本 | 新 line_id | 文本 | bbox_px | 锚点/位置 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `cord_train_0579` | `1250e73a2434` | `1` | [90,404,100,422] | L4 前 | 备注“4 的左边有一个 1 没有框”；像素连通域 [93,406,97,421] |
| `cord_train_0241` | `16541d181ce2` | `1` | [68,352,80,370] | L8 前 | 备注“8 的左边…有一个 1 没有框”；放大裁图 OCR [68,352,79,370]、像素 [71,353,74,369] |
| `cord_train_0241` | `40352dd3a05e` | `1` | [68,377,80,395] | L11 前 | 备注“11 的左边…有一个 1 没有框”；像素 [72,378,76,395]，对齐数量列框 |
| `cord_train_0241` | `5479731cdd5d` | `1` | [452,497,462,515] | L14 后 | 备注“14 的右边…有一个 1 没有框”；像素 [455,499,459,514] |
| `cord_train_0450` | `efff51b58fc0` | `0` | [1580,2040,1637,2137] | L12 后 | 备注“12 右边有一个 0 没有框”；放大 OCR/像素连通域 [1586,2043,1631,2133] |
| `cord_train_0795` | `814d353b319b` | `Z` | [795,2678,848,2758] | L16 后 | 备注“16 那个的右边有一个 Z 没有框”；放大 OCR 读整行为 `TAX 10.00 Z`，右侧字形像素约 x≈800–840、y≈2685–2750 |
| `cord_train_0630` | `76de7974940d` | `574,255` | [534,786,700,826] | L22 后 | 备注“TOTAL 的右边的 574,255 没有框”；像素与 OCR 确认 TOTAL 行 y790–821 另有独立金额 `574,255`，下方 y836–888 已有 L23（Master 行 574,255）保持 |

**扩展修正 1 框**（自动行，不改数量）：

- `cord_train_0574` L10：原 `43`、bbox `[892,1623,959,1672]` → 文本 `43.636`、bbox `[890,1620,1066,1680]`。依据 A 备注“43.636 的左边同一行还有一个 43.636，图中只框了 43”；放大 OCR 与像素核对左侧实例完整为 `43.636`（右侧已有 L8 `43.636` 保持）。

### 2.3 金额确认：20/20

A 在本地金额确认页对照原图/总额区放大裁图逐行选择 `确认`，20/20 最终金额非空、格式合法、全部等于界面所示候选（无改数、无 `null`）；其中 6 张原标“需你判”（`0579`、`0509`、`0671`、`0506`、`0503`、`0037`）由 A 明确确认，未把 AI 候选直接当真值：

| 样本 | 最终金额 | 样本 | 最终金额 | 样本 | 最终金额 | 样本 | 最终金额 |
| --- | ---: | --- | ---: | --- | ---: | --- | ---: |
| 0603 | 81000 | 0579 | 20000 | 0241 | 49500 | 0783 | 50000 |
| 0509 | 53999 | 0660 | 115500 | 0671 | 20000 | 0191 | 33500 |
| 0400 | 110000 | 0450 | 21000 | 0725 | 72500 | 0506 | 20000 |
| 0574 | 57900 | 0503 | 40000 | 0795 | 48000 | 0304 | 35000 |
| 0324 | 39200 | 0454 | 45000 | 0037 | 13500 | 0630 | 574255 |

### 2.4 与 FB1 重叠样本 `cord_train_0037`

- `0037` 在 `ds-rd2-v1` 是无真值 pool；RD3 草稿复用 `data/snapshots/ds-fb1-v1/annotations/cord_train_0037.json`（SHA256 `1a05c752bd548c247f2c6ad4871175c79a2e71ccdefd9f73b15efc3787f3f726`，12 行，`total_amount=13500`）作为复查草稿，并已校验草稿与 FB1 原标注逐行一致。
- A 在 RD3 复查中确认 12 行均保留，`line_id` 沿用 FB1 的 12 个 ID、bbox 完全一致，5 行文本按上表订正前导点；金额 `13500` 由 A 再次独立确认。未修改 `ds-fb1-v1` 任何字节；该复用及 5 行差异在 `A_rd3_human_confirmation_v1.json` 与 `A_rd3_delivery_summary_v1.json` 中显式披露。

### 2.5 人工耗时

A 使用本地 HTML 确认页批量填写 3 份表，未逐图记录真实起止/暂停时间；前瞻计时模板 `data/handoffs/a_rd3_timing_log_v1.csv`（20 行仅预填 `sample_id/task_id/RD3/A`，其余空白，SHA256 `8b1e5adf87e78ff3b59d080f3a2100a0873bc52871851ece3827235100104e42`）保持空白，所有 `actual_manual_seconds=null`；未使用 `lead_time` 或估算倒填。

## 3. 项目 9 写入与最终导出

- 新增 `scripts/apply_a_rd3_review.py`：校验模板与回填 CSV 身份列逐行一致（191/20/20 行，金额 20/20 确认非空）、0037 与 ds-fb1-v1 复用一致、整图备注关键字与显式集合、补框/扩展框不重叠、全部最终文本 ASCII；通过公开 API 向本机 Label Studio 项目 9（任务 254–273）写入 20 条人工标注（annotation id 234–253），回读规范化校验一致；2 条已存在预测保留（19 张 PaddleOCR 预训练 `paddleocr-3.2.0-pretrained-en-v000` + 0037 `reused-ds-fb1-v1-reviewed-v1`），未动项目 1–8。
- 导出私有全量 `data/handoffs/a_rd3_review_export_final_v1.json`（620,605 字节，SHA256 `eb761df71779dd1b48aa65b57a5ef2df794b499db9c527fdb2e4c55c1d1f86d7`）；最终 **20 图 / 353 框 = 346 可读 + 7 不可读**，全部 ASCII，每图唯一 `line_id`/bbox。

| 样本 | task_id | annotation_id | 框 | 可读 | 不可读 | 金额 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| cord_train_0603 | 254 | 234 | 24 | 24 | 0 | 81000 |
| cord_train_0579 | 255 | 235 | 9 | 9 | 0 | 20000 |
| cord_train_0241 | 256 | 236 | 26 | 26 | 0 | 49500 |
| cord_train_0783 | 257 | 237 | 9 | 9 | 0 | 50000 |
| cord_train_0509 | 258 | 238 | 10 | 10 | 0 | 53999 |
| cord_train_0660 | 259 | 239 | 30 | 30 | 0 | 115500 |
| cord_train_0671 | 260 | 240 | 12 | 10 | 2 | 20000 |
| cord_train_0191 | 261 | 241 | 34 | 34 | 0 | 33500 |
| cord_train_0400 | 262 | 242 | 24 | 24 | 0 | 110000 |
| cord_train_0450 | 263 | 243 | 12 | 12 | 0 | 21000 |
| cord_train_0725 | 264 | 244 | 14 | 14 | 0 | 72500 |
| cord_train_0506 | 265 | 245 | 8 | 8 | 0 | 20000 |
| cord_train_0574 | 266 | 246 | 26 | 26 | 0 | 57900 |
| cord_train_0503 | 267 | 247 | 17 | 17 | 0 | 40000 |
| cord_train_0795 | 268 | 248 | 14 | 12 | 2 | 48000 |
| cord_train_0304 | 269 | 249 | 28 | 28 | 0 | 35000 |
| cord_train_0324 | 270 | 250 | 8 | 8 | 0 | 39200 |
| cord_train_0454 | 271 | 251 | 12 | 9 | 3 | 45000 |
| cord_train_0037 | 272 | 252 | 12 | 12 | 0 | 13500 |
| cord_train_0630 | 273 | 253 | 24 | 24 | 0 | 574255 |

- 受跟踪证据：`docs/evidence/A_rd3_review_export_summary_v1.json`（SHA256 `874ddcc8f7dfa7a0808f77c04c906767d8739a2b90931763e35f57cb8ac14bd3`）、`A_rd3_human_confirmation_v1.json`（SHA256 `74700bdec3b5a4e613d042053a3838c56ecd3059eedd3e1b5351f2b35e6f2b49`）、`A_rd3_task_mapping_v1.csv`（2,070 字节，SHA256 `24848ed10e033397ea7779a29b4ae8e0671ad56a4159de716c7851dc48435f4a`）；私有最终计划 `data/handoffs/a_rd3_final_plan.json`、审计 `data/audits/a_rd3_amount_review_v1.csv`（SHA256 `082269253de9e89f87a63249efc7a771640baab9b7d72618892d0c38786ef1d6`）、`a_rd3_amount_apply_v1.json`、`a_rd3_review_apply_v1.json`（留在本地忽略目录，不入 Git）。

## 4. ds-rd3-v1 构建与自检

- 新增 `scripts/build_a_rd3_v1.py`：父快照 `data/snapshots/ds-rd2-v1`，校验选样/导出/摘要/金额审计/任务映射/验收证据身份；既有 64 train + 6 val 的图像与标注逐字节复制且 SHA 核对不变；20 张新增图来自父快照无真值 pool，图像字节与 pool SHA 一致；0037 进入 train 并保留 FB1 line_id 与 5 处文本订正、金额 13500；其余 pool 60 张保留无真值且图像字节不变。
- 构建结果（`data/snapshots/ds-rd3-v1/` 本地，不入 Git）：**84 train / 6 val / 60 无真值 pool**，150 张图、90 个标注文件、共 242 个文件；父版本 `ds-rd2-v1`；`source_revision=7f0115a4b758a71d6473b8d085751692da2fef98`、`label_schema_version=text_line-v1`、`locked_test_sha256=b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27` 保持不变。
- 统计：
  - 既有 64 train + 6 val（70 标注）：**1,277 框 = 1,267 可读 + 10 不可读**（与 `ds-rd2-v1` 逐字节相同）；
  - 新增 20 图：**353 框 = 346 可读 + 7 不可读**，金额 20/20 非空；
  - 合计 90 标注：**1,630 框 = 1,613 可读 + 17 不可读**。
- 产物：`data/snapshots/ds-rd3-v1.zip` **320,732,872 字节**，SHA256 `3df32e58ed76c2edfe468c59ef8fbf14937c3930fb7cb624918ca2fe4388b062`；`snapshot.json` SHA256 `017695198cd2219a001597d55072fa80675de8a97082b804fd406b9c782aa520`；`samples.jsonl` SHA256 `b8335a1c37d308b0cfff83daadc06dea4b6bac5140b28f5921f4a6bb3e5de789`。
- 自检：ZIP CRC 全通过、242 个成员与快照目录逐字节一致、150 图/90 标注布局正确；既有 70 标注与图像字节无变化；父快照 60 张剩余 pool 仍无 annotation 字段；0037 12 行 `line_id`/bbox 与 FB1 一致且仅 5 行文本按 A 决定变更；全部标注文本 ASCII、可读行非空、不可读行空文本；无重复 `line_id`/bbox；金额与项目 9 导出一致。
- 范围披露：`visual_text_accuracy_certified=false`——19 张新图为 PaddleOCR 预训练草稿，0037 复用 FB1 草稿；A 逐条确认 191 条不确定行、逐图做 20 张整图检查并独立确认金额，但高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证；未知人工耗时留空。

## 5. 产物清单与哈希

| 文件 | 位置 | 大小/说明 | SHA256 |
| --- | --- | --- | --- |
| `ds-rd3-v1.zip` | `data/snapshots/`（本地，不入 Git） | 320,732,872 字节，242 文件 | `3df32e58ed76c2edfe468c59ef8fbf14937c3930fb7cb624918ca2fe4388b062` |
| `A_rd3_delivery_summary_v1.json` | `docs/evidence/`（受跟踪） | 9,108 字节，交付摘要（交 B） | `61a7f19f4556ccf2b892c51c6a0f78d0fedd31000adc33ca8cdf1d6bdb7ca46e` |
| `A_rd3_review_export_summary_v1.json` | `docs/evidence/`（受跟踪） | 20 图 / 353 框 / 346 可读 / 7 不可读 | `874ddcc8f7dfa7a0808f77c04c906767d8739a2b90931763e35f57cb8ac14bd3` |
| `A_rd3_human_confirmation_v1.json` | `docs/evidence/`（受跟踪） | 三份 CSV 哈希、决定计数、补框/扩展框/复用/耗时 | `74700bdec3b5a4e613d042053a3838c56ecd3059eedd3e1b5351f2b35e6f2b49` |
| `A_rd3_task_mapping_v1.csv` | `docs/evidence/`（受跟踪） | 20 行 task/annotation/框数/金额映射 | `24848ed10e033397ea7779a29b4ae8e0671ad56a4159de716c7851dc48435f4a` |
| `a_rd3_review_export_final_v1.json` | `data/handoffs/`（本地，不入 Git） | 项目 9 最终导出，620,605 字节 | `eb761df71779dd1b48aa65b57a5ef2df794b499db9c527fdb2e4c55c1d1f86d7` |
| `a_rd3_final_plan.json` | `data/handoffs/`（本地，不入 Git） | 最终计划/逐行元数据/丢弃与补框 | `998c31138fed72e35696b00c1b4e3c16fb60af9df1bae073bbedd0eb20bd70c8` |
| `a_rd3_amount_review_v1.csv` | `data/audits/`（本地，不入 Git） | 20 行金额确认审计 | `082269253de9e89f87a63249efc7a771640baab9b7d72618892d0c38786ef1d6` |

## 6. 下一步

1. 通过组内受控渠道把 `data/snapshots/ds-rd3-v1.zip`、`docs/evidence/A_rd3_delivery_summary_v1.json` 与本说明交 B；B 做 `receipt_b validate`/预检后安排 RD3 GPU 训练。A 尚未收到 B 对 `ds-rd3-v1` 的验收或训练结果，不提前写指标。
2. B 的 FB1 GPU 训练完整结果尚未回传；收到后按其实际产物更新进度与报告，不提前写精度结论。
3. C 的新运行时 FB1 真实反馈批次尚未到达 A；到达后按既有流程导入项目 4/复核/构建 `ds-fb1-v1` 后续包，不把旧 CPU FB1 材料计入新 FB1。
