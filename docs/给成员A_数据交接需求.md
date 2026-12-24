# 给成员 A：B 的首批数据与后续增量交接需求

发送方：成员 B（训练与实验）。数据字段与标注口径现确认为 `receipt-dataset-v1` / `text_line-v1`。补充问题、实际旧包检查结果和预标注接口见 [最终确认与预标注接口](给成员A_数据契约最终确认与预标注接口_v1.md)。实验签名、训练参数及部署阈值另由三人确认，不改变本数据结构。

## 请先交付这一批，B 就能开始 R0

- CORD train 中的 24 张训练图、6 张固定验证图，以及 120 张候选池原图。
- 30 张冷启动图片需要人工复核的文本行框和逐行文字；候选池只提供原图及身份信息。
- 固定的 CORD 数据源提交哈希、`text_line-v1` 标注口径、样本/图片/标注摘要，以及你单独保管的 100 张测试集清单摘要。
- 先完成一张样本的双方验收，再导出完整快照。B 已提供 YOLO/PaddleOCR 格式生成代码，双方共同核对反投影框和行裁图。

**不要把候选池原有真值、完整 CORD 标签包、测试图片或测试标签一起发给 B/C。** 选样 ID 冻结后，再仅开放入选样本的审核标注。

## 首批目录

在受控传输中交付完整目录，放到 B 本地 `data/snapshots/ds-r0/`：

```text
ds-r0/
  snapshot.json
  samples.jsonl
  images/
    cord-train-0001.png
    ...
  annotations/
    cord-train-0001.json
    ... 仅 train/val 的 30 份标注
```

`data/` 已被 Git 忽略。仓库保存脚本和非敏感版本记录；真实快照通过组内受控方式交接。

### snapshot.json

以下所有占位符都要换成真实值，不能直接作为数据运行。

```json
{
  "schema_version": "receipt-dataset-v1",
  "dataset_version": "ds-r0",
  "parent_version": null,
  "source_revision": "<Hugging-Face数据源的40位提交哈希>",
  "label_schema_version": "text_line-v1",
  "locked_test_sha256": "<A保管的最终test/samples.jsonl原始文件的64位SHA256>",
  "samples_file": "samples.jsonl"
}
```

`locked_test_sha256` 是对**最终要交付的测试 `samples.jsonl` 原始字节**计算的摘要，不是测试图片集合的任意统计值。请提前冻结文件路径写法、行顺序和换行；后续改动任何字节都会导致 B 的锁定检查失败。现在只给 B 摘要，不给测试清单内容。PowerShell 可使用 `Get-FileHash -Algorithm SHA256 -LiteralPath <清单路径>`。

### samples.jsonl

UTF-8，每行一个 JSON 对象。训练/验证行的字段：

```json
{
  "sample_id": "cord-train-0001",
  "source": "naver-clova-ix/cord-v2",
  "original_split": "train",
  "group_id": "receipt-0001",
  "usage": "train",
  "image_path": "images/cord-train-0001.png",
  "image_sha256": "<真实图片文件SHA256>",
  "annotation_path": "annotations/cord-train-0001.json",
  "annotation_sha256": "<真实标注文件SHA256>"
}
```

- `usage` 只允许 `train`、`val`、`pool`；首批数量严格为 24/6/120。
- 首批都来自原始 CORD train，不使用 dev/test 充当冷启动或候选池。
- `sample_id` 使用英文、数字、点、短横线或下划线，保持各轮不变。
- 同一张小票的重复拍摄用同一个 `group_id`；组不能跨 train/val/pool。
- 图片不能完全重复。近似重复仍需 A 人工或专门工具筛查，不能只依靠文件摘要。
- 所有路径相对快照根目录，使用 `/`；不能用绝对路径或 `../`。
- 验证集的 ID、图片、标注在每个后续快照中保持不变。

候选池行使用相同身份字段，`usage` 改为 `pool`，**整个对象不能包含** `annotation_path`、`annotation_sha256`、`lines`、`labels`、`text`、`total_amount` 或 `ground_truth` 字段，哪怕值为 null。

### 单张审核标注

```json
{
  "lines": [
    {
      "line_id": "line-0001",
      "bbox": [20, 30, 260, 55],
      "text": "TOTAL 12500",
      "legible": true
    }
  ],
  "total_amount": "12500"
}
```

这只是格式示例，不是实验样本或识别结果。

- `bbox` 为原图像素 `[x1,y1,x2,y2]`，左上到右下，宽高必须大于零，不得越界。转换原多边形后请检查行合并。
- 请去除 EXIF 旋转歧义，再确定像素坐标；B 按实际像素裁图，不额外旋转。
- 一框对应一条文本行，`line_id` 在单张图内唯一。保留原始多边形和转换记录供追溯。
- `legible` 必须显式为 true/false；不可读行仍保留检测框，但不进入 OCR 分母。
- 可读行文字不能为空，不含换行/tab，去除行首尾无意义空格，保留内部空格、大小写及标点。
- 当前接口使用官方 `en_PP-OCRv4_mobile_rec` 字典，最大可读行长 100。超长或字典无法编码时 B 会报错，请一起决定修订配置或标注口径，然后重新冻结，不能静默删掉困难样本。
- `total_amount` 是必需字段。30 张冷启动图需要对照原图独立复核最终应付总额，存为无货币符号、无千分位的金额字符串，例如 `"12500"` 或 `"12500.00"`。确实无法确定时显式写 null，不能缺字段，也不能用 0 代替未知。不要使用 JSON 浮点数。
- 确认是自然不可读的真实文本行时必须保留检测框并设 `legible=false`，`text` 推荐置为 `""`。它参加检测训练/评估，排除在 OCR 裁图和可读行端到端准确率分母之外。
- 人工不可逆脱敏、无法确认原有行边界与文字的块不属于 `text_line`。该范围已由 B 确认，统一适用于 train、val、后续回流样本与锁定 test，依据为 A 提交 `21c73e9ab34714ee8dc2d609955f2edbe26b596b` 的 [范围补充](https://github.com/Leejing47/receipt-feedback-loop/blob/21c73e9ab34714ee8dc2d609955f2edbe26b596b/docs/data/text_line_v1_scope.md)。这些块是非目标背景，不是评估忽略区；预测框仍可能计为误检。不恢复或猜测隐藏文字。

## 每轮选样后的交接

1. B 交付 `outputs/selections/FB1.json`、`RD1.json` 等不可覆盖的入选 ID 文件。
2. A 只对入选样本揭开并审核真值；保存真实标注工时、审核人、任务 ID 和数据版本。
3. 分别导出两个分支快照，例如 `ds-fb1`、`ds-rd1`，不要把两组新增数据混合给两组一起训练。
4. 每个快照包括该分支累计 train、固定 val，以及该分支尚未入选的 pool；原始图片身份保持不变。

| 快照轮次 | train | val | 剩余 pool |
| --- | ---: | ---: | ---: |
| R0 | 24 | 6 | 120 |
| 第 1 轮 | 44 | 6 | 100 |
| 第 2 轮 | 64 | 6 | 80 |
| 第 3 轮 | 84 | 6 | 60 |

两个分支可以自然选中同一候选，但各分支内部不能重复计数。`parent_version` 指向同分支上一轮（第一轮指向 `ds-r0`）。A 保留所有历史快照，不覆盖旧标注文件。

## 测试集最后才交

A 已报告原始 CORD `valid_line` 与人工冷启动标注存在范围差异。B 确认按同一 `text_line-v1` 口径由 A 逐图复核全部 100 张 test、核实金额后，再计算最终测试锁，执行细则见 [测试集复核与冻结确认](给成员A_测试集复核与冻结确认_v1.md)。原始 5 张缺金额记录不得删图、换图或填 0；确实无法确认的用显式 null，金额指标另报有效分母。现在仅给 B 最终测试锁及汇总说明，测试内容仍由 A 隔离。

等 B 已冻结 R0、两组各三轮这七个模型并生成 `final-test-lock.json` 后，才向 B 开放 100 张 CORD test 与审核标注。另交独立 test 快照，其 `samples.jsonl` 的 `usage` 和 `original_split` 都为 `test`，其他字段格式相同；该文件摘要必须等于第一天提供的 `locked_test_sha256`。

## 请回复 B 的内容

- 数据预计交付时间与负责人。
- 一张脱敏示例和转换后的标注，供 B 先验收。
- 固定数据源 revision、行框口径、金额真值映射办法，以及测试锁摘要。
- 是否存在非 ASCII 字符、超过 100 字的文本行、无法明确金额的图片。
- Label Studio 任务 ID、导出记录、预标注计时实验原始表路径。

B 的验收命令：`python -m receipt_b validate --snapshot data/snapshots/ds-r0/snapshot.json`。通过后双方再填原协作包中的交接验收表。
