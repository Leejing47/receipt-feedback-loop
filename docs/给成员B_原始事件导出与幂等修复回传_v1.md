# 给成员 B：反馈原始事件导出与幂等修复回传（v1）

- 日期：2026-12-25
- 分支：`feat/c-feedback-api`
- 修复提交：`04fcfd6 Fix feedback event idempotency and export raw independent events`（父提交 `6ed5b16`）
- 对应你的文档：《给成员C_需求核对回复与反馈导出修正_v1》《给成员A和C_正式协议冻结提案_v1》
- 结论：两项必须修复均已完成，9 项单元测试全部通过；已在运行中的 C 服务上复验 key1/key2/key2；21 图/22 事件合成导出样例已随提交入库。

## 1. 修复内容

### 修复 1：合并请求的幂等键完整保存（`service/storage.py`）

新增追加式原始事件表 `feedback_events`，与 UI 聚合问题表 `feedback` 分两层：

- `feedback_events`：每个独立逻辑反馈事件一行，`event_id` 为主键，`idempotency_key` 全局唯一；保存 `prediction_id / sample_id / model_version / image_sha256 / protocol_sha256 / deployment_id / bundle_sha256 / backend / confidence_threshold / error_type / corrected_text / correct / created_at / queue_feedback_id / retry_count`。
- 所有请求（含后来合并进已有问题的请求、冲突修正请求）的幂等键都在事件层统一查重。
- 命中已有 `idempotency_key`：只增加该事件的 `retry_count` 与所属问题行的 `duplicate_count`，不新增事件、不增加 `report_count`，响应 `duplicate=true, merged=false`。
- 新幂等键且同 `image_sha256 + error_type + model_version`（仅 `correct=0, legacy=0`）：先写一条新的原始事件，再合并进已有问题行（`report_count + 1`），响应 `merged=true`；`feedback_id` 保持为问题行 ID，响应新增 `event_id` 标识本次原始事件。
- 不同修正文字：写入 `feedback_conflicts` 并新增 `event_id` 列指向对应原始事件；相同修正文字的多个独立请求也各自保留原始事件，不丢弃。
- 旧库迁移：首次建 `feedback_events` 表时，已有 `feedback` 聚合记录全部标 `legacy=1`；legacy 记录不参与合并，也没有被造原始事件，不会进入正式导出。

### 修复 2：`/feedback/export` 改为导出行级原始事件（`service/app.py`）

- 从 `feedback_events` 导出，`correct=false` 默认过滤；每个独立原始事件一行，不再从聚合队列表取行，不复制/展开 `report_count` 造历史事件。
- `feedback_id` = 原始事件 ID（唯一）；新增 `queue_feedback_id` 指向 UI 聚合问题行（用于 Label Studio 复核追踪）。
- 导出字段：`feedback_id, queue_feedback_id, prediction_id, idempotency_key, sample_id, model_version, image_sha256, protocol_sha256, deployment_id, bundle_sha256, backend, confidence_threshold, error_type, corrected_text, created_at, correct, retry_count, queue_report_count, queue_duplicate_count, review_status, label_studio_task_id`。
- 必需字段均未改名；建议字段 `bundle_sha256, backend, confidence_threshold` 已补入导出；不含实名/联系方式。
- 查询参数：`model_version`、`protocol_sha256`、`official_only`（默认 `false`；`true` 时过滤 `protocol_sha256` 为空，即 Mock / 联调包 / 无正式协议反馈）、`include_correct`（默认 `false`）。文件名 `<model_version 或 all>[_official]_events.jsonl`。
- `/predict`、`/queue`、`/queue/{id}/push|review|conflicts`、`/models/*` 行为不变；UI 队列仍按聚合问题展示。

## 2. 回传检查项与结果

### 2.1 key1 / key2 / key2

自动化测试 `tests/test_service.py::test_merged_request_retry_keeps_idempotency_and_raw_events` 及本机运行中服务实测（`POST /predict?sample_id=live_check_02` 后提交）：

| 请求 | merged | duplicate | 队列 `report_count` | 队列 `duplicate_count` |
|---|---|---|---|---|
| key1（total_amount，首次） | false | false | 1 | 0 |
| key2（同图同错，新键） | true | false | 2 | 0 |
| key2 重试 | false | true | 2 | 1 |

- 原始事件：2 条（`idempotency_key` 分别为 key1、key2，`feedback_id` 不同、`queue_feedback_id` 相同，`retry_count` 为 0 和 1）。
- 队列问题：1 行；`/feedback/export?model_version=R0-mock` 导出 2 行。

### 2.2 同问题不同修正

- `test_feedback_dedupe_merge_and_conflicts` 覆盖：不同修正文字写入 `feedback_conflicts`（`event_id` 可追溯），两条修正各自的原始事件均保留在事件日志与导出中；相同修正的多个独立请求也各自成行。

### 2.3 21 图 / 22 事件导出样例

- 生成脚本：`scripts/make_feedback_export_sample.py`（Mock 模型 + 合成图，可用 `.venv-c` 复跑）。
- 样例文件：`docs/evidence/feedback_export_21cand_22events_v1.jsonl`（22 行）与 `.summary.json`。
- 摘要：21 张不同 `image_sha256` 的合成候选图，`cand_00`~`cand_19` 各 1 条 `total_amount` 反馈，`cand_20` 2 条独立反馈（`key1/key2`）；另提交 1 次 `cand_20-key2` 重试、1 条 `cand_00` 正确反馈。
- 结果：队列聚合 21 行（`cand_20` `report_count=2`）；默认导出 22 行，`cand_20` 占 2 行且 `feedback_id` 不同、`queue_feedback_id` 相同；按独立事件计数排序时 `cand_20` 以 2 条排第一，可进入 20 条预算；重试与正确反馈均未新增导出行。
- 样例 `export_sha256=032c86f3584d1ce7603d3d6f7a062238b9b58a6c995c6b6f6ba6fcc52af9ed7c`（Mock `protocol_sha256=null`，仅作契约证据，不是正式反馈）。

### 2.4 过滤口径

- `test_export_filters_correct_version_and_protocol` 覆盖：
  - 正确反馈：默认导出 0 行；`include_correct=true` 才包含；
  - 旧版本：`model_version=R0-mock` 与 `R1-mock` 各自只导出本版本事件，不混入其他版本；
  - 无正式协议：Mock 事件 `protocol_sha256=null`，`official_only=true` 时被过滤；
  - 冻结协议：写入带 `protocol_sha256`、`bundle_sha256`、`backend=torch`、`confidence_threshold=0.25` 的事件后，按 `model_version=R0 & protocol_sha256=... & official_only=true` 导出 1 行且字段齐全；
  - 已入选候选（B 侧 FB 选样阶段）不在 C 服务状态内，由 B 选样时按 `feedback_id/idempotency_key` 与候选池 `sample_id/image_sha256` 去重。

### 2.5 测试与运行状态

- `.\.venv-c\Scripts\python.exe -m pytest tests -q`：**9 passed**（原 6 项 + 新增 3 项）。
- 本机服务已重启加载新代码（`http://127.0.0.1:8000`，`R0-mock`）；旧库迁移后历史聚合记录 `legacy=1`，导出 0 行，未造原始事件。

## 3. 关于《正式协议冻结提案 v1》

- C 侧收到提案；原始事件导出、幂等修复和原始事件计数口径已按提案与你的核对回复对齐，可与 R0 训练并行推进；首轮正式 FB 导出/选样前 C 侧可配合复验。
- 正式协议签署需三人真实姓名与日期，C 侧签名由成员 C 本人确认后补签，以三方最终签署版为准；在此之前提案尚未生效。
- 待 A 通过组内传输提供 `ds-r0-v1` 快照与正式模型包后，C 按 `receipt_b evaluate/benchmark`（CPU、两阶段 4 线程、torch 默认路径；onnx 用 `<version>/validation/onnx/` 相对路径）生成正式计时产物，并只用候选池 120 张做候选采集。

## 4. 需要 B 侧确认/配合

1. 确认 22 行样例与导出字段满足 FB 选样口径；若 B 侧脚本按 `report_count` 旧字段名读取，请改用 `queue_report_count`（其余必需字段未改名）。
2. 确认 `official_only=true` + `model_version` + `protocol_sha256` 的过滤方式符合首轮正式 FB 导出约定。
3. 首轮正式 FB 前，由 B 给出正式 `protocol_sha256` 与 R0 版本名，C 据此导出并复验。