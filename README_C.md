# C 成员服务：在线识别、反馈回流、模型切换与网页界面

成员 C 负责评分项 1（数据闭环架构设计）与 5（在线服务与反馈回流）。本目录提供：

- FastAPI 在线服务：识别、反馈、去重合并、队列、Label Studio 推送、导出、模型准入/切换/回滚；
- 单页前端：上传小票、检测框叠加、逐行文字与合计金额、反馈控件、队列看板、部署管理；
- 与成员 B 的 `receipt_b` 真实模型包适配（`C-INTEGRATION-v000-e1` 联调包已实测跑通）。

> 目前 B 只发布了 `integration_only` 联调包（旧数据上 1 个 epoch 的兼容检查点），**不是正式 R0**，
> 不能作为正式上线/准入成果；正式模型到位后按同一接口加载即可，无需改代码。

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
| POST | `/queue/{id}/push` | 调 Label Studio 公开导入 API 建任务并附旧预测；失败置 `retry`，已推送不重复建 |
| POST | `/queue/{id}/review` | 标记已复核（后续由 A 导出并生成新数据快照） |
| GET | `/feedback/export` | 导出有误事件 JSONL（可选 `model_version`、`include_correct`），带 `protocol_sha256` |
| GET | `/models` | 列出 `models/` 下的模型包及其用途/准入标记 |
| POST | `/models/switch` | 校验包摘要与准入 → 新建实例加载 → 预热 → 健康检查 → 原子切换 |
| POST | `/models/rollback` | 用上一个部署记录重新加载旧包/旧后端/旧阈值并切换 |
| GET | `/deployments` | 当前部署、部署历史、拒绝/失败审计事件 |
| GET | `/uploads/{name}` | 原图访问（按摘要命名，供页面与 Label Studio 引用） |

### 反馈去重、合并与优先级

- `idempotency_key` 相同：视为客户端重试，只增加 `duplicate_count`，不新建单；
- 同一 `image_sha256 + error_type + model_version`：视为同一问题，合并计数 `report_count`，优先级随之提高（`base + (report_count-1)*5`，上限 +100）；
- 同一问题但 `corrected_text` 不同：原记录保留，同时写入 `feedback_conflicts` 表，导出仍按原始事件保留；
- 优先级基数：漏检/漏框、总额错误 = 100，错框/错字 = 50；
- “识别正确”的反馈写入库（`review_status=correct`），不进入待复核队列，默认不导出给 B。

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

当前 6 项单元测试全部通过（使用 TestClient + Mock 模型 + 假 Label Studio），覆盖：识别与上传回读、非图片拒绝、反馈幂等/合并/冲突、正确反馈不入队、Label Studio 失败重试与重复推送不建新任务、导出字段、管理员鉴权、切换失败保留旧部署、回滚、联调包未开开发模式被拒。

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

**仍待正式阶段完成**：正式 R0 模型与 `outputs/protocol.json`、五个准入阈值与三人签名、两版正式模型的上线/回滚演示、
真实 Label Studio 实例的推送截图（当前只在单测中用假客户端验证过流程）。

## 5. 目录结构

```
service/
  app.py             FastAPI 应用工厂与全部路由
  config.py          环境变量配置
  model_adapter.py   Mock 模型、receipt_b 适配器、ModelManager（加载/预热/原子切换/串行推理）
  admission.py       对 receipt_b.evaluation.admission_check 的封装与路径校验
  storage.py         SQLite：predictions / feedback / feedback_conflicts / deployments / deployment_events
  label_studio.py    Label Studio 公开 API 客户端（建任务、附预测）
  static/index.html  单页前端（无外部依赖，可离线使用）
tests/test_service.py  服务接口与流程测试
```