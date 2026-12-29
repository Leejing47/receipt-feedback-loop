# C 成员服务：在线识别、反馈回流、模型切换与网页界面

> 整合版入口：本仓库已包含receipt_b源码，优先按[统一启动说明](docs/统一启动与合并验收_20261229.md)安装 `-e .`；下方旧wheel流程为历史交付示例。

成员 C 负责评分项 1（数据闭环架构设计）与 5（在线服务与反馈回流）。本目录提供：

- FastAPI 在线服务：识别、反馈、去重合并、队列、Label Studio 推送、导出、模型准入/切换/回滚；
- 单页前端：上传小票、检测框叠加、逐行文字与合计金额、反馈控件、队列看板、部署管理；
- 与成员 B 的 `receipt_b` 真实模型包适配（`C-INTEGRATION-v000-e1` 联调包已实测跑通）。

> 2026-12-26 已从 B 的 `b-r0-v1` 预发布拿到正式实验模型 `models/R0` 与 `artifacts/protocol.json`（`receipt_b 0.1.2`）。
> R0 的用途标记为 `formal_experiment`，B 预评估 `eligible=false`，**当前保持生产准入拒绝**，不得把 R0 当作已准入生产模型；
> 真实反馈采集需使用明确标注未准入的受控实验入口或独立实例。旧的 `C-INTEGRATION-v000-e1` 仍仅用于开发联调。

## 1. 环境与启动

使用 Python 3.11（B 的 `receipt_b` 0.1.1 在 Python 3.11 / Windows 上验证）。

```powershell
# 1) 创建环境（项目内 .venv-c 已被 .gitignore 忽略）
python -m venv .venv-c
.\.venv-c\Scripts\python.exe -m pip install -r requirements-c.txt
.\.venv-c\Scripts\python.exe -m pip install pytest httpx   # 仅运行测试时需要

# 2) 准备 B 的模型包（只需一次）
#    从 GitHub 预发布 b-c-integration-v000-e1 下载 c-integration-v000-e1.zip 与 wheel，
#    解压后保证目录结构为 models/C-INTEGRATION-v000-e1/（内含 bundle.json、detector.pt、ocr/ 等）
.\.venv-c\Scripts\python.exe -m pip install models\_release\receipt_b-0.1.1-py3-none-any.whl

# 3) 启动服务（默认加载占位 Mock 模型，可随时在页面上切换）
$env:C_ALLOW_INTEGRATION_ONLY = "1"      # 允许开发模式加载 integration_only 联调包（可选）
.\.venv-c\Scripts\python.exe -m uvicorn service.app:app --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。

`receipt_b` 的完整推理依赖（与 B 的 `models/C-INTEGRATION-v000-e1/requirements.lock.txt` 对齐）：
torch 2.6.0、torchvision 0.21.0、ultralytics 8.4.183、paddlepaddle 3.3.1、paddleocr 3.7.0、
onnxruntime 1.19.2、onnx 1.17.0、numpy 1.26.4、pillow 10.4.0、opencv-python-headless 4.10.0.84。
C 的答辩电脑使用 CPU 推理：`torch==2.6.0+cpu` 即可（无需 CUDA，安装体积更小）。

### 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `C_SERVICE_DATA` | `service/data` | SQLite、上传原图、导出文件的保存目录 |
| `MODEL_ROOT` | `models` | 模型包根目录，每个子目录一个版本（含 `bundle.json`） |
| `C_ARTIFACTS_ROOT` | `artifacts` | 正式准入门槛产物目录（`<version>/validation/metrics.json`、`benchmark.json`、`protocol.json`） |
| `C_ALLOW_INTEGRATION_ONLY` | 空 | 设为 `1` 才允许以开发模式加载 `integration_only` 联调包 |
| `C_EXPERIMENT_MODE` | 空 | 设为 `1` 时页面与 `/health` 明确标注“受控实验入口（未准入）”；必须配合独立端口与独立 `C_SERVICE_DATA`，不得用于生产 |
| `INITIAL_MODEL_VERSION` | `R0-mock` | 启动时加载的模型版本；失败会回退 Mock 并记录审计事件 |
| `INITIAL_MODEL_BACKEND` / `INITIAL_MODEL_THRESHOLD` | `torch` / `0.25` | 启动模型的推理后端与阈值 |
| `C_ADMIN_TOKEN` | 空 | 设置后 `/models/switch`、`/models/rollback` 必须带 `X-Admin-Token` |
| `C_PUBLIC_BASE_URL` | 空 | 推送到 Label Studio 时原图可访问的公网前缀；空则用请求的 base_url |
| `LABEL_STUDIO_URL` / `LABEL_STUDIO_TOKEN` / `LABEL_STUDIO_PROJECT_ID` | 空 | Label Studio 公开 API 配置；未配置时推送进入 `retry` |
| `C_CPU_THREADS` | `4` | 推理线程数 |

## 2. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 单页前端界面 |
| GET | `/health` | 服务、当前模型与部署状态 |
| GET | `/api/config` | 前端所需的公开开关（是否允许联调模式等） |
| POST | `/predict` | multipart `file`，可选 `sample_id`；保存原图与完整预测 JSON，返回 `prediction_id`、`lines`、`total_amount`、`image_url` |
| POST | `/feedback` | 正确/有误、四类错误、修正文字；带幂等、合并、冲突处理 |
| GET | `/queue` | 队列列表 + 各状态计数（pending / pushed / reviewed / retry / correct） |
| GET | `/queue/{id}/conflicts` | 同一问题的不同修正意见（冲突记录） |
| POST | `/queue/{id}/push` | 调 Label Studio 公开导入 API 建任务并附旧预测；已推送不重复建，同一 `feedback_id` 先查已有任务再建（幂等）；导入用 `?return_task_ids=true` 并用 `task_count`/`task_ids` 校验；预标注成功/失败状态与错误保存到队列记录，失败不改变 `review_status=pushed`（不自动标记已复核） |
| POST | `/queue/{id}/review` | 标记已复核（后续由 A 导出并生成新数据快照） |
| GET | `/feedback/export` | 从**原始事件日志**导出行级 JSONL（每个独立反馈事件一行）；可选 `model_version`、`protocol_sha256`、`official_only`、`include_correct`；默认只导有误反馈 |
| GET | `/predictions/export` | 导出原始预测 payload JSONL（每行一个 `prediction_id`，含框、文字、置信度、金额与版本字段）；`only_feedback=true` 只导有误反馈引用的预测，可配 `model_version`、`protocol_sha256`、`official_only` |
| GET | `/models` | 列出 `models/` 下的模型包及其用途/准入标记 |
| POST | `/models/switch` | 校验包摘要与准入 → 新建实例加载 → 预热 → 健康检查 → 原子切换 |
| POST | `/models/rollback` | 用上一个部署记录重新加载旧包/旧后端/旧阈值并切换 |
| GET | `/deployments` | 当前部署、部署历史、拒绝/失败审计事件 |
| GET | `/uploads/{name}` | 原图访问（按摘要命名，供页面与 Label Studio 引用） |

### 反馈去重、合并与优先级

两层存储，职责分离：

- **`feedback_events`（追加式原始事件日志）**：每个独立逻辑反馈事件一行，`event_id` 唯一，`idempotency_key` 全局唯一；包含 `prediction_id/sample_id/model_version/image_sha256/protocol_sha256/deployment_id/bundle_sha256/backend/confidence_threshold/error_type/corrected_text/created_at/queue_feedback_id/retry_count`。**所有请求的幂等键（包括后来被合并进已有问题的请求）都在这一层统一查重**。
- **`feedback`（UI 聚合问题行）**：同一 `image_sha256 + error_type + model_version` 的多条独立事件合并成一条队列问题，便于页面展示与 Label Studio 复核；`report_count` 仅在新增独立事件时 +1。

规则：

- `idempotency_key` 在事件日志中已存在：视为客户端重试，只增加该事件的 `retry_count` 与所属问题行的 `duplicate_count`，不新增事件、不增加 `report_count`；
- 新幂等键、同一 `image_sha256 + error_type + model_version`：先写一条新的原始事件，再合并进已有问题行（`report_count + 1`，`feedback.duplicate_count` 不变）；
- 同一问题但 `corrected_text` 不同：原记录保留，新修正写入 `feedback_conflicts`（带对应 `event_id`），且新修正的原始事件仍独立保留；
- 优先级基数：漏检/漏框、总额错误 = 100，错框/错字 = 50；合并加成 `min(report_count-1, 20) * 5`；
- “识别正确”的反馈写入事件日志与 `feedback`（`review_status=correct`），不进入待复核队列，默认不导出给 B。

### 反馈导出（与 B 的 FB 选样口径对齐）

`/feedback/export` 从 `feedback_events` 导出，**每个独立原始事件一行**（不是每个聚合队列问题一行），因此 21 张候选图、22 个独立事件会导出 22 行，同一张图的两条独立反馈 `feedback_id` 不同、`queue_feedback_id` 相同，B 按独立 `feedback_id/idempotency_key` 计数选样时不会丢事件。

- 必需字段：`feedback_id`（= 原始事件 ID，唯一）、`queue_feedback_id`、`prediction_id`、`idempotency_key`、`sample_id`、`model_version`、`image_sha256`、`protocol_sha256`、`error_type`、`corrected_text`、`created_at`；另含 `deployment_id`、`bundle_sha256`、`backend`、`confidence_threshold`、`correct`、`retry_count`、`queue_report_count`、`queue_duplicate_count`、`review_status`、`label_studio_task_id`。
- 默认 `include_correct=false`（正确反馈不导出）；`official_only=true` 过滤掉 `protocol_sha256` 为空的 Mock / 联调包反馈；`model_version` 与 `protocol_sha256` 用于限定某一轮正式 FB 的模型与冻结协议。
- 历史兼容：旧库首次迁移时，原有 `feedback` 聚合记录没有原始请求依据，全部标记 `legacy=1`，**不会**被造出原始事件或进入正式导出。

### 模型切换与回滚（对应 B 的 `admission_check`）

1. 读取并校验 `models/<version>/bundle.json`（`receipt_b.bundle.verify_bundle`）；请求带 `bundle_sha256` 时必须一致；
2. `artifact_purpose == integration_only` 的包只有在 `C_ALLOW_INTEGRATION_ONLY=1` 且请求 `development_mode=true` 时才允许加载，部署记录保留 `integration_only_not_for_deployment` 标记；否则 403；
3. 正式模型必须通过 `receipt_b.evaluation.admission_check`（同一模型包/后端/协议/固定验证集，五个阈值全部达标），未过线 409 并写入审计事件；
4. 用**全新实例**加载模型 → 预热（空图检测 + 单块 OCR，不接触真实小票）→ `health().ready` 检查；
5. 全部通过后在锁内原子替换当前实例指针并写入 `deployments`；任何一步失败都保留旧实例与旧部署记录；
6. 回滚按 `previous_deployment_id` 重新加载旧包、旧后端、旧阈值并预热，成功后写入新的部署记录（新的 `previous_deployment_id` 指向刚被替换的部署）。

`predict` 与模型加载/切换共用一把锁，串行化对 Paddle/YOLO 实例的访问，避免并发调用同一实例。

## 3. 前端界面

- **识别与反馈**：选择/拖拽图片 → 开始识别 → 图片上叠加文本框，鼠标移到某一行会高亮对应框；右侧显示合计金额、模型/部署/后端/阈值/耗时/用途状态和逐行文字表；下方“识别正确”或“错误类型 + 修正内容”提交反馈，提示是否合并/冲突/重复。
- **反馈队列**：五种状态计数卡片、队列表格（优先级、状态、sample_id、错误类型、修正、上报×重试×冲突、模型版本、Label Studio 任务号），支持单条推送、全部待处理推送、标为已复核、导出 JSONL。
- **模型部署**：当前部署信息、模型包列表、切换表单（模型版本、后端 torch/onnx、阈值、开发模式复选框、管理员令牌、可选准入产物路径）、回滚按钮、部署历史与拒绝/失败审计日志。

## 4. 测试与实测记录

```powershell
.\.venv-c\Scripts\python.exe -m pytest tests -q
```

当前 16 项测试全部通过（使用 TestClient + Mock 模型 + 假 Label Studio，另含针对模拟 Label Studio 1.22 HTTP 服务的客户端测试），覆盖：识别与上传回读、非图片拒绝、反馈幂等/合并/冲突、合并请求重试幂等（key1/key2/key2 → 2 原始事件、1 队列行、report_count=2、1 次重试）、21 图/22 独立事件导出 22 行（重复候选可见）、导出过滤正确反馈/跨版本/无协议与冻结协议字段、正确反馈不入队、Label Studio 失败重试与重复推送不建新任务、预标注失败显式记录且不标已复核、管理员鉴权、切换失败保留旧部署、回滚、联调包未开开发模式被拒。
Label Studio 客户端专项测试覆盖：`?return_task_ids=true` 请求与 `task_count=1`/`task_ids=[id]` 校验、已有 `feedback_id` 任务复用不重复导入、响应缺任务 ID 时按 `feedback_id` 反查、响应丢失后重试不重复建任务、`task_count=0` 或多任务报错、旧版列表响应兼容。

合成导出样例（21 张合成候选图、22 个独立事件、1 次重试、1 条正确反馈；队列 21 行、导出 22 行，`cand_20` 占 2 行）：

```powershell
.\.venv-c\Scripts\python.exe scripts\make_feedback_export_sample.py docs\evidence\feedback_export_21cand_22events_v1.jsonl
```

输出位于 `docs/evidence/feedback_export_21cand_22events_v1.jsonl` 与同名 `.summary.json`（使用 Mock 模型，`protocol_sha256=null`，仅作契约样例，不是正式反馈）。

2026-12-25 在本机（Windows，CPU，4 线程）对真实联调包 `C-INTEGRATION-v000-e1` 的实测：

| 验证项 | 结果 |
|---|---|
| 下载附件 SHA256 与 `SHA256SUMS.txt` 核对 | wheel、模型 ZIP、README 三个附件全部一致 |
| `receipt_b.pipeline.ReceiptModel.load` | `ready=true`，`bundle_sha256=ea6e3e3d…`，`artifact_purpose=integration_only` |
| 页面开发模式切换（阈值 0.001） | 加载+预热+切换成功，部署记录带 `integration_only_not_for_deployment` |
| 通过 `POST /predict` 识别合成小票 | 300 框、44 条非空文字、`total_amount=25000.00`，HTTP 耗时约 90 s（低阈值下逐框 OCR，CPU） |
| 默认阈值 0.25 | 预测 0 框、`total_amount=null`（与 B 交付说明一致，属正常） |
| 真实预测提交 `wrong_text` 反馈 | 入队成功，导出 JSONL 带 `image_sha256`、`deployment_id`，`protocol_sha256=null`（联调包未冻结协议） |
| 回滚 | 从联调包回滚到 Mock 成功，旧部署记录保留 |
| 未勾选开发模式切换联调包 | 403 `integration_only_not_deployable`，当前部署不变 |

2026-12-26 在 C 本机（Windows 11，AMD Ryzen 7 H 255，CPU 4 线程，`receipt_b 0.1.2`）对正式实验模型 `R0` 的独立固定验证重放结果：

| 指标 | C 实测 Torch | C 实测 ONNX | 门槛 | 结果 |
|---|---:|---:|---:|---|
| 检测 AP50 | 60.20% | 60.20% | ≥70% | 不通过 |
| GT 行文字准确率 | 93.63% (147/157) | 93.63% (147/157) | ≥80% | 通过 |
| 端到端行准确率 | 51.59% (81/157) | 51.59% (81/157) | ≥60% | 不通过 |
| 总额准确率 | 66.67% (4/6) | 66.67% (4/6) | ≥80% | 不通过 |
| P95 延迟（6 图×5 次） | 39.64 s | 39.17 s | ≤20 s | 不通过 |
| 准入结论 | `eligible=false` | `eligible=false` | — | 保持生产拒绝 |

C 侧产物在本地忽略目录 `artifacts/R0/C-validation/{torch,onnx}/`（`metrics.json`、`benchmark.json`、`admission.json`），不提交 Git。R0 仅通过独立数据目录、端口 8001 的受控实验入口（`C_EXPERIMENT_MODE=1`）加载，不进入生产切换；生产 8000 仍为 `R0-mock`。`/feedback/export` 统一写 LF 换行，返回的 `sha256` 与落盘文件字节一致。

真实反馈样例（C 对照原图确认 `cord_train_0012.png` 的 Total 为 96,000，R0 返回 `total_amount=null`，提交 `total_amount` 反馈，修正值 `96000`）位于 `docs/evidence/R0_sample_feedback_cord_train_0012_v1.jsonl`，单条事件，SHA256 `dcae43075f7676d4ab166e9fe3409fc961af11bcbe8485deb94852a64998bdce`。

**仍待完成**：首轮至少 20 张不同候选图的真实有误反馈（当前 1 张样例，待 A 核对契约后批量采集）；真实 Label Studio 跨机推送截图；FB1–3、RD1–3 与最终报告。

## 5. 目录结构

```
service/
  app.py             FastAPI 应用工厂与全部路由
  config.py          环境变量配置
  model_adapter.py   Mock 模型、receipt_b 适配器、ModelManager（加载/预热/原子切换/串行推理）
  admission.py       对 receipt_b.evaluation.admission_check 的封装与路径校验
  storage.py         SQLite：predictions / feedback / feedback_events / feedback_conflicts / deployments / deployment_events
  label_studio.py    Label Studio 公开 API 客户端（建任务、附预测）
  static/index.html  单页前端（无外部依赖，可离线使用）
scripts/make_feedback_export_sample.py  生成 21 图/22 事件合成导出样例
docs/evidence/       合成导出样例与摘要（契约证据）
tests/test_service.py  服务接口与流程测试
```