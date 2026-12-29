# A/B/C整合版交接（2026-12-29）

当前集成代码已同时包含receipt_b、service与A数据脚本。请先读[统一安装与启动说明](docs/统一启动与合并验收_20261229.md)和[本次核验结果](docs/evidence/main-integration-20261229.json)。90项联合测试和Mock本机HTTP检查均通过；真实OCR模型依赖和C目标机测量继续独立验收。

合并后用源码 `pip install -e .`，不必为服务重装旧0.1.1联调wheel；A的Label Studio/OCR环境保持独立。模型和数据继续受控交付。三方业务实现、冻结源码和原七模型指标未修改；主分支代码集中不等同于未达标模型获准生产。

以下内容为A分支早期交接历史。其“本机不含receipt_b/service”“最终测试未运行”“等待RD1/RD2”等描述不代表本整合版当前状态，最新待办以PROGRESS顶部及B最终待办为准。

---

# 项目交接与启动说明

核查时间：2026-12-25 UTC。先读 [AGENTS.md](AGENTS.md)、[PROGRESS.md](PROGRESS.md)、[DECISIONS.md](DECISIONS.md)。本文件记录可从现有代码和本机文件核对的状态；B/C 分支中的运行结果有各自证据，但本次未在 A 的环境重跑 B/C 全套测试。以下 RD1 更新覆盖旧 R0 等待状态，旧提交号仅为历史时点；**最新状态以本顶部「RD2 完成与 ds-rd2-v1 交付」及 `docs/A_RD2完成与ds-rd2-v1交付_v1.md` 为准**。

## 最新交接：RD2 完成与 ds-rd2-v1 交付（2026-12-27）

用户已将 3 份 RD2 确认 CSV 放到工作区根目录，A 已原样归档（忽略目录 `data/handoffs/received_from_user/rd2_confirm_20261227/`）并完成应用、导出、构建与自检：
- 文字确认 146 行全部有决定：`确认可读` 84（其中改字 20 行）、`删除框` 58、`标记不可读` 4；另按 A 2026-12-27 确认改正 3 行明显 OCR 笔误（0374 L15 `Total Item:`、0595 L32 `Kembalian`、0060 L6 `Pocky Chocolate`）。整图检查 20 张：通过 3（0373/0271/0595）/需修正 17，共删 68 个多余框；补 5 个可读框：0183 `15,000`（A 明确确认）、0541 `0`、0557 `1`、0536 两个 `1`；0706 L2 `JUICE` 按较晚整图检查删除。金额 20/20 确认（0183=15000、0030=9000），无 null。三份原始 CSV `reviewer` 列为空，按 A 本人操作在规范化审计中补记 `reviewer=陈泳锟`，源文件未修改。计时模板保持空白（逐图真实耗时未知，未估算）。
- 新增 `scripts/apply_a_rd2_review.py`：公开 API 将最终标注写入本机 Label Studio 项目 8 的 20 个任务并回读/导出核对；最终 **20 图 / 306 框 = 306 可读 + 0 不可读**（4 个不可读框均在 0706 被整图判为多余而删除），全 ASCII；导出 SHA256 `5b8e38fa…2e83`。证据：`docs/evidence/A_rd2_review_export_summary_v1.json`、`docs/evidence/A_rd2_human_confirmation_v1.json`；私有导出/计划/审计在 `data/handoffs/`、`data/audits/`。
- 新增 `scripts/build_a_rd2_v1.py` 并构建自检 `data/snapshots/ds-rd2-v1/` 与 `data/snapshots/ds-rd2-v1.zip`（**320,717,031 字节**，SHA256 `9d4b0f673970da1ec7dfb5cc19c714e89b792de78c6b7bc085e0b52b9bc5299e`），交付摘要 `docs/evidence/A_rd2_delivery_summary_v1.json`。父版本声明 `ds-rd1-v1-dotfix1`：在本地 `ds-rd1-v1` 训练副本做 0650 行 `7af1e20597e3` 单字节 `·`→`.` 修订，修订后标注 SHA `910bf2e2…28ce` 与 B 目标一致；规模 **64 train（44 旧 + 20 新）/ 6 val / 80 pool 无真值**，共 150 图 / 70 标注 / 222 ZIP 文件；旧 44 训练图像与固定验证/其余旧标注字节不变，保留 pool 图像字节不变；ZIP CRC 与目录逐项一致；新旧总计 1,277 框 = 1,267 可读 + 10 不可读。`visual_text_accuracy_certified=false`。
- **下一步：**用户把 `data/snapshots/ds-rd2-v1.zip` 和交付摘要（或最新 A 分支）交给 B；B 预检通过即可直接开训 RD2。A 尚未收到 B 预检/训练结果，不写已验收。FB1 仍按新规则等 C 在新 GPU 运行时 R0（bundle `ee521eae…fe49`/protocol `35791aa0…4cff`）采集真实反馈、B 验批冻结 ID；旧 CPU 批次不标注不追补。详见 `docs/A_RD2完成与ds-rd2-v1交付_v1.md`。

## 上一节点：RD2 准备与 FB1 规则更新（2026-12-26 晚，已被 12-27 完成覆盖）

B 远端 `feat/b-training-experiments` 最新为 `8fd16a4e957e65be324fe0a7d3c8f6fc2353b94c`，B 称 `local-gpu-v1` 的 R0/RD1 训练、Torch/ONNX 导出、B 机固定验证与计时已完成（A 未重跑指标）；B 将 **RD2** 列为最短开训路径，包到并预检通过即可直接训练，不必等 C。B 要求 A 交 `ds-rd2-v1`：64 train / 6 val / 80 pool，父快照 `ds-rd1-v1-dotfix1`，保留 `cord_train_0650` 行 `7af1e20597e3` ASCII `.` 修订、同来源同测试锁；已有 44 张图像与固定验证集保持字节；新增 20 张 `text_line-v1`、金额独立复核、真实操作按确认模板记录耗时（未知留空，不追加全量复读门槛）；交付 ZIP/SHA256/交付摘要。

A 已实施 RD2 准备：
- 保存选样：原 CPU 协议 `docs/data/RD2_selection.json`（2,438B，SHA `82198e86…cd3a`，protocol `27f03d85…`）与 GPU 运行时 `docs/data/RD2_selection_gpu_runtime.json`（2,438B，SHA `9ca5bc86…a242f`，protocol `35791aa0…`，previous GPU RD1 `1878acdf…`）；两者 20 个 `selected_ids` 及顺序完全一致，均在 `ds-rd1-v1` 的 100 张无真值 pool，`Random(2028)` 复算一致。
- 新增 `scripts/prepare_a_rd2_review.py`、`scripts/preannotate_a_rd2_paddleocr.py`、`scripts/make_a_rd2_amount_blind.py`；公开 API 建 Label Studio 项目 8「CORD v2 RD2 随机对照增量复核 v1」，导入 20 个冻结任务（计划 `data/handoffs/a_rd2_review_plan.json`；URL <http://127.0.0.1:8080/projects/8/data>）。本机 PaddleOCR 3.2.0 预训练（`PP-OCRv5_server_det`+`en_PP-OCRv5_mobile_rec`，CPU 英文）已为 20/20 任务附预测，共 370 行（8–32 行/图），0 人工标注；这是预训练预标注，不是 R0/RD1 推理，也不是真值，**不能称为 B 的 R0 或 RD1 预标注**。当前 LS 已启动。
- 金额盲表 `data/audits/a_rd2_amount_review_blind_v1.csv` + 20 张原图预览 `data/handoffs/a_rd2_previews/`；20 行前瞻计时表 `data/handoffs/a_rd2_timing_log_v1.csv`（预填 sample/task/RD2/operator A，其余空白）。设置摘要 `docs/evidence/A_rd2_setup_summary_v1.json`。
- AI 草稿与待确认页：新增 `scripts/prepare_a_rd2_ai_draft.py`，370 行预标注中 224 行明确项自动写入草稿、146 行低置信/8 张模糊图严格门槛/疑似异常（含 0183/0557 马赛克噪声、0183 漏框 `15,000` 提示）全部列入待确认，输出 `data/handoffs/a_rd2_ai_draft_plan.json`、`docs/evidence/A_rd2_ai_draft_summary_v1.json`、`data/audits/a_rd2_text_confirm_v1.html`+CSV+146 张单行裁片、`data/audits/a_rd2_image_check_v1.html`（20 张整图叠加扫漏）。新增 `scripts/make_a_rd2_amount_confirm.py`：20 张总额裁图与 `data/audits/a_rd2_amount_confirm_v1.html`+CSV（18 张候选预填、0183/0030 需人判，原盲表未动）。**均未写回 LS、未伪造确认。**
- **（12-26 当时状态，已由 12-27 完成覆盖）RD2 尚未完成：** 等用户打开 3 个确认页导出文字/整图/金额确认 CSV；脚本应用修正（含 0183 补框）、在项目 8 完成 20/20 最终标注并填金额/计时；之后导出、构建 `ds-rd2-v1`（父 dotfix1，在训练副本应用 0650 ASCII `.` 修订）、写交付摘要交 B。尚未构建 `ds-rd2-v1.zip`，不得宣称已交付。

FB1 规则更新：C 旧 CPU 交付 ZIP（36,177B，SHA `23df297e…f043`）已归档解包；events 20,158B SHA `cf73d81a…83cd4`（20 事件/20 图，total_amount 7、wrong_text 13）、predictions 110,620B SHA `8614ea71…489c0`（20 行）。A dry-run `validation.passed=true`、errors/warnings 均为空、20/20 旧预测合法；其中 `cord_train_0012` 与既有样例同 `feedback_id`，仅 19 新增。按 B 最新待办：**旧 CPU 批次仅保留为旧实验材料，不计入新 FB1**；A 只把它 `--apply` 归档导入项目 4（任务 194–213，20 条旧预测已附，0 标注；项目 4 由 1 变 21 项），未启动正式标注，也未向 C 追补旧批。新 FB1 只认新运行时 R0 bundle `ee521eae…fe49` / protocol `35791aa0…4cff` 的真实错误反馈；C 先采集新模型真实反馈，B 验原始批次、去重并冻结 20 个入选 ID，再通知 A 标注交包；不要改旧摘要冒充新运行时。受跟踪摘要 `docs/evidence/A_fb1_old_cpu_batch_receipt_v1.json`，详见 `docs/A_RD2准备与FB1旧CPU批次核对_v1.md`。

C 远端 `feat/c-feedback-api` 最新 `36d00b6be1c5f02accbb580d115e8a5a36eceb08`；A 只读核对 `requirements-c.txt` 已含 `pillow>=10.4.0,<12`，`service/app.py` 有 `CORSMiddleware` 与 `/predictions/export`，`service/config.py` 有 `C_EXPERIMENT_MODE`；A 未在 C 机器重跑其 17 项测试。B 最新待办另请用户将 43MB 新运行包转交 C（非 A 文件交付任务）。

## 旧交接：RD1 第一轮

B 远端 `feat/b-training-experiments` 的提交 `c71a76d0f7ec8dc619f3791a7209d6152e15ff44` 已包含 `artifacts/protocol.json`（原始 SHA256 `90950bd6c941a1588222e0f1fbe9dd23bc71beaf68635bdf8ddb4d4cd0986999`）、`artifacts/selection-policy-v1.json` 和 `artifacts/selections/RD1.json`（原始 SHA256 `a61c288f11c275f34f23e75b1a257f54fb2e61d13e08eeeb5ea0a71435aa4030`）。协议逻辑摘要 `27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`。A 独立重算 `Random(2027)`，20 张与本机冻结 pool 完全一致。B 称 R0 双模型及其机器固定验证已完成；A 未重跑模型结果。

A 已将 B 清单原始字节保存为 `docs/data/RD1_selection.json`，新增 `scripts/prepare_a_rd1_review.py`。脚本校验选样摘要、20 个 pool 身份和逐图 SHA256，通过 Label Studio 公开 API 幂等建项目 7 和任务 174–193；运行输出在私有 `data/handoffs/a_rd1_review_plan.json`。项目 URL：<http://127.0.0.1:8080/projects/7/data>。首图图片接口 200/image/png，截图 `evidence/A/21_RD1冻结20图导入待标注.png` 记录导入后、预测前状态。新增 `scripts/preannotate_a_rd1_paddleocr.py` 用本机缓存的预训练 PaddleOCR 对原图预测，私有逐图结果在 `data/handoffs/a_rd1_paddleocr_predictions/`；现有 20/20 任务、0 标注、20 预测，共 428 个预测行，截图 `evidence/A/22_RD1预标注20图待人工复核.png`。首张 0 行，须重点补漏。B 的 R0 Release 在未认证 GitHub API 下返回 404，本次预标注不是 B 的正式 R0 权重。（12-25 时点状态：RD1 人工标注、金额复核、快照与交 B 均未完成；已由下方 12-26 进展覆盖。）不得用原始 pool 标签代替模型预测或复核。**2026-12-26 RD1 进展（已实施，未提交 git）：** (1) A 在项目 7 完成 20/20 提交并导出 v2：20 图 / 384 框 = 374 可读 + 10 不可读，`data/handoffs/a_rd1_review_export_final_v2.json`（sha256 `492b2ca81a40237302a38548ec7232304ce95ad078c630f42873714506093e73`），摘要 `docs/evidence/A_rd1_review_export_summary_v2.json`。文字复核范围：45 条低置信未改行 + 3 条不可读框，经 AI 候选读法 + 放大裁片、A 逐条确认后由 `scripts/apply_a_rd1_text_confirm.py` 写回（含 0416 数量列拆 5 框各 `1`、0012 两个 `96,000` 贴合、0555 删 1 个噪声碎片框、0147 `Gula Merah 100g`）；审计 `data/audits/a_rd1_text_confirm_applied_v1.json`。**其余高置信未改行未逐字人工复读**，故摘要 `visual_text_accuracy_certified=false` 保持不变。 (2) 金额 20 张盲表经 A 对照原图/放大裁图确认，20/20 可靠非空：`data/audits/a_rd1_amount_review_v1.csv`（`0544=196000`、`0147=17000`、`0555=90000`、`0535=14000` 为 A 判定），审计 `data/audits/a_rd1_amount_apply_v1.json`；摘要 `amount_review_complete=true`。 (3) 已构建并自检 `ds-rd1-v1`：44 train（原 24 + RD1 20，后者 384 框 374 可读 + 10 不可读）/6 val/100 pool，`parent_version=ds-r0-v1`，同 `source_revision`/`locked_test_sha256`，原 30 图字节不变，pool 无真值；ZIP `data/snapshots/ds-rd1-v1.zip`（`a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151`，320702487 字节），samples sha256 `fc9ea548c47f963a30f9ac9208aae4cf98708ea4df8326a0c7d2b5123ea64ab7`，交付摘要 `docs/evidence/A_rd1_delivery_summary_v1.json`；真实人工耗时未用秒表记录，不估算倒填。（以上为 12-26 当时状态；后续已交 B 验收通过、C 固定验证包已回执、git 已推送，见下文。）运行验证：`& .\.venv\Scripts\python.exe scripts\prepare_a_rd1_review.py`（需本机 Label Studio 在线；隔离命令行可能无法连接 8080）。

**2026-12-26 计时对照逐行复核（本地已实施）：** 操作者陈泳锟在本地确认页 `data/audits/a_timing12_confirm_v1.html`（12 张整图预览 + 51 张标记裁片）对 63 条差异/整图检查行逐条对照原图判定并填表；`scripts/apply_a_timing12_review.py` 校验 `../a_timing12_confirm_v1_filled.csv` 后写 `data/audits/a_timing12_confirm_v1_applied.csv`、`data/audits/a_timing12_review_v1.json` 与 `docs/evidence/A_annotation_timing_review_summary_v1.json`，回填 `小票闭环_三人协作包/表格/预标注效率原始表.csv`。经确认更正 3 条归类（0255 `HOOR`/原图 `HOUR` 改为提交错字；0426 `SUB.TOTAL`、`~ BCA EDC` 纯空格差异统一为口径差异）。最终：纯人工 6 图（95 原图行 / 101 提交框）漏标 0、错字 8（7.92% 提交框，8.42% 原图行）、多余/误框 0、口径差异 14、旧参考有误 9；预标注 6 图（89 原图行 / 91 提交框）漏标 0、错字 2（2.20%）、多余/误框 1、口径差异 2；12/12 整图检查未见漏行。复核者是操作者本人（非独立第二复核者），用时 `lead_time` 原值不变。

**2026-12-26 B 验收与 C 回执（本地已实施）：** 收到 B 的 `ds-rd1-v1` 验收结果：原 v1 完整性/validate 通过；按 A 在 `483d9b8` 对 `cord_train_0650` 行 `7af1e20597e3` 的 ASCII `.` 确认，B 建 `ds-rd1-v1-dotfix1`（3 文件变化、原 v1 保留）并于 B 机 2026-12-26 01:55:24 启动 RD1 训练（PID 5428，尚无结果）；B 不追加全量逐字复读门槛，真实耗时留 `null`。A 已把 `visual_text_accuracy_certified=false` 补进 `A_rd1_delivery_summary_v1.json` 与 `build_a_rd1_v1.py`（ZIP SHA 仍 `a2bece7e…499151`），并建下一轮计时记录模板 `data/handoffs/a_timing_log_template_v2.csv`。C 已回执收到 `ds-r0-v1.zip`（320,685,635 字节、SHA256 一致、`receipt_b validate` 通过、`validation_sha256=af77d14f…`、`locked_test_sha256=b76ccb8c…` 一致）并完成 C 机 R0 重放（`eligible=false`；R0 仍仅受控实验 8001，生产 8000 仍 mock）。C 给出 1 条真实 R0 反馈样例 `cord_train_0012`（`total_amount`，`corrected_text="96000"`，`pending`），A 核对文件 SHA、字段、格式、`image_sha256=79d2…`（与 pool 清单一致）、协议/validation/bundle 摘要均符合 A 侧导入契约并已回复 C（`docs/A_BC回执核对与C反馈样例确认_v1.md`）；跨机 LS 决定走受控文件导出 JSONL + A 本机导入项目 4（不向 C 出 Token、不直推），样例不计入 FB1。**待核验：**A fetch 后 `origin/feat/c-feedback-api` 仍 `e86474e`（未见 C 所称 Pillow/CORS 修复）、`origin/feat/b-training-experiments` 仍 `5040571`（未见 dotfix1/验收工件）；已请 C 推送、B 可推送或发文件。给 B/C 的现成回复文件在 `data/handoffs/outbox/`。

## 当前停留的环节（2026-12-26 早间时点，已被顶部晚间接交覆盖）

**（旧状态，仅追溯）A 侧数据主线已闭环到 RD1 验收并开训：B 已通过 `ds-rd1-v1` 验收（dotfix1 后预检通过，2026-12-26 01:55:24 开训，训练中）；C 已回执固定验证包核验一致并完成 C 机 R0 重放（`eligible=false`）；C 真实反馈样例 1 条已核对契约通过。** 已备好项目 4 正式批导入框架 `scripts/import_a_feedback_batch.py`：默认 dry-run 离线校验 C 导出的 `R0_official_events.jsonl`（字段/格式/R0+协议+bundle 摘要/金额格式/pool 与本地原图哈希/重复与 pending 状态）、可选预测快照（按 `prediction_id` 附旧预测）及 FB1 不同候选缺口；加 `--apply` 才连接本机项目 4，预检项目标题与 `review_config.xml`、按 `feedback_id` 幂等导入、直接映射同源 local-files 原图、回读核对预测并写 `data/audits/` 审计。已用 C 的样例事件和临时合成预测快照 dry-run 通过，未改动 Label Studio；C 真实预测快照字段若与其服务存量 payload 不同，仅需适配 `build_ls_prediction()`。当前等待 C 推送其 C 分支修复（remote 仍 `e86474e`）并批量采集 ≥20 张不同候选图的真实有误反馈导出正式批次（XML/JSONL 经受控文件，A 本机导入项目 4 复核）；之后 B 按协议冻结 FB1、A 逐条复核。高置信未改行未逐字复读；计时对照 12 张已由操作者逐行复核（纯人工漏标 0、错字行 8/101；预标注漏标 0、错字行 2/91、多余框 1；复核者为操作者本人，非独立第二复核者），详见 `docs/evidence/A_annotation_timing_quality_check_v1.md`。

这是一个多分支项目，不能只看当前工作区来断言 B/C 没有实现：

| 位置 | 本次核到的提交 | 内容与限制 |
| --- | --- | --- |
| 本机 `feat/a-data-foundation` | 业务代码基线 `bc83af5` | A 数据/Label Studio/版本脚本；本次另提交交接文档，有两处未提交代码改动，见下文 |
| `origin/feat/b-training-experiments` | 本轮 fetch 后仍为 `e711694` | `receipt_b/`、训练/评估/协议/选样/打包工具；此旧提交正式配置签名为空、门槛为空，且无 B 新回传所称的协议原件；需 B 推送或私下交付 |
| `origin/feat/c-feedback-api` | `888a2b8`，含修复 `7580920` | C 回传 16 项测试通过，A 未重跑；A 电脑本机运行 C 代码已联调真实 Label Studio 的 Mock 任务，C 电脑跨机仍未联调 |
| `origin/main` | `1b1f4d2` | 仅项目初始化；A/B/C 工作尚未合并，不能从 `main` 启动完整系统 |
| 标签 `b-c-integration-v000-e1` | `4ba0bc0` | 旧一轮兼容训练模型的联调发行物；不是正式 R0 |

远端 B 和 main 提交号是先前 `git fetch` 后的时点状态；C 分支已在主机网络下刷新。新会话仍应重新核对。A/B/C 代码不能直接假定已在同一个分支；合并前注意工作区未提交改动。

## 架构与数据边界

1. A：CORD v2 固定 revision `7f0115a4b758a71d6473b8d085751692da2fef98`；`text_line-v1` 标注范围；Label Studio 只经公开 REST API 交互。R0 为 24 train、6 val、120 pool，train/val 合计 587 个可读框。生成器见 `scripts/build_a_r0_v1.py`、`scripts/release_a_r0_v1.py`。
2. B：`receipt_b` 负责 YOLO11n、英文 PP-OCRv4 微调、相同预算的反馈/随机选样、版本验证、指标/计时、准入与 Torch/ONNX。A 本机旧 B 工作树 `e711694` 中 `configs/experiment.json` 的签名/门槛为空；B 新回传称已取消强制实名签名门槛，并以提案参数生成 R0 技术冻结协议。A 尚未本机核对新原件，按 B 最新回传文件继续交接。
3. C：`service/` 负责图片识别网页、反馈原始事件、去重合并、队列、Label Studio 推送、部署切换/回滚。C 的 `README_C.md` 给出安装和接口。当前真实模型接入只证明 `integration_only` 联调；C 的 Label Studio 客户端在假客户端测试通过，尚未用 A 的真实回流项目实测。
4. 数据流：原图 → B 模型预测 → C 页面反馈/事件/队列 → Label Studio 新任务和旧预测 → A 复核 → API 导出 → 新数据快照 → B 同预算训练/评估 → C 准入/切换/回滚。**反馈文本不是训练真值，必须经 A 复核。**

数据、权重、`.env`、证据图片在 Git 忽略目录或受控交接，不要将测试图片/逐图标注/金额表提前交给 B/C。A 的测试锁清单在本机 `data/snapshots/locked-test-v1/samples.jsonl`，SHA256 为 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`；只有七模型与最终评估方案冻结后才交付内容。A 的汇总证据见 [A_r0_test_lock_summary.md](docs/evidence/A_r0_test_lock_summary.md)。

## 本机路径、启动与验证

仓库根目录：`C:\Users\MR\Desktop\人工智能大作业\receipt-feedback-loop`。以下命令均从该目录执行；不要输出 `.env` 的令牌。

```powershell
# A 的 Label Studio；若未运行，前台启动后访问 http://127.0.0.1:8080
& .\.venv\Scripts\python.exe scripts\local_label_studio.py start

# 检查项目 3 的一张本地测试图是否能经公开图片接口读取
& .\.venv\Scripts\python.exe scripts\diagnose_local_image.py

# 查当前分支和未提交改动；不要直接切换到 B/C 分支覆盖它们
git status --short --branch
git branch -a
```

本机正式 R0：`data/snapshots/ds-r0-v1/` 与 `data/snapshots/ds-r0-v1.zip`（320,685,635 字节；ZIP SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`）。B 的[验收文件](../给成员A_ds-r0-v1_验收结果.md)记录了实际 `receipt_b validate` 退出码 0、状态 `validated`。本次也读取了本机 `snapshot.json` 并重新核对 ZIP/测试清单 SHA256；未重建或修改冻结数据。

A→C 候选池原图交接包已在本机 `data/handoffs/a_to_c_pool_v1.zip` 生成，247,755,443 字节，SHA256 `781f22f1af85c9019d4336bdbcb1a6818122e1629850d8aa8d1a5099dab2ead0`。ZIP 只有 120 张正式 R0 pool 图片和 `pool_images.jsonl`（ID、图片相对路径、SHA256），无标注和测试内容；121 条目 CRC 与逐图哈希已核对。具体见 [A_C候选池交接_v1.md](docs/A_C候选池交接_v1.md)。C 的 `../给A_候选池核验与反馈回流接口修复回传_v1.md` 报告已接收，ZIP/清单/120 张逐图哈希一致；A 未在 C 机器重跑。

供 C 固定 6 张验证评测的完整 `ds-r0-v1.zip` 已由 A 再核验：320,685,635 字节、SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`、182 条目 CRC 无误；**尚未实际发送给 C**。交接操作与不包含锁定测试的边界见 [A_C固定验证数据交接准备_v1.md](docs/A_C固定验证数据交接准备_v1.md)。

Label Studio 本机项目：1 为冷启动 30 图，2 为第二轮可读性复核 30 图，3 为锁定测试逐图复核 100 图；**4 为反馈回流复核项目，现有 1 条本机 Mock 联调任务 161、1 条已提交人工标注、1 条旧预测**；5/6 是效率计时对照项目，分别为 6 张纯人工任务/0 预测和 6 张预标注任务/6 预测，现各 6/6 已提交。项目 5/6 的创建、计时同步、API 导出与自动差异脚本为 `scripts/prepare_a_annotation_timing.py`、`scripts/sync_a_annotation_timing.py`、`scripts/export_a_annotation_timing.py`、`scripts/audit_a_annotation_timing.py`。原始状态与提交完成截图在忽略目录 `evidence/A/17_` 至 `20_`；[计时核对记录](docs/evidence/A_annotation_timing_review_v1.md)写明异常用时和质量复核缺口。任务 161 的私有 API 导出在 `data/handoffs/a_c_local_integration_task161_export.json`；公开摘要见 [A_feedback_local_integration_summary.json](docs/evidence/A_feedback_local_integration_summary.json)。项目 4 的联调记录见 [A_C本机联调回流_v1.md](docs/A_C本机联调回流_v1.md)，不能把 Mock 任务当正式反馈。

异地联调采用本机集成替代跨机网络：同级独立工作树 `../receipt-feedback-loop-c-local` @ `888a2b8`、`../receipt-feedback-loop-b-local` @ `e711694`。C 虚拟环境位于前者的 `.venv-c`，额外安装 `Pillow 11.3.0`（C 的 `requirements-c.txt` 漏声明，已通知其修复）；C 服务只监听 `127.0.0.1:8000`，通过本机私有 `.env` 的 Label Studio Token 对接项目 4，Token 不写入 Git/交接文件。B 工作树通过 `PYTHONPATH` 提供 `receipt_b.label_studio` 预标注转换，未加载正式模型。服务是否仍运行要检查 `GET http://127.0.0.1:8000/health`；若重启须在进程环境重新配置 `LABEL_STUDIO_URL`、`LABEL_STUDIO_PROJECT_ID=4`、`LABEL_STUDIO_TOKEN`、`C_PUBLIC_BASE_URL=http://127.0.0.1:8000` 和 `PYTHONPATH`，不得在命令或截图中明文输出令牌。

B/C 必须在各自分支或独立工作树按其说明安装运行；本机 A 分支不含 `receipt_b/`、`service/`，也没有正式 R0 权重。B 的实际启动/训练命令见其 `docs/B_操作手册.md`，C 的启动命令见其 `README_C.md`。不要用旧联调包的空检测或低阈值性能代替正式准入数据。

## 本次已知问题与未提交状态

- `git status` 显示 **`scripts/prepare_a_locked_test_review.py` 已修改**、**`scripts/diagnose_local_image.py` 未跟踪**。前者为项目 3 补本地图片目录挂载，后者检查图片接口。此前图片接口 404；补挂载后在服务运行时返回 `200 image/png`、338392 字节。**代码仍未提交**；服务现在是否仍在运行要重新测，不能把一次 200 当持续在线。不要为了整理文档替用户提交或丢弃这两处改动。
- `scripts/prepare_a_review_project.py` 未创建项目 2 自己的本地图片 storage。项目 2 复用项目 1 的同一批图片及同一账号，因此项目 1 的 storage 目前可能覆盖这些图片；若迁移或删除项目 1 挂载，项目 2 的图片访问需重验。本次未在服务运行时验证项目 2，不能写成已确认故障。
- 仓库旧 `README.md`、`docs/A_金额与不可读行复核状态.md`、`docs/A_R0_v1构建与测试锁待办.md`、`docs/evidence/A_报告配图清单.md` 含已过时的“待冻结/旧包”描述。以本文件和 [PROGRESS.md](PROGRESS.md) 的核查时点为准；后续应清理旧文档或显著标记其历史性。
- A 电脑本机运行 C 代码的 Mock 推送、旧预测、任务提交与 API 导出已端到端验证；C 电脑跨机推送、正式模型和真实线上反馈仍未验证。**不能把合成 21 图/22 事件或本机 Mock 任务当成真实线上回流**。
- `7580920` 已修复导入响应解析、`feedback_id` 幂等和预标注状态记录，A 已只读核对提交代码；16 项测试是 C 的回传结果。A 本机 C 代码已推送 Mock 任务；C 电脑跨机推送仍未做。详见 [接口交接](docs/A_C反馈回流接口交接_v1.md) 与 C 回传。
- 普通命令行沙箱看不到桌面 v2rayN 和主机服务，先前“10808/8080 无监听”是环境隔离造成的误判。主机网络下 `10808`/`8080` 曾可达；项目 4 现有 1 条本机 Mock 任务。C 跨机器可达性仍需 C 实测，不能把本机 `127.0.0.1` 发给 C 当可达地址。
- C 回传其访问 A `172.29.43.87:8080` 超时；A 重启 Label Studio 后本机经该 IP 得 HTTP 302，项目 4 公开 API 正常，但 A 访问 C `10.57.145.187:8000/health` 与图片 URL 均超时。两台电脑当前不互通；详见 `../给C_A地址实测回传_v1.md`。目前不向 C 电脑交令牌、不做跨机推送。
- A 电脑的本机 C 服务已向项目 4 推送联调任务 161（旧预测 1，已提交人工标注 1），导出后将本机 C 队列置为 reviewed；和“C 电脑跨机不可达”并存。该服务的 Mock 预测 0 行，不能用于预标注效率或模型性能报告。C 的依赖清单缺 Pillow，本机已临时补装；A 未改 C 业务代码。详见 [本机联调记录](docs/A_C本机联调回流_v1.md)。
- C 图片服务 GET 200 但无跨域响应头，Label Studio 初次打开任务 161 显示图片错误。A 的 `scripts/repair_a_feedback_task_image.py 161` 已验证 A 本地图与 C 上传图 SHA256 一致，通过公开 API 注册项目 4 本地候选图 storage、把任务图片改为同源 URL，并保留原 C URL。浏览器刷新后原图可见；此操作不等于 C 端通用 CORS 修复。C 后续异机图片服务仍须处理跨域或受控转存。
- 预标注纠错与纯人工计时原始表已有 12 条 Label Studio 页面用时；操作者说明首张 162/168 很可能同时打开，168 的 2660 秒包含后台等待。原值保留，事后对称排除两组首张后的 5+5 描述统计见 `docs/evidence/A_annotation_timing_summary_v1.json`。旧参考框自动匹配在不同 IoU 门槛下差异很大，A 已检查 `cord_train_0426` 小数字框和 `cord_train_0486` 的模糊旧参考；详见 `docs/evidence/A_annotation_timing_quality_check_v1.md`。尚无严格因果或经真实复核者逐行确认的最终漏标率结论。数据版本/交接/AI 协作表仍需填写。未见正式 R0、三轮 FB/RD、七模型账本、最终测试指标和正式轻量化对照成果。

## 下一位 Codex 直接执行的第一条任务

**A 侧下一条任务：让操作者打开项目 7，逐张修正现有 PaddleOCR 预标注框和转写，确认可读性，独立核对金额后提交全部 20 张。**首张 `cord_train_0080` 是 0 行预测，需从原图补框；其他预测亦可能有大量误检。不得读取原始 pool 真值来生成预标注或替代人工复核。提交后通过 API 导出并生成 `ds-rd1-v1`（44 train/6 val/100 无真值 pool），以 B 冻结清单和协议摘要作验收；数据包仍走组内受控交付。之前的 12 图计时质量逐行复核仍为独立未完成事项。执行前读进度与决策文档、核对 `git status`，保护未提交图片挂载改动；完成后按 `AGENTS.md` 更新文档和证据。

后续依次：与 C 确认项目 4 的跨机地址和可访问图片 URL → 一次真实反馈到 Label Studio 并复核导出 → 构建首轮增量快照；同时完成计时对照和表格；三人对实验协议、签名和准入阈值作真实确认。具体待办见 [PROGRESS.md](PROGRESS.md)。
