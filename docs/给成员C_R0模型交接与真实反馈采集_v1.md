# 给 C：R0 模型交接与真实反馈采集 v1

R0 的 YOLO 40 轮、OCR 30 轮训练、Torch/ONNX 导出、B 机器完整固定验证及计时均已完成。模型包目录为 `models/R0`，内部 `bundle.json` 的逻辑摘要为 `505529bfae56e8688aaa3504e10d0778574e90ada12ca4cb587504b8064853ef`。

正式协议逻辑摘要：`27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`。训练源码提交：`3fea6f2b2d9912393592a85dad5944c77d6b8d25`。推理运行包为新交付的 `receipt_b` 0.1.2，模型训练来源与运行包版本分别记录，不改写已有模型来源。

## 结果和使用范围

| 指标 | B 机器固定验证实测 | 门槛 |
| --- | ---: | ---: |
| 检测 AP50 | 60.20% | ≥70% |
| GT 行文字准确率 | 147/157 = 93.63% | ≥80% |
| 端到端行准确率 | 81/157 = 51.59% | ≥60% |
| 总额准确率 | 4/6 = 66.67% | ≥80%，当前至少 5/6 |
| Torch CPU 4 线程 P95 | 19.61 秒，B 机器 | C 机器目标 ≤20 秒 |
| ONNX CPU 4 线程 P95 | 19.70 秒，B 机器 | C 机器目标 ≤20 秒 |

Torch/ONNX 的本次质量指标一致，仍是同一个 R0 模型，不算两个训练版本。检测、端到端和金额三项未达到事前门槛，`admission-B.json` 为 `eligible=false`。B 机器结果不是 C 目标设备的正式准入结果，不要伪造 `approved=true`、修改阈值或绕过生产模型切换检查。

该版本可用于受控实验中的真实预测、人工核对和错误反馈采集。若现有生产切换接口拒绝未准入模型，请保持拒绝结果；实验采集应使用独立、明确标注未准入的实验入口或离线流程。不要覆盖当前可用模型或把旧兼容模型改名为 R0。

## 文件与加载

私有仓库预发布标签为 `b-r0-v1`。交付目录包含 `models/R0/`、`artifacts/protocol.json`、`artifacts/selection-policy-v1.json`、B 双后端 `metrics.json` / `benchmark.json` / `admission-B.json`、完整实际默认预测 JSON 样例、运行包 wheel 和 `SHA256SUMS.txt`。ZIP 原始字节摘要以该清单为准，不要与 `bundle_sha256` 或协议逻辑摘要混用。清单也在分支 `artifacts/R0/release-manifest.json` 中回传。

在已有 C 的 Python 3.11 CPU 推理环境中安装新 wheel，不用 B 训练机的 CUDA 构建替换 C 的 CPU Torch。依赖沿用已验证的 C 环境；wheel 的 `--no-deps` 不会补装缺失依赖。

```powershell
python -m pip install --no-deps --force-reinstall receipt_b-0.1.2-py3-none-any.whl
```

```python
from receipt_b.pipeline import ReceiptModel

model = ReceiptModel(model_root="models", backend="torch",
                     detector_device="cpu", ocr_device="cpu", threads=4)
model.load("R0")
print(model.health())
# predict 接收本地图片路径；sample_id 必须是冻结 pool 中对应图片的真实 ID。
prediction = model.predict("实际候选图片路径.png", sample_id="对应候选ID")
```

`load("R0")` 会校验内部包文件摘要；`health()` 返回版本、模型摘要、后端、CPU 线程及准入状态；`predict()` 返回 `prediction_id`、`sample_id`、图像摘要、逻辑协议摘要、版本、框/文字/置信度和总额字段。ONNX 仅将 `backend` 改为 `onnx`，不改变模型或协议身份。

实际默认预测 JSON 样例来自新 wheel 对已知验证图的真实推理；不是虚构输出，也不是 AP 计算用的 0.001 低阈值样例。样例用于字段联调，不能伪装成 pool 真实反馈。

## C 接下来的任务

1. 核对 SHA256、加载 R0，并回传 `health`、完整模型摘要、协议摘要和设备信息。安装、加载或预测失败时保留原错误及日志。
2. 从 A 受控取得与 B 验收字节一致的 6 图固定验证数据，在 C 目标机器 CPU 4 线程重放以下命令；返回真实质量、计时及准入检查，不把 B 文件冒充 C 实测。
3. 在受控实验入口对 pool 原图真实预测，由实际参与者对照原图提交错误，第一轮收集至少 20 张不同候选 ID 的真实有误反馈，导出原始事件 JSONL。先回传已审阅图数、不同错误图数、参与角色及预计交付时间；不要承诺尚不存在的反馈。

```powershell
python -m receipt_b evaluate --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol artifacts/protocol.json --backend torch --device cpu --ocr-device cpu --threads 4 --out artifacts/R0/C-validation/torch
python -m receipt_b benchmark --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol artifacts/protocol.json --backend torch --device cpu --ocr-device cpu --threads 4 --out artifacts/R0/C-validation/torch/benchmark.json
python -m receipt_b gate --metrics artifacts/R0/C-validation/torch/metrics.json --benchmark artifacts/R0/C-validation/torch/benchmark.json --protocol artifacts/protocol.json --out artifacts/R0/C-validation/torch/admission.json
```

ONNX 使用独立输出目录和 `--backend onnx`。计时固定 3 次预热，6 图各 5 次，共 30 条；完整本地流水线，不含加载和 HTTP。20 秒门槛不因实测结果变动。

反馈原始事件保留 `feedback_id`、`prediction_id`、`idempotency_key`、`sample_id`、`model_version=R0`、`image_sha256`、`protocol_sha256`、带时区 `created_at` 和真实错误类型。错误类型为 `total_amount` / `missing_box` / `wrong_box` / `wrong_text`。重复请求不算新增独立反馈；Mock、旧模型、空协议或合成事件不计入正式 FB。

不要向 C/B 提前交锁定测试内容，不用固定验证图冒充 pool 反馈。反馈不足就报告缺口；不随机补齐、不自动改 UC。B 收到可验收的 20 张真实错误图后冻结 FB1 入选清单，A 再复核标注，B 验收增量快照后开训。
