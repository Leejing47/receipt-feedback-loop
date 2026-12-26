# GPU 版 R0 / RD1：训练、评估与交付结果

本机 local-gpu-v1 队列已完成。两模型均完成 YOLO 40 轮、OCR 30 轮、真实 OCR 导出、Torch/ONNX 模型包及 B 机器 CPU 4 线程完整固定验证和计时；队列退出成功。原 CPU 实验、原协议和日志保留。

| 本机时间（2026-12-26，UTC+08:00） | GPU R0 | GPU RD1 |
| --- | --- | --- |
| 开始 | 15:04:13 | 15:24:11 |
| 训练及 OCR 导出完成 | 15:09:40 | 15:33:27 |
| 全流程完成 | 15:24:09 | 15:46:49 |
| 训练及 OCR 导出耗时 | 约 5 分 27 秒 | 约 9 分 16 秒 |
| 全流程耗时 | 约 19 分 56 秒 | 约 22 分 38 秒 |

## 同协议、同固定验证集的实际结果

6 张验证小票，157 条可读真值行。Torch/ONNX 的以下质量指标一致；GT 框内文字指标不等于整票识别正确率。

| 指标 | GPU R0：24 张训练图 | GPU RD1：44 张训练图 | 事前门槛 |
| --- | --- | --- | --- |
| 检测 AP50 | 60.20% | 68.45% | ≥70% |
| GT 框内严格整行文字正确 | 148/157（94.27%） | 150/157（95.54%） | ≥80% |
| 端到端正确行 | 82/157（52.23%） | 91/157（57.96%） | ≥60% |
| 总额正确 | 3/6（50%） | 3/6（50%） | ≥80% |
| 漏框 | 54 | 45 | 诊断计数 |
| 多余/未匹配预测框 | 113 | 67 | 诊断计数 |
| Torch CPU P95 | 约 19.50 秒 | 约 15.58 秒 | C 目标机须复评 ≤20 秒 |

RD1 相比本 GPU 体系 R0：AP50 提高约 **8.25 个百分点**，端到端增加 9 条正确行、提高约 **5.73 个百分点**，GT 文字增加 2 条正确行，总额没有改善。验证集仅 6 图，此处是该固定集合的实际结果，不据此推断总体显著性。

两版均未通过 AP50、端到端和总额三项质量门槛，不作为已准入部署。上述时延是 B 机器完整本地流水线测量，C 必须在目标机器重放，不能将 B 文件冒充 C 实测。没有打开锁定测试内容。

## 可复核工件

- [完整完成摘要](../artifacts/local-gpu-v1/completion-summary.json)
- [四行验证账本](../artifacts/local-gpu-v1/validation-ledger.csv)：两个真实训练模型各有 Torch/ONNX 两行，不是四个训练模型，也不是七模型已齐全。
- [R0 的 Torch 指标](../artifacts/local-gpu-v1/R0/B-preliminary-validation/torch/metrics.json)、[RD1 的 Torch 指标](../artifacts/local-gpu-v1/RD1/B-preliminary-validation/torch/metrics.json)；同目录有 benchmark 和 B 准入检查，ONNX 结果在相邻目录。
- [原始 D 盘队列状态](D:/receipt-feedback-loop-runtime/formal-gpu-v1/queue-status.json)

## 给 C 的受控交付

[local-gpu-v1-handoff.zip](D:/receipt-feedback-loop-runtime/local-gpu-v1-handoff.zip)，42,773,959 字节，SHA256：

```text
3ce62726a50ff11cbac3ad697c40e4c060d53b9835414f0aab47e99915bfbff5
```

包内包括 `models/R0`、`models/RD1`、原 receipt_b 0.1.2 wheel、`artifacts/local-gpu-v1/` 中的新协议和全部 B 评估结果、逐文件摘要。模型目录本身保持 bundle 清单原字节。包内没有原图、逐图标注、候选真值或锁定测试内容。目前仅在 D 盘备好，未自动发送给组员或发布该 ZIP 的 GitHub Release。

新协议逻辑摘要：`35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`。这是 local-gpu-v1 的 R0/RD1，不能只凭逻辑名与旧 CPU R0 混同，也不覆盖原 b-r0-v1 发布。C 收到后核对 ZIP 和包内逐文件摘要，按实际路径加载并返回 health，再在目标环境做固定验证/计时；受控实验反馈须真实绑定新 R0 和新协议，旧事件不改哈希挪用。

## 接下来的缺口

B 继续做三张总额错误的归因和逐框/逐行错误台账，区分数据覆盖、识别与金额规则问题，不直接改冻结规则后冒充同条件提升。A 可准备原已冻结的 RD2 新 20 图，入选 ID 和顺序未变；C 需用实际 GPU R0 收集并导出正式 FB1 真实反馈，再由 B 选样、A 复核。FB1、RD2、FB2、RD3、FB3 五模型、同预算 FB/RD 对照、C 设备复评和最终锁定测试仍未完成。
