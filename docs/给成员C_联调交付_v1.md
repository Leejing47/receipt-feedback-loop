# 给成员 C：B 分支、Python 包与真实联调模型 v1

日期：2026-12-24（UTC）。本次解决代码可见性及真实推理接入，不宣称正式 R0、七模型实验或部署准入已完成。

2026-12-25 流程更正：本文及旧预发布附件中“等待三人姓名/日期签名”的旧说明已撤销，见 [最新更正](给成员C_修复复验与协议追溯更正_v1.md)。追溯备注可空，自动时间和 Git 提交保留；正式参数仍须定稿。现有 C 推理包无需为了这项 B 冻结入口调整而更换。

## 分支与可下载交付

- B 分支：[feat/b-training-experiments](https://github.com/Leejing47/receipt-feedback-loop/tree/feat/b-training-experiments)。最新 commit 以该分支和 Pull Request 的 head 为准，另由 B 随交接消息提供完整 hash；不要求先合并 main 才能联调。
- 下载：[B 给 C 的联调预发布](https://github.com/Leejing47/receipt-feedback-loop/releases/tag/b-c-integration-v000-e1)。仓库为私有，需先用已加入仓库的 GitHub 账户登录。
- `receipt_b-0.1.1-py3-none-any.whl`：可安装 Python 包，已在隔离目标目录安装、用 `python -I` 导入并实际加载模型；不是仅在源码目录中 import 成功。
- `c-integration-v000-e1.zip`：模型、真实预测 JSON、Torch/ONNX 的联调指标与计时、环境锁、配置草案及交付说明。原图、训练标签、候选真值和测试内容均不打入包。
- `SHA256SUMS.txt`：ZIP、wheel 和本次安装说明的原始文件 SHA256。单个模型文件和逻辑模型包摘要还记录在 `bundle.json`。

**这是实际训练过的联调模型，不是 MockModel；它尚不能用于正式识别服务准入或答辩效果演示。** 它来自旧 `b_cold_start_v000` 上 YOLO/OCR 各 1 个 epoch 的兼容训练，检测尺寸 320。正式 R0 仍需在已验收的 `ds-r0-v1` 上按冻结协议重新训练，两者不能混记。

## 接入方法与 Python 接口

B 实测环境为 Windows / Python 3.11、Torch 2.6.0+cu118、Paddle CPU 3.3.1、PaddleOCR 3.7.0、Ultralytics 8.4.183。完整实际版本见交付包中的 `runtime-versions.json` 和模型目录的 `requirements.lock.txt`；该锁文件用于匹配 B 的已测环境，不能当成所有平台通用的依赖锁。

解压 ZIP 到 C 的服务工作目录，在该目录启动服务，使 `models/` 位于工作目录内。Windows 中文路径的临时盘符现在绑定服务工作目录，而非 wheel 所在的 `site-packages`；外部模型目录可使用纯英文路径。

```powershell
# 使用 Python 3.11 的独立环境；下列依赖锁匹配 B 的 Windows 环境。
python -m pip install -r models/C-INTEGRATION-v000-e1/requirements.lock.txt --extra-index-url https://download.pytorch.org/whl/cu118
python -m pip install receipt_b-0.1.1-py3-none-any.whl
```

```python
from receipt_b.pipeline import ReceiptModel

model = ReceiptModel(model_root="models", backend="torch",
                     detector_device="cpu", ocr_device="cpu", threads=4)
before = model.health()  # ready=False
loaded = model.load("C-INTEGRATION-v000-e1")
result = model.predict("uploads/receipt.png", sample_id="实际图片ID")
# 仅用于开发页面字段联调时，可明确指定 confidence=0.001；不要改成正式默认阈值。
```

`health/load/predict` 是 Python 方法，不是 B 提供的 HTTP 路由；C 在 FastAPI 中包装。`predict` 接受本地路径或 PIL.Image，不接受远程 URL。使用路径时返回输入文件 SHA256；使用 PIL 对象时 C 需自行保存并绑定原图摘要。加载失败抛出异常，不自动替换成别的模型。

本包 `load` 成功后的 `health` 为 `ready=true`、`artifact_purpose="integration_only"`、`admission_status="integration_only_not_for_deployment"`。`ready` 表示实际后端已加载；C 必须保留联调用途标志。仅在开发联调模式明确启用此包，正常部署准入仍应拒绝它。

## 完整预测 JSON 与联调限制

ZIP 根目录的 `prediction-example-torch.json`、`prediction-example-onnx.json` 均来自真实默认阈值 0.25 推理，包含所有顶层字段，当前 `lines=[]`。不要用手写识别文本替换它们并冒充真实结果。

`prediction-example-torch-low-confidence.json` 是已安装 wheel 对 `cord_train_0026` 实际执行 `confidence=0.001` 的非空行输出，供页面框和文字字段联调；包含真实置信度和完整行列表，**不是可靠转录或最终默认阈值效果**。此次调用情况与文件摘要见 `wheel-runtime-check.json`。

所有实际 JSON 包括 `schema_version,prediction_id,sample_id,image_sha256,model_version,bundle_sha256,protocol_sha256,width,height,lines,total_amount,total_source_line_ids,postprocess_version,inference_ms,backend,confidence_threshold,artifact_purpose,admission_status`。每行包含 `line_id,bbox,det_confidence,text,rec_confidence`；bbox 为原图像素 xyxy。

本联调包的 `protocol_sha256=null`。C 的开发适配器可以显式允许这个状态，但不得把它导出为正式 FB 反馈或充当已冻结实验预测。正式 R0 到位后必须绑定真实协议摘要。金额提取失败仍为 null，空行和空金额属于合法推理结果。

## 实测指标与后端说明

ZIP 的 `integration-validation/torch/` 和 `integration-validation/onnx/` 各含真实 `metrics.json`、`benchmark.json` 和 `health.json`。这些使用旧包 6 图 / 159 行，**不是新正式验证集的 6 图 / 157 行**；指标的 `artifact_purpose=integration_only`、`evaluation_split=legacy_val_integration_only` 明确区分。

| 项目 | Torch | ONNX |
| --- | ---: | ---: |
| AP50（检测阈值下限 0.001） | 0.04602 | 0.04764 |
| GT 行裁图 OCR 整行准确率 | 0.89937 | 0.89937 |
| 默认 0.25 阈值下预测框数 | 0 | 0 |
| 默认阈值端到端准确率 | 0 | 0 |
| 金额准确率 | null；有效分母 0 | null；有效分母 0 |
| B 电脑 CPU P50 / ms | 45.65 | 28.00 |
| B 电脑 CPU P95 / ms | 60.56 | 31.07 |

两后端都为 CPU、4 线程、3 次预热、6 图各计时 5 次，共 30 条计时；测量包括本地图像读入/摘要/解码、检测、按检测结果执行 OCR 和金额规则，不含 HTTP。**由于默认阈值下没有检测框，OCR 分支为空，这些低延迟不能证明有效整票识别速度、正式准入达标或已实现轻量化收益。** C 电脑性能也不能直接采用 B 的数据。

Torch 使用单类 `detector.pt`；ONNX 使用 batch=1、FP32、固定 `[1,3,320,320]`、opset 17、无内置 NMS 的单类 `detector.onnx`，由 ONNX Runtime CPUExecutionProvider 加载并执行后处理。两者 OCR 都使用同一份实际微调的 Paddle 静态图，ONNX 不是整个 YOLO+OCR 流水线的转换。调用时用 `backend="onnx",detector_device="cpu"`。

## SHA256、切换与回滚版本

模型版本：`C-INTEGRATION-v000-e1`；模型清单摘要：

`ea6e3e3d872b7f10c7b323fd395f4a0725aa1e3d1422fa978b6cee5a55bca74c`

`bundle_sha256` 是规范化清单的逻辑摘要，与压缩 ZIP 的文件 SHA256 不同；ZIP 和 wheel 的传输校验使用 `SHA256SUMS.txt`。`ReceiptModel.load` 会逐项核对实际模型文件摘要及额外文件，包内容保持不可变。

C 的切换记录继续保存 `deployment_id,model_version,bundle_sha256,backend,threshold,previous_deployment_id,switched_at`。新建独立实例加载/预热，成功后原子替换服务指针；失败保留旧实例和部署记录，不在原实例上覆盖权重。回滚恢复原包、原后端和原阈值；并发请求应串行化模型访问或使用独立进程。

本次只交一个真实训练版本，尚无两版正式模型的上线/回滚记录。可先联调加载、拒绝准入、切换失败保持旧部署，以及开发模式下的 Mock → 实包；不能把这些过程写成正式模型已上线或已完成两版真实模型回滚。

## 正式 R0 交付仍需完成

正式 `ds-r0-v1` 已通过 ZIP、182 文件及 `receipt_b validate` 验收，固定验证集指纹为 `af77d14f4ec71145add54cfa4ee69d1471bfc382aad30e45c6134bf792c74b11`。以下尚未完成，不能给出虚构文件或代替其他成员签字：

| C 请求 | 当前状态 |
| --- | --- |
| 正式 R0 模型、正式验证 `metrics.json/benchmark.json` | 尚未训练生成；本次提供的是独立联调产物 |
| `outputs/protocol.json` | 尚未生成；三人签名和五个准入阈值仍空，现有 `configs/experiment.json` 只是待确认配置 |
| `yolo_map50_min` | 待三人确认，0 到 1 |
| `ocr_line_accuracy_min` | 待三人确认，0 到 1 |
| `end_to_end_accuracy_min` | 待三人确认，0 到 1 |
| `total_amount_accuracy_min` | 待三人确认，0 到 1 |
| `latency_p95_ms_max` | 待三人确认，毫秒，需明确 C 的部署硬件 |

请 C 提供服务运行的 OS/Python/CPU/GPU 条件，与 A/B 确认上述五个数值、FB 或 UC、训练设备及签名；B 随后运行协议冻结与正式训练。正式部署仍只允许同模型包、同后端、同协议、同固定验证集的指标和计时通过准入，再预热切换。现有 `admission_check` 对本次联调指标明确返回 `eligible=false,failed_checks=["integration_only"]`。

也请 C 将自己的 `feat/c-feedback-api` / `b63301e` 实际 push 并发出 PR 链接，便于按真实代码联调；该版本号为 C 在消息中报告，B 没有替 C 推送本地分支。

## 附：真实默认阈值完整返回

```json
{
  "schema_version": "receipt-prediction-v1",
  "prediction_id": "7e9a623f-02e4-4cd1-a752-24f0065383d9",
  "sample_id": "cord_train_0026",
  "image_sha256": "973282ec60c140c6c1b971c458df9f0ad188905a36005dee50c8c57e09021311",
  "model_version": "C-INTEGRATION-v000-e1",
  "bundle_sha256": "ea6e3e3d872b7f10c7b323fd395f4a0725aa1e3d1422fa978b6cee5a55bca74c",
  "protocol_sha256": null,
  "width": 1108,
  "height": 1478,
  "lines": [],
  "total_amount": null,
  "total_source_line_ids": [],
  "postprocess_version": "idr-total-v1",
  "inference_ms": 94.17070006020367,
  "backend": "torch",
  "confidence_threshold": 0.25,
  "artifact_purpose": "integration_only",
  "admission_status": "integration_only_not_for_deployment"
}
```
