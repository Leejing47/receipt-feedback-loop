# 整合决定（2026-12-29）

用户明确要求合并GitHub分支。本次以main为基线，依次纳入B、C和A完整历史，保留原feature分支。共享README使用已完成七模型结果并补充A/C入口；.gitignore保留三方本地数据和运行状态规则，不删除已跟踪聚合成果。业务源码和原模型/协议/结果不改。

基础开发环境统一安装B core、C dev依赖及当前receipt_b源码；A Label Studio/预标注环境、真实模型完整推理环境继续独立。合并的代码验证为90项Mock/契约测试及本机HTTP检查，不代替正式模型准入。原角色决策与早期提案在下文保留为历史，时点差异以本节和当前PROGRESS为准。

---

# 技术决策记录

核查时间：2026-12-25 UTC。仅把已经体现在代码、快照或成员明确确认的做法记为“已定”；提案和待联调设计单列，不把建议写成决议。新决策要附生效版本、理由、备选方案和验证依据，并及时更新本文件。

## 已定并已实施

### D-最新 RD2 人工确认应用与 `ds-rd2-v1` 构建（2026-12-27）

- **决定：**将用户交回的 3 份 RD2 确认 CSV 原样归档并应用到项目 8 最终标注：文字 146 行全部有决定（确认可读 84 含改字 20、删除框 58、标记不可读 4），整图 20 张（通过 3/需修正 17，删 68 个多余框），按 A 确认补 5 个可读框（0183 `15,000`、0541 `0`、0557 `1`、0536 两个 `1`），并按 A 确认修正 3 行明显 OCR 笔误（0374 L15 `Total Item:`、0595 L32 `Kembalian`、0060 L6 `Pocky Chocolate`）；较晚整图检查删除 0706 L2 `JUICE` 等多余框。金额 20/20 确认非空（0183=15000、0030=9000）。原始 CSV `reviewer` 空白处按 A 本人操作在规范化审计中补记 `陈泳锟`，源文件不改；逐图真实耗时未知，计时模板保持空白并记 `actual_manual_seconds=null`，不用 `lead_time` 或估算倒填。项目 8 最终 20 图 / 306 框 = 306 可读 + 0 不可读（全 ASCII）。构建 `ds-rd2-v1`：父 `ds-rd1-v1-dotfix1`（本地 `ds-rd1-v1` 训练副本应用 0650 行 `7af1e20597e3` 单字节 `·`→`.`，标注 SHA `910bf2e2…28ce` 与 B 一致），64 train（44 旧 + 20 新）/ 6 val / 80 pool 无真值；`visual_text_accuracy_certified=false`。
- **理由：**用户确认表是最终人工依据；整图检查晚于文字表，故 0706 L2 按整图删除；4 个不可读框均在 0706 被整图判多余的 1–8 内，删除后自然为 0 不可读，无须保留噪声框；0183 补框与 3 处笔误经用户 2026-12-27 明确确认；B 的 dotfix1 校验以修订后文件 SHA 为准，已逐字节匹配；不估算耗时、不伪造确认。
- **替代：**直接把未修订本地 `ds-rd1-v1` 当 dotfix1（SHA 不符，未采用）；保留 0706 已判多余的不可读框（违反整图检查，未采用）；自动改写其余疑似行（未经用户确认，未采用）；用 `lead_time` 或估算填计时（违反约定，未采用）。
- **证据：**`scripts/apply_a_rd2_review.py`、`scripts/build_a_rd2_v1.py`、`docs/A_RD2完成与ds-rd2-v1交付_v1.md`、`docs/evidence/A_rd2_review_export_summary_v1.json`、`docs/evidence/A_rd2_human_confirmation_v1.json`、`docs/evidence/A_rd2_delivery_summary_v1.json`；私有导出/计划/审计 `data/handoffs/a_rd2_review_export_final_v1.json`、`data/handoffs/a_rd2_final_plan.json`、`data/audits/a_rd2_*`；归档 CSV 在 `data/handoffs/received_from_user/rd2_confirm_20261227/`。ZIP 320,717,031B SHA `9d4b0f67…5299e`，尚待 B 预检/验收。

### D-旧 RD2 优先、父快照 dotfix1 与预标注来源（2026-12-26 晚，12-27 已完成）

- **决定：**按 B 最新待办把 RD2 作为最短路径，目标 `ds-rd2-v1`：64 train / 6 val / 80 pool，父快照 `ds-rd1-v1-dotfix1`，保留 `cord_train_0650` 行 `7af1e20597e3` 的 ASCII `.` 修订、来源与测试锁；已有 44 张图像与固定验证集保持字节；新增 20 张继续 `text_line-v1`、金额由 A 独立盲表对照原图确认，未记录耗时留空，不追加全量逐字复读门槛。选样以 GPU 运行时 `artifacts/local-gpu-v1/selections/RD2.json`（2,438B，SHA `9ca5bc86…a242f`，protocol `35791aa0…`）为准；核对后与原 CPU 协议 RD2 `82198e86…cd3a` 的 20 个 selected_ids 及顺序完全一致，均属 `ds-rd1-v1` 的 100 张无真值 pool。实际标注在独立项目 8；使用本机 PaddleOCR 3.2.0 预训练 `PP-OCRv5_server_det`+`en_PP-OCRv5_mobile_rec` 预标注，不称为 R0/RD1 预标注。真实操作按 20 行前瞻计时表填写。
- **理由：**B 的 GPU 版 R0/RD1 已完成并将 RD2 作为最短开训路径；原 CPU 与 GPU 运行时 RD2 选样 ID 相同，project 8 身份无需重建；旧包 RD1 本地为 `ds-rd1-v1`，构建 RD2 时须在训练副本应用已确认的 0650 ASCII `.` 以形成 dotfix1 父版本，不能把未修订字节冒称 dotfix1；A 无正式 R0 权重，PaddleOCR 预训练只作辅助且必须人工修正。
- **替代：**等 B 正式 R0 权重再预标注（延后最短路径，未采用）；直接使用 pool 原始参考标签（会泄漏真值，未采用）；把本地 `ds-rd1-v1` ZIP/文件原样当 dotfix1（会漏 0650 修订，未采用）；以 `lead_time` 或估算倒填耗时（未采用）。
- **证据：**`docs/data/RD2_selection.json`、`docs/data/RD2_selection_gpu_runtime.json`、`scripts/prepare_a_rd2_review.py`、`scripts/preannotate_a_rd2_paddleocr.py`、`scripts/make_a_rd2_amount_blind.py`、`docs/evidence/A_rd2_setup_summary_v1.json`、`data/handoffs/a_rd2_review_plan.json`、`data/handoffs/a_rd2_timing_log_v1.csv`、`data/audits/a_rd2_amount_review_blind_v1.csv`；标注/金额/构建尚未完成。

### D-最新 FB1 旧 CPU 批次只作旧材料、新 FB1 走新运行时规则

- **决定：**C 交付的旧 CPU 批次（ZIP 36,177B SHA `23df297e…f043`；events 20,158B SHA `cf73d81a…83cd4`，20 事件/20 图，total_amount 7、wrong_text 13；predictions 110,620B SHA `8614ea71…489c0`）经 `import_a_feedback_batch.py` dry-run 通过（errors=[]、warnings=[]、20/20 旧预测合法；其中 `cord_train_0012` 与既有样例同 `feedback_id`，仅 19 张新增），仅作旧 CPU 实验材料归档；`--apply` 导入本机项目 4 任务 194–213（20 条预测附上、0 标注）但不启动正式标注、不计入新 FB1。按 B 最新待办：新 FB1 只认新运行时 R0 bundle `ee521eae…fe49` / protocol `35791aa0…4cff` 产生的真实错误反馈；先由 C 采集新模型真实反馈，B 验原始批次、去重并冻结 20 个入选 ID，再通知 A 标注并交包；不改写旧协议/模型摘要。
- **理由：**B 17:35 待办明确旧 CPU 批次的 20 张/20 事件/预测快照保留为旧实验材料，B 尚未收到/验收新运行时原始反馈批次；旧批已含早期样例且原样例不计入规则未变，追补旧批无意义；把旧批导入项目 4 只作本地归档和旧记录，不消耗 A 标注人力。
- **替代：**把旧 CPU 批次直接作为正式 FB1 启动标注或改哈希过验收（违反 B 规则，未采用）；向 C 追补旧批第 21 张（B 新规则下不进入新 FB1，未采用）；删除旧批（保留为旧材料，未采用）。
- **证据：**`docs/evidence/A_fb1_old_cpu_batch_receipt_v1.json`、私有审计 `data/audits/a_fb_import_FB1-candidate-v1_20261226T064028Z.json`、归档 `data/handoffs/received_from_C/FB1_C交付_A_20261226/` 与 `data/handoffs/received_from_B/给成员A和C_当前待交付清单_2026-12-26.md`、`docs/A_RD2准备与FB1旧CPU批次核对_v1.md`；新 FB1 待 C 新采集与 B 冻结。

### D-旧 B 验收 dotfix1 与下一轮计时口径

- **决定：**接受 B 对 `ds-rd1-v1` 的验收结论（原 v1 ZIP CRC/202 文件/冻结 ID/`receipt_b validate` 通过；44/6/100；新 20 张 384 框=374 可读+10 不可读）；同意 B 在训练副本对 `cord_train_0650` 行 `7af1e20597e3` 的单字符 `U+00B7`→ASCII `.` 建立 `ds-rd1-v1-dotfix1`（仅 3 文件变化、原 v1 字节与 ZIP 保留、A 不重出包不重传图片）；接受不追加“326 条高置信行逐字复读”前置，保留 `visual_text_accuracy_certified=false` 并已直接补进 A 的交付摘要与构建脚本（ZIP SHA 不变）；本轮真实人工耗时留 `null`、不换算 LS `lead_time`；下一轮前瞻记录每图 `sample_id`/`task_id`、分支/轮次、操作者代号、起止/暂停/恢复、实际有效人工秒数及模型等待/加载闲置单列（模板 `data/handoffs/a_timing_log_template_v2.csv`）。RD1 于 2026-12-26 01:55:24 在 B 机开训（PID 5428），训练中不写成已完成或通过准入。
- **理由：**唯一字典问题是单字符转写口径，A 已按原图确认；重出全包会破坏已验收 v1 字节且无必要。B 的材料来源与 A 的复核局限需保留；真实耗时未记录就不编造。
- **替代：**拒绝验收要求 A 重建整包（未采用）；由 A 补填估算耗时或把 `lead_time` 换算为人工效率（未采用）；B 追加全量逐字复读门槛（B 已明确不追加，未触发）。
- **证据：**`data/handoffs/received_from_B/给成员A_ds-rd1-v1_验收结果与修正需求_2026-12-26.md`、`docs/A_BC回执核对与C反馈样例确认_v1.md`、`docs/evidence/A_rd1_delivery_summary_v1.json`；B 分支远端仍 `5040571`，dotfix1/验收工件未 push（已记录待 B 推送或发文件）。

### D-最新 C 固定验证回执与真实反馈样例/跨机文件回流

- **决定：**确认 C 收到的 `ds-r0-v1.zip` 回执与 A 交付一致（320,685,635 字节、SHA256 `541ff8b1…5d36`、`receipt_b validate` 通过、`validation_sha256=af77d14f…`、`locked_test_sha256=b76ccb8c…`），固定验证包交接完成；确认 C 的 R0 状态（`protocol.json` SHA `90950bd6…` 与 B 分支原件一致、bundle `505529bf…` 一致；C 机重放 `eligible=false`，仅受控实验，不宣称准入）。确认 C 的 1 条真实反馈样例（`cord_train_0012`，`error_type=total_amount`，`corrected_text="96000"`，`created_at` 带时区，UTF-8 JSONL/LF，SHA `dcae4307…`，`image_sha256=79d2…` 与 pool 清单一致，协议摘要 `27f03d85…` 一致）字段/格式/哈希符合 A 侧项目 4 导入契约，无需改字段；样例 `pending` 且不计入 FB1。跨机 Label Studio 决定不走 C→A 直推、不向 C 提供 A 的 LS Token，改由 C 通过 `/feedback/export` 导出正式批原始事件 JSONL（附 size/SHA256/行数/不同候选数/时间范围）经组内私有渠道交 A，A 在本机按 `sample_id` 映射 pool 原图导入项目 4 复核；请 C 同批另导预测快照 JSONL 供附旧预测；原始用户反馈 JSONL 不进 Git。正式 FB1 门槛按 B 协议：≥20 张不同候选图真实有误反馈（样例不计入；当前 1/20），之后 B 冻结 FB1、A 复核后再进快照。
- **理由：**A/C 局域网不可达、A 的 LS 仅本机，文件式交接避免暴露 Token 和伪造“已跨机推送”；事件字段本身已满足导入；`cord_train_0012` 同时在 RD1 与候选池，B 的选择策略允许跨分支重叠（`exclude_other_branch_selections=false`），不因此剔除，但 FB 复核需独立完成，不复用 RD1 标注。
- **替代：**把 A 的 LS 地址/Token 发给 C 直推（A 侧不可达且泄露凭据，未采用）；由 A 编造正式 FB 批次或将样例计为 FB1（未采用）；将原始反馈 JSONL 提交 Git（按 B 要求不用）。
- **证据：**`data/handoffs/received_from_C/给A_固定验证回执_R0状态与真实反馈样例_v1_2026-12-26.md`、`data/handoffs/received_from_C/R0_sample_feedback_cord_train_0012_v1.jsonl`（本地忽略、不进 Git）、`docs/A_BC回执核对与C反馈样例确认_v1.md`、`data/handoffs/outbox/给C_固定验证回执与反馈样例字段核对回复_2026-12-26.md`；C 分支远端仍 `e86474e`（未见其声称的 Pillow/CORS 修复），待其推送复验。

### D-最新 计时对照逐行复核与最终漏标/错字口径

- **决定：**计时对照 12 张（项目 5 纯人工 6、项目 6 PaddleOCR 预标注 6）的 63 条差异/整图检查行由操作者陈泳锟 2026-12-26 在本机确认页对照原图逐行确认；`ground_truth_lines` 按经复核的原图有效文字行计（参考框 96→95、89→89，扣除 `cord_train_0486` 顶部模糊区旧参考误框 1），漏标按文字行计（含逐张整图检查），错字行=提交文字与印刷原图不一致（含标点字符错误），纯空格差异与拆框差异归口径差异不计错，提交把噪声框成文字计多余/误框，旧参考错而提交对归旧参考有误不计提交错。最终纯人工漏标 0、错字 8/101 提交框（8/95 原图行）、多余/误框 0、口径差异 14、旧参考有误 9；预标注漏标 0、错字 2/91（2/89）、多余/误框 1、口径差异 2；12/12 整图检查未见漏行。复核后确认更正 3 条归类：0255 `PAKET HAPPY HOOR`/原图 `HOUR` 改为提交错字；0426 `SUB.TOTAL`、`~ BCA EDC` 纯空格差异统一为口径差异。
- **理由：**自动 IoU 未匹配与文字差异不能直接当漏标/错字；逐行对照原图后，旧参考误读（`0`/`O`、漏 `:`、千分位标点）与拆框不再污染提交质量。复核者是操作者本人而非独立第二复核者，报告须如实披露；样本仅 6+6、首张并行打开与先后顺序污染仍限制用时统计的解释，不把描述统计写成严格因果效率收益。
- **替代：**直接把 IoU 0.5 未匹配 18/96、1/89 写为漏标率（未采用，已证实高估）；把文字差异自动计为错字（未采用）；另请独立第二人复核（未具备条件）。
- **证据：**`data/audits/a_timing12_confirm_v1.html`、`data/audits/a_timing12_confirm_v1_filled.csv`、`data/audits/a_timing12_confirm_v1_applied.csv`、`scripts/apply_a_timing12_review.py`、`docs/evidence/A_annotation_timing_review_summary_v1.json`、`docs/evidence/A_annotation_timing_quality_check_v1.md`、`小票闭环_三人协作包/表格/预标注效率原始表.csv`。

### D-最新 RD1 冻结清单独立导入

- **决定：**以 B 远端提交 `c71a76d` 的 `artifacts/selections/RD1.json` 原始字节为第一轮随机对照组的唯一入选依据，清单 SHA256 为 `a61c288f11c275f34f23e75b1a257f54fb2e61d13e08eeeb5ea0a71435aa4030`，协议逻辑摘要 `27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`。A 在独立 Label Studio 项目 7 导入这 20 张无真值 pool 原图。导入任务不代表完成标注。
- **理由：**随机组与反馈组分支隔离、选样可独立重算，避免 pool 原始参考标签进入预标注或训练前筛选。20 ID 与 `Random(2027).sample(sorted(pool_ids),20)` 完全一致，图片 SHA256 与 R0 清单一致。
- **替代：**直接搬用 CORD 原始标注或现有 pool 草稿作预测，容易造成真值泄漏；未实施。可在下一步用 B 正式 R0 模型生成预标注，再由人逐框纠错。
- **证据：**`docs/data/RD1_selection.json`、`scripts/prepare_a_rd1_review.py`、私有 `data/handoffs/a_rd1_review_plan.json`；项目 7 页面 20/20、0 标注、0 预测，截图 `evidence/A/21_RD1冻结20图导入待标注.png`。

### D-最新 RD1 预标注来源

- **决定：**B 文档所给正式 R0 Release 在未认证 GitHub API 下返回 404；本轮先使用 A 本机已有的预训练 PaddleOCR 对 RD1 原图生成预标注，通过 Label Studio 公开 API 导入。模型版本与 B 的正式 R0 权重分开记录，所有预测必须人工逐框复核。
- **理由：**已有冷启动预标注流程可复用、模型文件在本机缓存，不读取 pool 真值。20 图实际生成 20 条预测、428 个预测行，首图 0 行显示必须人工补漏。
- **替代：**等待 B 权重可访问后再用 R0 推理；会延后标注。直接用 CORD 原始 pool 标签作预标注会泄漏真值，未采用。
- **证据：**`scripts/preannotate_a_rd1_paddleocr.py`、私有 `data/handoffs/a_rd1_paddleocr_predictions/`；项目 7 界面 20 预测/0 标注，截图 `evidence/A/22_RD1预标注20图待人工复核.png`。

### D-最新 RD1 文字复核与 AI 协作边界

- **决定：**对 45 条低置信未改行 + 3 条不可读框生成放大裁片与 AI 候选读法，由 A 在本地确认页逐条对照原图确认（其中 A 对复核消息回复“按建议改”的 16 条由 `scripts/apply_a_rd1_text_confirm.py` 代录）；其余 326 条高置信未改行未逐字人工复读，故摘要 `visual_text_accuracy_certified` 保持 `false`。
- **理由：**AI 只提供候选与裁图，最终判断与签名仍是人工；不批量把清晰可读行误标为不可读。0416 竖排数量列拆为 5 框各写 `1`；0012 原已有上下两框，仅将跨行框贴合各自行；0555 删除 1 个 20×26 像素噪声碎片框；0147 高分辨率回看确认 `Gula Merah 100g`（曾误为 1Kg 后更正）。最终 v2：20 图 / 384 框 = 374 可读 + 10 不可读。
- **替代：**由 AI 直接代读并当成人工复核（未采用，违反契约与真实性）；把全部模糊/低置信行一律不可读（会丢失真值，未采用）。
- **证据：**`data/handoffs/a_rd1_review_export_final_v2.json`、`data/audits/a_rd1_text_confirm_applied_v1.json`、`scripts/make_a_rd1_text_confirm.py`、`scripts/apply_a_rd1_text_confirm.py`；图 `evidence/A/24_RD1文字修正后导出核对.png`（导出渲染，非界面截图）。

### D-最新 RD1 字符规范化确认（B 预检反馈）

- **决定：**`cord_train_0650` 行 `7af1e20597e3` 金额前点号统一转写为 ASCII 句点 `.`：`·100,000` → `.100,000`（仅 1 个字符 U+00B7→U+002E，bbox/line_id/legible/金额不变）。同类行（0047 的 `.20,000`、0175 的 `.18.000`）已用 ASCII `.`；全量扫描 ds-rd1-v1 共 971 框（可读 961 行含 RD1 374 行 + 不可读 10 框），非 ASCII 仅此 1 处。
- **理由：**该符号为金额前分隔点，不保留中点以符合字典与数据集全 ASCII 约定；交付的 `ds-rd1-v1.zip` 原字节与 SHA256 保持不变，由 B 在训练副本按确认执行单字符规范化；若需修订快照包另起版本重出。
- **证据：**`docs/A_给B_0650行点号转写确认_v1.md`、`data/audits/a_rd1_char_normalization_v1.json`、裁片 `data/handoffs/crop_0650_line7_zoom.png`。

### D-最新 RD1 金额独立复核与 ds-rd1-v1 构建

- **决定：**20 张金额采用盲表：AI 仅给候选与总额区放大裁图（16 行预填候选、4 行标“需你判”），由 A 逐行对照原图在确认页确认；`0544=196000`（扣除 Pembulatan -350 后 KARTU KREDIT）、`0147=17000`（Rounding -1 后 FLAZZ）、`0555=90000`、`0535=14000` 由 A 判定；20/20 可靠非空，复核人陈泳锟，时间 2026-12-26 01:08。随后按 B 契约构建 `ds-rd1-v1`：44 train（原 24 + RD1 20）/6 val/100 pool，`parent_version=ds-r0-v1`，同 `source_revision` 与 `locked_test_sha256`，原 30 图字节不变，pool 无真值；ZIP SHA256 `a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151`。
- **理由：**金额不能靠模型预测或自行加总；A 的逐行确认为唯一真值来源，AI 候选与裁图仅减少翻找成本。真实人工耗时未用秒表记录，只保留 Label Studio `lead_time` 1468.599s（页面停留时间）并注明，不估算倒填。
- **替代：**直接由 AI 填明确行不逐行确认（未采用）；把小计/税额/付款额当总额（未采用，字段与依据行已核对）。
- **证据：**`data/audits/a_rd1_amount_review_v1.csv`、`data/audits/a_rd1_amount_apply_v1.json`、`scripts/make_a_rd1_amount_confirm.py`、`scripts/apply_a_rd1_amount_confirm.py`、`scripts/build_a_rd1_v1.py`、`docs/evidence/A_rd1_delivery_summary_v1.json`。

### D-01 固定 CORD v2 来源与样本身份

- **决定：**公开数据使用 `naver-clova-ix/cord-v2` revision `7f0115a4b758a71d6473b8d085751692da2fef98`；冷启动 train 24、val 6，pool 120，官方 test 100 隔离。
- **理由：**固定来源和清单，便于数据版本与模型复现；同一张小票不跨划分。
- **替代：**每轮重抽样或用测试图补训练会破坏公平对照及锁定测试。没有实施。
- **证据：**`docs/data/split_v1.json`、`data/snapshots/ds-r0-v1/snapshot.json`、B 的结构验收文件。

### D-02 文本行与可读性口径

- **决定：**`text_line-v1` 一框对应一条文字行。可读行保框、准确转录并标 `legible=true`；自然不可读的真实文字行保框，空文字且 `legible=false`；不可逆人工打码块、噪声和分隔线不标为可读文字。训练、验证、回流和测试使用同一规则。
- **理由：**保证 YOLO 检测与 OCR 分母定义一致，不把人工遮盖区猜成原文。
- **替代：**直接照搬 CORD `valid_line`；同批 30 图原始 471 行与复核版 587 行有覆盖差异，因此测试在冻结前逐图复核。
- **证据：**`docs/data/text_line_v1_scope.md`、`label_studio/review_config.xml`、正式 R0 的 587 可读行与锁定测试的 1325 可读/1 不可读行。

### D-03 Label Studio 作为外部服务

- **决定：**任务、预测、提交标注和导出通过 Label Studio 公开 REST API；项目数据库不由本项目直接读写。项目 1/2/3 分别用于冷启动、二次复核、锁定测试；项目 4 独立用于反馈回流复核，现有 1 条本机 Mock 联调任务。
- **理由：**明确接口边界、保留平台记录并方便重放。
- **替代：**直接写平台数据库或把用户反馈直接当训练真值，不采用。
- **证据：**`scripts/local_label_studio.py`、`scripts/prepare_a_review_project.py`、`scripts/prepare_a_locked_test_review.py`、`scripts/audit_a_test_review_export.py`。**项目 3 图片 storage 修复仍未提交；项目 2 目前复用项目 1 图片目录，其依赖在迁移后待核查。**

### D-04 测试锁与金额真值

- **决定：**100 张固定 test 在看正式模型成绩前逐图复核并冻结；最终 `samples.jsonl` 的原始字节 SHA256 为 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`。金额只取原图可确认的最终应付 Total；未知为 JSON `null`，不删除图、不用 0、小计、付款额或找零代替。当前 94 张有金额真值，6 张未知。
- **理由：**防止测试标签随模型表现变化，且保持金额准确率分母可追溯。
- **替代：**以原 CORD 缺字段数直接推定分母为 95，或直接使用未复核的 `valid_line`，均未采用。
- **证据：**本机 `data/snapshots/locked-test-v1/`、`scripts/freeze_a_locked_test_v1.py`、`docs/evidence/A_r0_test_lock_summary.md`；B 的确认文件仅收到锁摘要，没有测试内容。

### D-05 正式 R0 与联调权重分离

- **决定：**正式数据版本为 `ds-r0-v1`，A 经受控渠道交付 B，pool 无真值；Git 不提交原图、测试标签、权重或令牌。B 的 `C-INTEGRATION-v000-e1` 明确标为 `integration_only`，只供 C 工程联调，不作为正式 R0、准入或三轮对照成果。
- **理由：**避免旧一轮兼容训练检查点冒充课程正式实验，也防止测试与候选真值泄漏。
- **替代：**把兼容模型直接上线或把数据、密钥入 Git，未采用。
- **证据：**本机正式快照、B 的验收文件；B 分支 `artifacts/c-integration-v000-e1/manifest.json` 的 `formal_r0_available=false`、`formal_protocol_available=false`。

### D-06 反馈必须保留独立原始事件

- **决定：**C 分支将每次独立反馈保存为原始事件，聚合队列行只用于 UI；幂等重试不增加独立事件。同一图片的多个独立错误上报在导出时仍保留多行。
- **理由：**B 的反馈选样需要区分独立用户事件和重试，不能把 21 张图/22 次事件压成 21 条原始反馈。
- **替代：**只导出合并后的队列行会丢失事件数，已在 C 分支修正。
- **证据：**C 分支 `service/storage.py`、`service/app.py`、`tests/test_service.py`；目前合成 21 图/22 事件测试通过的记录不是实际候选反馈。

### D-07 A→C 候选池只交原图与身份摘要

- **决定：**从 B 已验收的 `ds-r0-v1` 中按 `usage=pool` 精确筛选 120 张候选图，ZIP 内只放原图和仅有 `sample_id`、相对图片路径、`image_sha256` 的清单；原图以稳定 ID 命名。交接走组内私有渠道，不进 Git。
- **理由：**C 需要同一固定候选池图片产生真实识别和反馈，B 需要图片哈希核对身份；C 不需要预先取得任何候选真值。
- **替代：**把整个 R0 包直接交给反馈采集端会同时暴露 train/val 标注与不必要的内容；从原始 CORD 再抽样又可能偏离 B 已冻结的候选身份。均未采用。
- **证据：**`scripts/package_a_c_pool_v1.py`、`docs/A_C候选池交接_v1.md`；本机 ZIP 121 条目 CRC 和 120 张图片逐个 SHA256 核对通过。C 的 `../给A_候选池核验与反馈回流接口修复回传_v1.md` 报告已接收并全部核验通过；A 未在 C 机器重跑。

### D-08 反馈回流与冻结项目隔离

- **决定：**在 A 本机 Label Studio 公开 API 建立独立项目 4“CORD v2 反馈回流复核 v1”，使用 `label_studio/review_config.xml`。项目 1/2/3 的已提交冷启动和锁定测试任务不接受 C 的新反馈。
- **理由：**避免真实反馈和旧预测混入已冻结标注/测试项目；同一行框和可读性控件可继续由 A 人工复核。
- **替代：**直接向项目 2/3 导入回流任务可能改变既有统计与测试隔离，不采用。
- **证据：**`scripts/prepare_a_feedback_project.py` 建项时连续运行分别报告 `newly_created=true`、`false`，项目 ID 均为 4；现有 A 电脑本机联调任务 161、已提交人工标注 1，正式 C 电脑跨机推送未执行。

### D-09 异地成员的本机代码集成联调

- **决定：**A/C 两台电脑无法跨网段互访时，先在 A 电脑的独立工作树运行 C 已提交的服务代码，以本机 `127.0.0.1` 对接 A 的 Label Studio 项目 4；用 `R0-mock` 验证接口和幂等，不把结果写成 C 电脑跨机推送或正式 FB。
- **理由：**可在不公开 Label Studio 和令牌、不额外安装隧道的条件下验证真实 C 代码→公开 API→A 标注项目的行为；成员 C 仍维护其分支。
- **替代：**异地双向隧道会引入外部连接和额外配置；当前仅一条 Mock 接口联调没有必要开放标注平台。若后续确需两机演示，可在单独授权和可达性验证后再实施。
- **证据：**`docs/A_C本机联调回流_v1.md`、任务 161 API 导出与摘要；首次推送生成 161、附旧预测，二次推送 `duplicate=true`；随后用户提交 1 条标注，A 通过公开 API 导出。

### D-10 回流任务图像使用校验过的本地同源副本

- **决定：**对任务 161，在 A 已持有且 SHA256 与 C 上传原图完全一致的正式 pool 图片上，用 Label Studio 公开 API 注册项目 4 本地 storage，并把 `data.image` 改为同源 `/data/local-files/`；原 C 地址保留在 `data.source_image_url`。不改预测和人工标注。
- **理由：**C 的 `/uploads/...` 图片 GET 200 但无跨域响应头，Label Studio 前端无法加载；同源 URL 可让 A 浏览器显示与 C 原图逐字节一致的图片，同时保留来源链路。
- **替代：**直接改 C 分支的 CORS 中间件属于 C 的代码职责，且异机地址仍不通；临时开放公网隧道会引入外部服务。此轮选择可验证的 A 本地副本，仅用于这条 Mock 联调任务。
- **证据：**`scripts/repair_a_feedback_task_image.py` 两次运行一致；带本机鉴权的图片接口返回 `200 image/png`、1,964,317 字节；`evidence/A/14_反馈回流任务161原图可见.jpg` 显示浏览器原图可见；之后用户提交了 1 条人工标注。

### D-11 导出核对后回写反馈队列状态

- **决定：**任务 161 提交后先通过 Label Studio 公开 API 导出并核对 `feedback_id`、图片 SHA256、标注结构，再调用本机 C 队列复核接口置为 reviewed。本次仅用于 Mock 联调，不生成正式训练快照。
- **理由：**让回流队列状态以可追溯的标注结果为依据，并保留原始反馈与导出记录。
- **替代：**提交前直接标记 reviewed 或把未经复核的反馈并入正式训练集，均未采用。
- **证据：**`docs/evidence/A_feedback_local_integration_summary.json`、私有单任务导出 SHA256 `42b0c1efde8bd345ecf3812466c0b263f3cce8df18ed2f4b2cbe5e8a1e2307c7`；C 队列接口返回 reviewed=true，队列 reviewed=1。转写准确性没有第二人独立复核。

### D-12 计时对照与正式数据隔离

- **决定：**预标注效率实验使用两组互不重复的冷启动 train 图片，各 6 张；依据已有参考框数配成 6 对并交替分组。纯人工组新建空预测项目 5，预标注组新建项目 6 并挂载原始 PaddleOCR 预测。两组的新标注只用于计时/质量对照，不进入已冻结 R0、pool 或锁定测试。
- **理由：**在同一标注界面和同一 `text_line-v1` 规则下比较人工操作耗时，同时避免实验结果污染正式模型进化数据。图片已曾由操作者看过，因此报告必须披露记忆效应和小样本限制。
- **替代：**使用 pool 图片会提前产生候选真值，干扰后续 FB/RD 选样；重复在同一张图上做两种模式会产生直接学习效应；均未采用。本设计仍不能消除先前曝光的影响。
- **证据：**`scripts/prepare_a_annotation_timing.py` 重复运行不重复建任务；项目 5 为 6 任务/0 预测/0 标注，项目 6 为 6 任务/6 预测/0 标注。界面截图 `evidence/A/17_` 和 `18_`；`小票闭环_三人协作包/表格/预标注效率原始表.csv` 仅填任务身份，真实计时仍空。Label Studio 提交记录有 `lead_time`；`scripts/sync_a_annotation_timing.py` 可在提交后取此界面用时，但中断/闲置须标为无效，不能伪称纯手工秒表时间。

## 提案或待确认，尚未生效

### P-01 正式实验协议和准入阈值

B 原提案为 FB 对 RD、种子 2026、每轮 20 张、三轮，YOLO11n 40 epochs/960，英文 PP-OCRv4 30 epochs；五门槛 0.70、0.80、0.60、0.80、P95 20,000 ms。**B 后续回传称**已按这些数值生成 R0 技术冻结协议，并取消额外的强制实名签名门槛；A 的旧本机 B 工作树 `e711694` 仍显示空签名/空阈值，尚不能据它否定 B 新状态。A 尚未取得并复验最新协议原件；不得把门槛写成已达标。B 回传的当前选样实现为 FB/RD 同池独立、跨组允许重复、同分支跨轮不重复，正式 FB 的首轮 20 张不同候选图真实错误反馈尚无验收材料。来源：`../给成员A和C_A提案核对回复与选样口径_v1.md`；C 的采集计划和目标设备确认待回传。若团队另做 UC，需新建协议版本，不得把现有 FB 改名。

### P-02 跨机图片传输与真实推送

C 代码计划通过公开 API 向 A 的项目 4 新建任务并附旧预测，但跨机可达的 Label Studio 地址、C 原图 URL、Token 配置和真实导出尚未联调。A 已在主机网络下拉取并只读核对 `7580920` 的任务 ID、幂等及预标注状态修改；16 项测试通过是 C 的回传结果，A 未重跑。令牌只能放 C 本地环境变量，不能进仓库或截图。已建项目和 C 自测均不代表真实反馈链路完成。

### P-03 本机图片挂载修复的持久化

项目 3 图片 404 已定位为缺少项目级 local-files storage。本机经公开 API 补挂载后请求返回 200；`scripts/prepare_a_locked_test_review.py` 的对应修改和 `scripts/diagnose_local_image.py` 仍未提交。后续应审核、验证项目 2 是否同样需要挂载，再决定如何提交。不能将一次本机成功推断为所有机器已修复。
