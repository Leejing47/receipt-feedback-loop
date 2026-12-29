# 给成员 B：C 侧联调进展、已验证结果与待确认事项

日期：2026-12-25。分支 `feat/c-feedback-api`，提交 `efc9e8b`（已推送 GitHub）。
本文记录 C 按你的《给成员 C：B 分支、Python 包与真实联调模型 v1》完成到哪一步，以及仍需 B/A 提供的输入。

## 一、C 已完成并实测的内容

1. **下载并核对你的预发布** `b-c-integration-v000-e1`：`receipt_b-0.1.1-py3-none-any.whl`、`c-integration-v000-e1.zip`、`C_INTEGRATION_README.md` 的 SHA256 与你提供的 `SHA256SUMS.txt` 全部一致；模型包解压到 `models/C-INTEGRATION-v000-e1/`。
2. **C 侧运行环境**：Windows 11 专业版（10.0.26200）、AMD Ryzen 7 H 255（8 核 16 线程）、AMD Radeon 780M 核显、无 NVIDIA GPU；Python 3.11.18。为保持 CPU 部署，`torch==2.6.0+cpu`、`torchvision==0.21.0+cpu`，其余按你的 `requirements.lock.txt`：paddlepaddle 3.3.1、paddleocr 3.7.0、ultralytics 8.4.183、onnxruntime 1.19.2、onnx 1.17.0、numpy 1.26.4、pillow 10.4.0、opencv-python-headless 4.10.0.84。与锁文件的唯一差别是 torch 的 CUDA 版本换成同版本 CPU 版。
3. **接入 `receipt_b`（`service/model_adapter.py`）**：每个部署新建独立 `ReceiptModel` 实例，`load(model_version)` → 预热（64×64 白图检测 + `recognize_crops` 单块 OCR）→ `health().ready` 检查；全部通过后在同一把锁内原子替换服务指针；`predict` 与切换共用锁串行化，不并发调用同一实例。失败保留旧实例与旧部署。`artifact_purpose` / `admission_status` / `protocol_sha256` 原样保留在预测与部署记录中。
4. **准入与切换（`service/admission.py`、`/models/switch`、`/models/rollback`）**：读取并校验 `bundle.json`（`receipt_b.bundle.verify_bundle`），支持 `bundle_sha256` 核验；正式模型调用你的 `receipt_b.evaluation.admission_check(metrics, benchmark, protocol)`，未过线 409 拒绝并写审计事件；`integration_only` 包只有在 `C_ALLOW_INTEGRATION_ONLY=1` 且请求 `development_mode=true` 时才允许加载（403 否则）；
   部署记录字段：`deployment_id, model_version, bundle_sha256, backend, threshold, switched_at, previous_deployment_id, artifact_purpose, admission_status`；回滚按 `previous_deployment_id` 重新加载旧包/旧后端/旧阈值并预热，成功后写入新的部署记录。
5. **反馈闭环（`service/storage.py`、`/feedback`、`/queue`、`/feedback/export`）**：
   - `idempotency_key` 重试只增 `duplicate_count`，不新建单；
   - 同 `image_sha256 + error_type + model_version` 合并计数 `report_count`，优先级 = 基数（漏检/漏框、总额错误 100；错框/错字 50）+ (report_count-1)×5（上限 +100）；
   - 同问题不同 `corrected_text` 保留原记录并写入 `feedback_conflicts`，不覆盖；
   - “识别正确”反馈入库但不入待复核队列、默认不导出；
   - 导出 JSONL 字段：`feedback_id, prediction_id, idempotency_key, sample_id, model_version, image_sha256, protocol_sha256, deployment_id, error_type, corrected_text, created_at, correct, report_count, duplicate_count, review_status, label_studio_task_id`，文件名 `<model_version>_events.jsonl`，仅含有误事件。
6. **Label Studio 推送（`service/label_studio.py`）**：`POST /queue/{id}/push` 通过公开导入 API `POST /api/projects/{project_id}/import` 建任务，任务 `data` 含 `feedback_id, prediction_id, sample_id, image_sha256, model_version, deployment_id, error_type, corrected_text, image`（原图 URL）；建任务成功后调用你的 `receipt_b.label_studio.to_label_studio_prediction` 并通过 `POST /api/predictions` 附旧预测作为预标注；平台未配置/不可用返回 503 并置 `retry`，已推送的不重复建任务。
7. **前端界面（`service/static/index.html`）**：上传/拖拽小票 → 叠加检测框（框与行联动）→ 合计金额、逐行文字与置信度、模型/部署/阈值/耗时/用途状态 → 正确/四类错误 + 修正文字反馈；队列看板（五种状态计数、推送、标为已复核、导出）；部署页（模型包列表、开发模式切换、回滚、部署历史、拒绝/失败审计）。
8. **测试**：`pytest tests -q` 共 6 项通过（Mock 模型 + 假 Label Studio，不使用真实小票）。

## 二、真实联调包实测结果（2026-12-25，C 本机 CPU 4 线程）

| 项目 | 结果 |
|---|---|
| `ReceiptModel.load("C-INTEGRATION-v000-e1")` | `ready=true`，`bundle_sha256=ea6e3e3d872b7f10c7b323fd395f4a0725aa1e3d1422fa978b6cee5a55bca74c`，`artifact_purpose=integration_only`，`postprocess_version=idr-total-v1` |
| 页面开发模式切换（阈值 0.001） | 加载+预热+切换成功；部署记录 `artifact_purpose=integration_only`、`admission_status=integration_only_not_for_deployment` |
| `POST /predict` 识别 C 自绘的合成小票（600×800） | 300 框、44 条非空文字、`total_amount=25000.00`，HTTP 端到端约 90 s（低阈值逐框 OCR，CPU）；单次 `inference_ms≈90 s`，仅说明可运行，不作为性能/精度成果 |
| 默认阈值 0.25 | 0 框、`total_amount=null`（与你的交付说明一致，属正常现象） |
| 真实预测提交 `wrong_text` 反馈并导出 | 入队成功，导出文件含 `image_sha256`、`deployment_id`，`protocol_sha256=null`（联调包未冻结协议） |
| 回滚 | 从联调包回滚到 Mock 成功，旧部署记录保留 |
| 未勾选开发模式切换联调包 | 403 `integration_only_not_deployable`，当前部署不变 |
| Label Studio 未配置时推送 | 503，状态 `retry`；未丢失反馈，配置后可重推 |

**明确不声称**：本次只是开发联调；没有正式 R0、没有 `outputs/protocol.json`、没有两版正式模型的上线/回滚记录、没有真实 Label Studio 实例推送截图（只用假客户端在单测里验证流程）。

## 三、C 需要 B/A 提供或确认的事项

1. **正式 R0 模型包与准入产物**：按当前 C 代码，正式模型包放到 `models/<model_version>/`（含完整 `bundle.json`、`protocol_sha256` 非空、`artifact_purpose` 不是 `integration_only`）；固定验证集结果与协议放到：
   - `artifacts/<model_version>/validation/metrics.json`
   - `artifacts/<model_version>/validation/benchmark.json`
   - `artifacts/protocol.json`
   也可在切换请求里显式传入路径（须位于 `C_ARTIFACTS_ROOT` 内）。请确认正式版本命名（`R0`？）以及 `metrics.json` / `benchmark.json` 的 `backend` 与 C 请求的 `torch`/`onnx` 一致。
2. **五个准入阈值与实验协议**：`yolo_map50_min`、`ocr_line_accuracy_min`、`end_to_end_accuracy_min`、`total_amount_accuracy_min`、`latency_p95_ms_max`，以及 FB/UC 的选择、三人签名与日期。C 侧硬件条件如上（CPU-only，无 GPU）；`latency_p95_ms_max` 若以 C 机器为准，需要你给出 C 机器上的 benchmark 数据或接受 C 使用自己在同机同线程下测得的 `benchmark.json`（请确认由谁生成、是否允许）。
3. **至少两版可切换的正式模型包**（含正式 R0 与任一后续轮次；如做 ONNX 轻量化，请给带 `detector.onnx` 的同版本包），用于正式“切换→拒绝→回滚”演示与报告截图。
4. **候选池与真实反馈采集**：C 需要 A 提供候选池 120 张原图（无真值，按 `sample_id` 命名，如 `cord_train_xxxx`）或允许 C 以只含图片+ID 的方式取用，才能让用户在网页上对候选图产生真实反馈并覆盖首轮 20 张不同候选图。C 原图存储与 `sample_id`、`image_sha256` 的映射在 `service/data/service.sqlite3` 的 `predictions` 表，可供核对。当前 C 只用自绘合成图验证流程，不能算真实反馈覆盖。
5. **Label Studio 实例配置**：需要 A 的 Label Studio 实例地址、项目 ID、API Token（只放 C 本地环境变量，不入 Git），以便 C 做一次真实推送并截图 `label_studio_task_id`；C 推送是否要直接推到 A 的复核项目还是独立回流项目，请 A 确认。
6. **导出文件交付方式**：`service/data/feedback/<model_version>_events.jsonl`（含原图/修正内容，按你的要求走组内私有渠道，不进 Git）；请确认当前字段是否满足你的 FB 选样读取脚本，若需要增加字段（如 `ui_error_label`、参与者代号）请告知。
7. **确认 CPU 版 torch 环境**：C 本机无 NVIDIA GPU，采用 `torch==2.6.0+cpu` + 其余按你的锁文件；请确认这符合你的部署验收口径，或告知必须使用 `cu118` 锁。

## 四、C 给 B 的答复（对应你文档“请回复 B 的内容”）

- 服务技术选择：FastAPI + SQLite + 单页静态前端，入口 `service.app:app`；测试 `pytest tests -q`；启动命令见 `README_C.md`。
- 联调时间：已完成 receipt_b 0.1.1 的真实加载与推理验证（2026-12-25），后续正式 R0 到位后可立即接入，预计无需改 C 侧代码。
- 答辩电脑条件：Windows 11、AMD Ryzen 7 H 255（8 核 16 线程）、无 CUDA；Python 3.11.18；建议固定 CPU 4 线程。
- 候选图 ID/摘要映射：`predictions` 表保存 `prediction_id, sample_id, image_sha256, image_path, model_version, deployment_id`；原图按 `uploads/<image_sha256>.<ext>` 命名，重复上传同图不重复落盘。
- 真实反馈覆盖时间：C 侧功能与导出已就绪；待 A 提供候选池原图与 LS 配置后，可由同学在页面反馈并在当天导出首轮 20 张事件的 JSONL。
- 准入阈值与切换/重复提交/平台不可用验收办法：阈值数值待三人共同签字；重复提交已实现幂等键、同图同问题合并与冲突保留；平台不可用时推送进入 `retry` 且不丢事件，恢复后重推只产生一个 Label Studio 任务；切换未过准入返回 409/403 且保留旧部署。