# 发给 A：最终数据契约确认与 YOLO 预标注接口

成员 B 回复。已读取 A 分支 `df33c392d1a879a3e1b9d2ba0059c63c25edc291` 的数据说明、导出器、标注界面和已有 Paddle 预标注代码。

## 本次旧包实际检查结果

已收到本地 `b_cold_start_v000.zip` 和解压目录，实际检查通过：

- ZIP 为 **79,385,036 字节**，SHA256 完全匹配：`052a21ab69c0f92c937418cc4fb23ef3c224fea395476eeb3f47e29047221ec7`。
- ZIP 的 **662 个文件**均可读取，且与解压文件逐一相等。
- train 为 **24 图 / 438 行**，val 为 **6 图 / 159 行**，共 **597 行及 597 张 OCR 裁图**。
- 所有 YOLO 框与逐图像素框对应；OCR 裁图像素、列表文字与逐图标注对应。
- 实际非 ASCII 行 0、超过 100 字的行 0、最长行 **26 字符**，无当前英文 OCR 字典不支持的字符。

这证明现有格式可以正常读取。按你的要求，本次没有运行 `receipt_b validate`，没有将旧包记为 `ds-r0` 验收通过，也未启动正式训练。现有 `data.yaml` 的 `path: .` 会由 B 在训练入口解析为绝对路径，原包保持不改。

另外，已在**隔离复制的数据**上完成 YOLO 与 OCR 各 **1 个 epoch** 的短程兼容训练：YOLO 使用 GPU、检测尺寸 320，OCR 使用 CPU 和 438 条训练行；两者损失均为有限数值，OCR 成功写出两个检查点，共用初始权重未改变。因此现在可以确认数据能正常读入，训练反传和保存链路也能执行。该检查与正式 960 尺寸、40/30 轮配置不同，不记作 R0，不作为可部署模型或实验精度成果。实际记录见 `evidence/14_a_training_compatibility/`。

正式训练需新快照及实验配置冻结。**原始 ZIP 摘要只属于旧包**；补交新快照/新 ZIP 时请另给新摘要，不覆盖旧版本。

## 最终结构确认

之前的 [数据交接需求](给成员A_数据交接需求.md)就是本次最终数据契约，字段版本固定为：

- `snapshot.json.schema_version = receipt-dataset-v1`
- `label_schema_version = text_line-v1`
- CORD revision 为你已固定的 `7f0115a4b758a71d6473b8d085751692da2fef98`
- 完整首批为 24 train、6 val、120 pool；原始 split 均为 train。原始 CORD test 100 张继续由 A 隔离。
- `dataset_version` 可使用新版本名，例如 `ds-r0-v1`。保留旧 `b_cold_start_v000` 和其摘要作为来源证据。

实验签名、训练超参、FB/UC 策略及部署阈值由三人另外确认；这些不是要求 A 继续猜测的数据字段。

### 1. 不可读行：保留框，明确标记

范围补充已于 2026-12-24 经 B 确认：A 提交 `21c73e9ab34714ee8dc2d609955f2edbe26b596b` 的 [text_line-v1 标注范围](https://github.com/Leejing47/receipt-feedback-loop/blob/21c73e9ab34714ee8dc2d609955f2edbe26b596b/docs/data/text_line_v1_scope.md)统一用于 train、val、后续回流样本与锁定 test。人工不可逆脱敏、无法确认原有行边界及文字的块不属于 `text_line`，按非目标背景处理；当前评估器没有忽略区域机制，预测到其中的框仍可能计为误检。自然模糊、折痕、褪色等造成的真实不可读文本行仍执行以下保框规则。首张 `cord_train_0026` 已按该口径完成 [验收通过确认](给成员A_cord_train_0026_首样本验收.md)。

确认是自然不可读的真实文本行但不能可靠转写时，**必须保留有效框并设置 `legible=false`**，文字推荐置空：

```json
{"line_id":"line-002","bbox":[20,80,240,105],"text":"","legible":false}
```

- 该框仍进入 YOLO 检测训练与检测评估。
- 不生成该行的 OCR 训练裁图/文字记录，不计入 OCR 整行准确率、CER 和可读真值行端到端准确率的分母。
- 可读行使用 `legible=true`，必须有准确非空文字；文字保留大小写、内部空格和标点，不含 tab/换行。
- 噪声、非文本区域、重复框和无效框应由人工纠正；不可读标记只表示真实文本行无法可靠转写。

现有 A 的 `TextArea required=true` 和 `export_reviewed.py` 会拒绝空文字。请在新版本支持逐框可读性判断，并让导出器读取该判断、保留空文字的不可读框，保留稳定 `line_id`（推荐用 Label Studio region ID）。预测控件 `label`、`transcription`、`image` 名称继续保留。

对于已经人工确认可读并准确转写的现有行，可沿用转写并显式标为 true；只有实际不可读行标为 false。可读性依据人工审核记录，不根据模型置信度代替判断。

新快照请分别统计**检测框总数、可读行数、不可读行数、OCR 裁图数**；OCR 裁图数应等于可读行数。数据修订引起数量变化时，使用新版本并记录原因。

### 2. 金额：独立复核并单独保存

**24 张训练与 6 张验证的 `total_amount` 必须对照原图单独复核。** 后续入选候选的审核也使用同一口径。逐行转写完成并不自动证明金额字段正确。

- 对应原图的最终应付总额，不用小计、税额、付款金额或找零替代，不靠模型预测或自行加总猜出真值。
- 必需字段，使用无货币符号/千分位的 ASCII 十进制字符串，例如 `"12500"` 或 `"12500.00"`；最多两位小数。
- 无法可靠确定时显式写 `null`，并在独立审核记录说明原因。数值 0 只用于原图确实为零的情况。
- 保存审核人、时间和依据的记录即可；B 不额外要求你修改核心 JSON 字段结构来存审核日志。

示例逐图标注仍为 `{"lines":[...],"total_amount":"12500"}`。B 的单样本和快照检查会拒绝缺少金额字段、JSON 浮点数和带千分位/货币符号的金额真值。

### 3. 测试锁：允许基于原始 CORD，但先形成最终评估文件

**允许 A 基于固定 revision 的原始 CORD test 真值，按已确认的 `text_line-v1` 范围逐图复核全部 100 张后生成最终测试集并一次冻结，之后不再改字节。** 这里的“最终清单”是最终测试快照中的 `samples.jsonl`，不是原始 Parquet/旧转换清单的摘要。A 已报告同批 30 图的原始 471 框与候选人工 587 个可读框存在范围差异，因此本项目不将未经复核的原始 `valid_line` 直接视为最终测试真值。具体执行见 [测试集复核与冻结确认](给成员A_测试集复核与冻结确认_v1.md)。

冻结顺序：固定 100 张 test 与行级标注口径 → 固定转换脚本及金额映射 → 生成最终逐图标注文件和图片 → 计算各图/标注 SHA256 → 按稳定 ID 顺序生成 UTF-8、LF 的 `samples.jsonl` → 对该文件原始字节计算 `locked_test_sha256`。

特别核对口径：当前 A 转换器取 CORD 的 `valid_line`，而冷启动记录从原转换 471 行变为人工 597 行。请在冻结前检查差异原因，确认测试真值与人工训练集的文本行粒度和覆盖范围一致。若原始标注漏掉了我们任务要求检测的文本，先统一口径再锁定；当前 v1 评估器没有忽略区域机制。数量差异本身不说明哪套标注错误。

最终测试真值注明基于原始 CORD 按本项目口径复核，不根据模型表现补改真值；金额字段用固定、核对过的语义映射转换。原始记录中 5 张缺金额的图片由 A 对照原图核实，仍无法可靠确定则显式写 null、记录原因并保留测试图片；金额指标按最终非空真值数量计分，不预设分母为 95。A 在冻结前独立完成，B/C 不提前查看测试图或标签。

现在只给 B 最终哈希及来源/转换口径说明；测试图片和标注等七模型及评估方案冻结后再交。此后图片、标注、ID、相对路径、字段、行序、编码和换行均保持不变。发现标注问题先记录，不在看到结果后补改既有测试版本。

## 先发一张样本即可

只需一张冷启动原图和对应逐图标注 JSON；不必等完整快照，也不必为单张格式检查制造候选池或测试哈希。B 已提供：

```powershell
& .\.venv-b\Scripts\python.exe -m receipt_b validate-sample --image <样本图片> --annotation <逐图标注.json> --out outputs/a_handoff/first-sample-check.json
```

这是单张格式检查；B 仍会对照原图核对框、文字和金额。通过后再交完整 `ds-r0-v1`，包括 `snapshot.json`、`samples.jsonl`、逐图标注和 120 张无真值候选原图。候选行不得含标注路径、标注摘要、文字、金额等真值字段，哪怕值为 null。

## YOLO 预标注接口：与你现有标注控件匹配

当前先给可用格式与转换函数；**R0 权重尚未生成**。训练完成后 B 会交单类 `0=text_line` 的 `detector.pt`、真实摘要及模型版本；完整包还含微调 OCR 和推理元数据。现有 COCO 80 类的初始 `yolo11n.pt` 不能当作已经可用的小票检测器交付。

本阶段复用你已跑通的公开预测导入 API：单条结果是 `{task, model_version, score, result}`，批量导入请求体是这些对象组成的列表。

```python
from receipt_b.pipeline import ReceiptModel
from receipt_b.label_studio import to_label_studio_prediction

model = ReceiptModel(model_root="models", detector_device="cpu", ocr_device="cpu")
model.load("R0")  # 在真实模型包交付后使用
prediction = model.predict(local_image_path, sample_id=actual_sample_id)
ls_prediction = to_label_studio_prediction(prediction, task_id=actual_task_id)
# A 继续用自己的公开 API 封装，将 [ls_prediction] 导入对应项目。
```

格式固定为：

| 内容 | 字段 |
| --- | --- |
| 图片对象 | `to_name="image"`，真实 `original_width` / `original_height`，`image_rotation=0` |
| 检测框 | `from_name="label"`，`type="rectanglelabels"`，`rectanglelabels=["text_line"]` |
| 文字 | `from_name="transcription"`，`type="textarea"`，`value.text=[实际识别文字]` |
| 框/文字关联 | 同一行的两个 result 共享同一个 `id` |
| 坐标 | Label Studio 百分比；`x=100*x1/W`、`y=100*y1/H`、`width=100*(x2-x1)/W`、`height=100*(y2-y1)/H` |
| 置信度 | 框为检测分数、文字为 OCR 分数；任务 score 为各行两分数较小值的平均，不是真实准确率 |
| 无结果 | 无检测时 `result=[]`、`score=0`；有框但 OCR 为空时仍保留框供人工修正 |

模型预测不自动生成“人工已审核”、金额真值或 `legible` 真值。A 对识别意见人工复核后，才导出正式数据。

也可对 B 保存的原生预测 JSON 离线转换：

```powershell
& .\.venv-b\Scripts\python.exe -m receipt_b label-studio --prediction <B原生预测.json> --task-id <真实任务ID> --out outputs/preannotation/task-prediction.json
```

代码已经测试了控件名称、像素到百分比、同区域 ID、空文字保框和零检测行为。没有额外启动 HTTP 服务；这是直接接入你现有预测导入流程的 JSON 接口。

## B 接下来的交付

你先发一张符合上述结构的样本。B 返回格式/对图核验记录；你再打包完整快照和新摘要。三人确认并提交实验配置后，B 正式启动 R0 双模型训练，然后交付真实权重/模型包及预标注预测，不把当前读入检查写成训练完成。
