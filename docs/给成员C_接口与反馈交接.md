# 给成员 C：模型接口、反馈导出与部署联调需求

发送方：成员 B（训练与实验）。当前已实现训练、推理、离线评估和模型打包入口，正式 `ds-r0-v1` 已验收。现交付 receipt_b 0.1.1 和真实 1 轮兼容检查点导出的独立联调包，实跑结果、完整 JSON、下载及限制见 [给 C 的联调交付](给成员C_联调交付_v1.md)。**尚无正式 R0 或已准入模型**，本次联调包不能作为正式 FB 预测来源或最终精度成果。

## 请 C 现在并行完成

1. 实现识别、反馈、队列和部署记录的服务骨架，绑定 `prediction_id` 与真实模型版本。
2. 与 A 确定候选图片的 `sample_id`、图片摘要和访问地址；不把候选/测试真值暴露给用户、B 或选样逻辑。
3. 按下述格式导出真实反馈事件，首轮至少覆盖 20 张不同候选图片。
4. 与 A/B 共同确定 `configs/experiment.json` 的准入阈值、FB/UC 策略和负责人签名；这些字段目前是待确认项。
5. 完成调用 A 的 Label Studio 公开 API、任务 ID 映射、失败重试及审核后生成新快照的链路。

## B 提供的 Python 模型接口

```python
from receipt_b.pipeline import ReceiptModel

# 先用 CPU 作为答辩联调默认值，避免把 B 的 GPU 条件带入 C 的电脑。
model = ReceiptModel(model_root="models", backend="torch",
                     detector_device="cpu", ocr_device="cpu", threads=4)
status = model.health()   # 未加载时 ready=False
status = model.load("R0") # 要求 models/R0 中存在完整、实际微调过的模型包
result = model.predict("uploads/non_test_receipt.png", sample_id="cord-train-0123")
```

- `load` 会检查包清单和文件摘要、单类 `text_line` 检测器及 OCR 静态图。缺文件或不兼容会报错，不会自动下载替代模型。
- Windows 中文路径由 B 的兼容模块在进程内通过临时英文盘符引用项目目录，退出时核对目标并移除别名；模型目录请保存在同一项目内，或另用纯英文路径。
- `predict` 接收本地图片路径或 PIL 图片对象。服务收到 HTTP 文件后由 C 负责保存、验证类型/尺寸并调用。
- 推理包不含模型切换 API。C 负责管理员鉴权、预加载新实例、预热、原子切换指针和失败回滚；不要在仍服务旧请求的实例上直接覆盖权重。
- `health().ready=True` 仅说明模型已加载。是否准入还需下面的固定验证集质量和时延检查。
- `artifact_purpose` 和 `admission_status` 随 health 和 predict 返回；当前联调包为 `integration_only` / `integration_only_not_for_deployment`，其 `protocol_sha256=null`。C 需显式区分开发接入与正式准入，不能将该包的结果充当正式 R0。
- 实例的并发调用需要 C 串行化或使用独立工作进程；不要假设 Paddle/YOLO 同一个对象天然支持任意并发。
- 用 `backend="onnx"` 可使用包内 ONNX 检测器，但 OCR 仍是同一份微调模型。性能对照时两组都使用 CPU、同线程数和同一图片集合。

## 预测 JSON

实际输出包含：

| 字段 | 含义 |
| --- | --- |
| `schema_version` | `receipt-prediction-v1` |
| `prediction_id` | 本次预测唯一 ID，C 原样保存 |
| `sample_id` | 候选图片固定 ID；用户新上传可由 C 分配并维护映射 |
| `image_sha256` | 输入原图文件摘要（传 PIL 对象时由 C 自行计算并绑定） |
| `model_version` / `bundle_sha256` | 实际加载的模型与包摘要 |
| `protocol_sha256` | 当前冻结的实验协议摘要，反馈导出时原样保留 |
| `width` / `height` | 图片实际像素尺寸 |
| `lines` | 按近似阅读顺序排列的预测行 |
| `total_amount` | IDR 金额字符串，提取失败为 null |
| `total_source_line_ids` | 金额规则使用的预测行 ID |
| `postprocess_version` | 固定为 `idr-total-v1` |
| `inference_ms` | 这次调用的耗时，只能作为单次记录，不能当作最终 P95 |
| `backend` / `confidence_threshold` | 推理后端及置信度阈值 |

每行包含 `line_id`、像素 `bbox=[x1,y1,x2,y2]`、`det_confidence`、`text`、`rec_confidence`。C 另外保存 `deployment_id`、上传时间和原图访问控制信息。不要在日志里打印小票全文。

## 真实反馈导出格式

UTF-8 JSONL，一行一条原始、可追溯的反馈事件。以下为格式示例，所有示例值都需要替换，不能放进真实实验账本：

```json
{
  "feedback_id": "feedback-unique-id",
  "prediction_id": "the-original-prediction-id",
  "idempotency_key": "client-request-unique-key",
  "sample_id": "cord-train-0123",
  "model_version": "R0",
  "image_sha256": "<原图真实摘要>",
  "protocol_sha256": "<B冻结的实验协议摘要>",
  "deployment_id": "deployment-unique-id",
  "error_type": "total_amount",
  "corrected_text": "<真实用户修正，没有则空字符串>",
  "created_at": "2026-12-23T10:00:00Z"
}
```

`error_type` 的唯一允许值与中文 UI 对应：

| UI | 导出值 |
| --- | --- |
| 漏检/漏框 | `missing_box` |
| 错框 | `wrong_box` |
| 错字 | `wrong_text` |
| 总额错误 | `total_amount` |

- 首轮 FB1/RD1 使用 R0 预测；第二轮分别使用 FB1/RD1，第三轮分别使用 FB2/RD2。C 不得把旧模型反馈混进当前 FB 轮次。
- 给 B 选样的导出文件只包含“有误”事件。用户标记“正确”的反馈保留在服务中，不要用其他 error_type 值混入该文件。
- 同一 HTTP 请求重试保留同一个 `feedback_id`/`idempotency_key`，不能制造多个“用户投票”。不同用户或不同真实修正保留独立事件与冲突，C 可在 UI 合并显示，但导出保留原始事件。
- B 的 FB 排序规则已实现：总额错误/漏框优先，再比较不同事件数，最后按最早时间与 sample_id 稳定排序。候选不足 20 张真实反馈时会停止，不会偷偷用随机样本补齐。
- 2026-12-25 对 C `6ed5b16` 发现的两项原始事件/幂等问题，已由 `04fcfd6` 修复并通过 B [复验](给成员C_修复复验与协议追溯更正_v1.md)。正式导出继续用原始事件，UI 队列可合并；B 不读取 queue_report_count 计票。实名和三方日期签名不再是冻结前置条件。
- 若确实收集不到真实反馈，请三人一起把 `strategy_branch` 在首次冻结前改为 `UC`，实验和报告统一称“不确定性选样”，模型版本也使用 UC1/UC2/UC3。
- `corrected_text` 是反馈意见，不是已审核训练真值；必须由 A 在 Label Studio 复核后导出。

请给 B：`feedback/R0_events.jsonl`（组内受控传输）、采集时间范围、实际参与者说明、任务映射与去重验证记录。含原图或用户修正的文件不直接上传 Git。

## 部署准入和回滚

B 对固定 6 张验证图输出 `metrics.json` 和完整流水线 `benchmark.json`。C 在切换前调用：

```python
from receipt_b.evaluation import admission_check
from receipt_b.io import read_json

decision = admission_check(read_json("validation/metrics.json"),
                           read_json("validation/benchmark.json"),
                           read_json("outputs/protocol.json"))
```

准入要求结果属于同一模型包、后端、实验协议和固定验证集；`decision["eligible"]` 为 true 后，仍要实际预热和健康检查。拒绝原因记录在 `failed_checks`。不能拿测试集指标决定准入。

部署记录至少包含 `deployment_id,model_version,bundle_sha256,threshold,switched_at,previous_deployment_id`。所有预测绑定实际部署；回滚加载旧包并恢复旧部署。模型包本身保持不可变。

## B 最终会交付

- 至少两版实际微调的、可切换模型包，含 YOLO、OCR 静态图、环境锁文件和数据/配置/代码三元组。
- 固定验证集指标、准入检查输出、预热/计时说明。
- 七条最终评估主账、逐图预测、GT 行裁图 OCR 结果及对照图。
- Torch/ONNX 在同机同线程下的完整 YOLO+OCR 质量、P50/P95 和体积对照。
- 至少一个历史模型的重放命令。

这些是待完成的交付，不是当前已有成绩。报告中请引用 B 实际生成的记录，保留负结果，不把格式导出本身写成性能提升。

## 请回复 B 的内容

- 服务技术选择、预计联调时间、答辩电脑的操作系统和 Python/GPU 条件。
- 候选图 ID/摘要到服务上传记录的映射办法。
- 真实反馈预计何时能覆盖首轮 20 张候选，以及数据导出路径。
- 共同确定的验证集准入阈值与模型切换、重复提交、平台不可用时的验收办法。
