# 给 A 和 C：正式协议冻结提案 v1

日期：2026-12-25。**本提案数值已由 B 作为技术方案 B-R0-v1 固定，正式协议已生成，R0 已启动。** 当前以 [正式协议](../artifacts/protocol.json)及[启动记录](R0_训练已启动与操作说明.md)为准；[原配置提案](../configs/experiment.proposal-v1.json)用于保留参数来源。本次不声称三方签署，不按训练结果倒改阈值。

流程更正：取消旧版“必须收齐三人实名与手填日期”的要求。`signoff` 只是可选备注，不作为技术冻结前置条件；用成员代号/账号和 Git 提交记录来源即可，创建时间由系统自动记录，不代填他人同意。详见 [追溯要求更正及 C 修复复验](给成员C_修复复验与协议追溯更正_v1.md)。

当前落实状态和 A 的核对回复见 [B 的同步与选样口径说明](给成员A和C_A提案核对回复与选样口径_v1.md)。下面保留参数来源；后续 FB 是否可启动以真实反馈验收为准。

## 已采用的技术配置与尚待落实的条件

| 项目 | B 的提案 | 依据/状态 |
| --- | --- | --- |
| 策略 | FB 与 RD 对照 | 首轮至少 20 张不同候选的真实有误反馈尚未验收；当前只训练 R0。缺口不以 Mock/随机补齐，不在原冻结协议下自动改 UC |
| 数据 | 已验收 `ds-r0-v1`，24/6/120 | 587 可读框；训练 430、验证 157。测试继续由 A 隔离 |
| 种子/预算 | 2026；两组各 3 轮，每轮 20 张 | 与现有协作约定一致 |
| YOLO | YOLO11n；40 epochs、960、batch 4、AdamW、lr0 0.001、AMP=false | 使用当前已实现配置，从共同初始权重训练 |
| OCR | en_PP-OCRv4_mobile_rec；30 epochs、batch 16、lr 0.0005、最长 100 字 | 与当前已实现配置一致，从共同初始权重训练 |
| 训练设备 | B：YOLO GPU 0；OCR CPU | 现有已实际验证的组合。若切换 OCR GPU，需在首次冻结前另行实测和确认 |
| 默认推理 | confidence=0.25、NMS IoU=0.7、匹配 IoU=0.5 | 0.001 仅用于 AP 的置信度下限，不作为服务默认阈值 |
| 正式部署评测 | C 机器，两个阶段均 CPU、4 线程 | Windows 11 / Ryzen 7 H 255 / Python 3.11.18 / Torch 2.6.0+cpu、torchvision 0.21.0+cpu |

OCR CPU 训练此前在旧包实测单轮约 10 分钟，30 轮是数小时量级；实际正式耗时以日志为准。设备方案应在冻结前决定，不能训练中途静默改设备再复用原协议摘要。

## 五个准入阈值的具体建议

以下数值由 B 提出，供三人修改或确认，**不是已达标的实测值，也不保证 R0 一定通过**。

| 字段 | 建议值 | 含义 |
| --- | ---: | --- |
| `yolo_map50_min` | 0.70 | 固定验证集单类 AP50 下限 |
| `ocr_line_accuracy_min` | 0.80 | 可读 GT 行裁图的严格整行准确率下限 |
| `end_to_end_accuracy_min` | 0.60 | 固定默认阈值下可读真值行的端到端正确率下限 |
| `total_amount_accuracy_min` | 0.80 | 当前验证集 6 张金额均可靠，至少 5/6 张正确才能过线 |
| `latency_p95_ms_max` | 20000 | C 答辩机 CPU 4 线程，本地完整流水线 P95 不超过 20 秒 |

20 秒是拟定的 CPU 演示响应预算，不是从联调包空检测的几十毫秒计时推出来的；300 个低置信度噪声框造成的约 90 秒 HTTP 调用也不作为正式计时基线。三人应按实际答辩目标在正式训练前确认或调整该预算，此后不根据模型成绩倒改阈值。

验证集只有 6 张，金额错一张会改变约 16.7 个百分点；报告保留分母和逐图结果，不把小样本通过解释成可靠的泛化结论。测试集仍在七模型及最终评估方案冻结后统一评估。

## 谁产生指标和计时

1. B 交正式模型、协议、验证指纹及重放命令，先生成自己的质量检查记录。
2. A 将与 B 验收一致的正式 `ds-r0-v1` 通过组内文件传输给 C，供现有 CLI 验证快照并运行固定 6 图评测；不经 Git 分发原图/标注。C 页面实际候选采集只用 pool 120 张，训练/验证图片不混入正式反馈池。测试内容不交 C。
3. C 在答辩机器上以同一包、同一协议、同一固定验证集重放 evaluate 和 benchmark；最终部署准入采用 C 这组相同运行环境的产物，B 核对后交接。C 保存 CPU 构建的独立环境锁，不冒充 B 的 cu118 训练锁。
4. Torch/ONNX 的正式对照也固定在 C 这台机器、4 线程、同一图片和计时定义下完成。B 机器的研发计时另存，不混进 C 的准入计时。

现有 CLI 的命令示例（必须先有真实 R0 和正式协议）：

```powershell
python -m receipt_b evaluate --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol artifacts/protocol.json --backend torch --device cpu --ocr-device cpu --threads 4 --out artifacts/R0/validation
python -m receipt_b benchmark --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol artifacts/protocol.json --backend torch --device cpu --ocr-device cpu --threads 4 --out artifacts/R0/validation/benchmark.json
```

ONNX 使用 `--backend onnx`，评估目录为 `artifacts/R0/validation/onnx`，计时文件放在该目录的 `benchmark.json`。evaluate 会创建输出目录且不覆盖已有结果，重复执行请保留独立运行目录，再由 B/C 确认哪组产物用于部署。

计时固定 3 次预热、6 图各运行 5 次，共 30 个测量；包括本地图像读取、摘要、解码、检测、真实检测裁图 OCR 和金额规则，不含模型加载或 HTTP。接口 HTTP 延迟可由 C 另报，不能拿来替换本地流水线字段。实际机器/环境记录与目标设备还需人工核对；当前准入函数不会仅凭一个设备名称自动证明硬件一致。

## 定稿需要落实的内容

- 是否同意本提案的 FB、设备、超参、C 机器评测及五个阈值；修改请在首次训练前一起定稿。
- 可以用成员代号/账号记录实际操作者和方案来源；`signoff` 可空或省略，不要求收集三人实名、手填日期或逐一签字，更不自动制造同意记录。
- A 提供 C 的候选/验证数据与 Label Studio 配置；C `04fcfd6` 的原始事件与幂等修复已通过 B [复验](给成员C_修复复验与协议追溯更正_v1.md)，正式 FB 前使用真实 R0/协议再次确认导出来源。

数据交接和 C 的服务工作可与 B 的 R0 训练并行，不是 R0 的额外启动条件。B 根据选定的完整实验参数冻结配置；不再额外等待实名签名表。

确认后，B 将定稿写回 `configs/experiment.json` 并提交干净代码，再运行：

```powershell
python -m receipt_b freeze --config configs/experiment.json --snapshot data/snapshots/ds-r0-v1/snapshot.json --out outputs/protocol.json
```

`receipt_b/protocol.py` 会拒绝空阈值、不符预算/数据身份或未提交修改；不会拒绝空/缺省 `signoff`，也不会补造签名。`created_at` 自动记录技术冻结时间。`protocol_sha256` 是规范化协议内容的逻辑摘要，不等同于 JSON 文件原始字节 SHA256；正式交付时两者都可记录，并将同一份协议复制到 C 的 `artifacts/protocol.json`。

正式训练和选样仍遵循 R0 → 冻结真实反馈/随机入选 ID → A 审核增量 → 后续版本的顺序。至少两版正式训练包可用于切换/回滚，模型是否过线照实保留；Torch/ONNX 不计作两次独立训练。七模型账本和最终测试在真实完成后再填。
