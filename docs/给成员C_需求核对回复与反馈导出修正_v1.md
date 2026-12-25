# 给成员 C：需求核对回复与反馈导出修正 v1

日期：2026-12-25。B 已读取你的需求文档，并只读核对远端 `feat/c-feedback-api` 的提交 `6ed5b16d1b4c85d8b7dfe4ddfe974028a14c2b20`，没有切换、合并或修改 C 分支。

后续状态：C `04fcfd6` 已修复下述两项问题并通过 B [独立复验](给成员C_修复复验与协议追溯更正_v1.md)。下文保留首次诊断依据，不代表 C 当前仍未修复。协议也已取消实名/三方日期签名硬限制。

## 可直接转发的回复

C 的服务已真实接入 B 联调包，现有加载、预热、原子切换、开发用途隔离等工作可继续沿用。B 仍需完成正式协议、R0 与后续训练，以及真实账本和最终测试；这些不能由联调包替代。

确认接受 C 已实测的 `torch==2.6.0+cpu`、`torchvision==0.21.0+cpu`，用于 Windows 11 / Python 3.11.18 / CPU 4 线程的部署。无需为了 CPU 推理强装 B 的 cu118 构建；请保留 C 独立环境锁。训练环境锁和部署环境锁分别记录，不能把二者写成同一环境。

正式部署计时建议由 **C 在答辩机器上生成**，B 提供模型、冻结协议、验证输入和重放命令并核对回传结果；质量指标也在 C 同环境重放确认。B 机器结果另作研发记录，不替代 C 机器的正式准入计时。具体五阈值及设备口径已写成 [冻结提案](给成员A和C_正式协议冻结提案_v1.md)，尚待三人确认。

**反馈字段名称基本兼容，但当前队列导出不能直接视为完整的原始事件契约。** 已用独立 SQLite 与合成样例复现下面两个问题，请在正式反馈采集前修复；不需要重做服务骨架。

C 的反馈修复与 B 的 R0 训练可以并行。正式 R0 在三人协议确认后即可启动，不以这些反馈修复为额外前置；首轮正式 FB 导出/选样前再完成修复和端点复验。

## 必须修复 1：合并请求的幂等键没有完整保存

代码位置：C `service/storage.py` 的 `Storage.insert_feedback`。

当前只在 `feedback` 表中按 `idempotency_key` 查重。第二个独立请求被合并进第一条问题时，没有将第二个请求的 key 写入该表。于是第二个请求重试时查不到，继续增加 `report_count`。

合成复现：同图、同错误、同版本、相同修正文字，依次提交 key1、key2、key2。

| 项目 | 正确结果 | 当前 6ed5b16 实测 |
| --- | ---: | ---: |
| 独立报告 `report_count` | 2 | 3 |
| 重试 `duplicate_count` | 1 | 0 |
| 第三次请求标记 | duplicate | merged |

首次原始 key1 的重试能正确去重，问题发生在已合并请求的 key2。仅为冲突文字保存 `feedback_conflicts` 也不足以记录全部请求，并且当前重试查重没有查询该表。

## 必须修复 2：导出聚合行会改变 FB 的正式选样

代码位置：C `service/app.py` 的 `/feedback/export`，当前从 `storage.queue()` 取数，一条合并问题输出一行，而不是每个独立原始事件一行。

B 当前约定并已实现的排序规则是：错误严重性 → 独立事件数 → 最早时间 → sample_id。它按去重后的原始 `feedback_id/idempotency_key` 计数，**不会将 `report_count` 或 `duplicate_count` 当作独立事件展开**。

合成复现使用 21 张候选、22 个独立反馈，其中最后一张有 2 个同类反馈：

- 原始事件导出：该图按独立事件数排第一，进入 20 张预算。
- 当前队列导出：该图合为 1 行，B 只能数到 1 个事件，最终没有入选。

所以现有额外字段能被 B 读取，并不意味着聚合语义与原始事件语义等价。不能用重复生成 ID、复制同一行或将 `report_count` 展开来补丢失的历史原始事件。

## 建议 C 的修复结构

1. 保存追加式原始事件日志/表，原始事件有稳定唯一 ID，所有请求的 `idempotency_key` 在该层统一查重，包括后来合并的请求与冲突修正。
2. 新的独立逻辑反馈先入原始事件表，再关联到队列问题行；UI 队列继续合并，`report_count` 只在新增独立事件时增加。重试返回同一原始事件，仅增加重试统计。
3. `/feedback/export` 从原始事件表导出 `correct=false`，按指定 model_version/协议过滤。导出的 `feedback_id` 应唯一标识原始逻辑事件，可另加 `queue_feedback_id` 指向 UI 聚合问题。
4. 不同修正文字分别保留其原始事件；没有修正文字、或修正文字相同的多个独立请求也不能丢弃。
5. 既有 `feedback_conflicts` 与队列可保留。若历史聚合记录没有原始请求依据，标为开发历史记录，不自行造出原始事件用于正式实验。

现有必需字段不改名：`feedback_id,prediction_id,idempotency_key,sample_id,model_version,image_sha256,protocol_sha256,error_type,created_at`。请继续保留 `deployment_id,corrected_text` 和其他审核元信息；建议再导出已有预测中的 `bundle_sha256,backend,confidence_threshold` 便于复核。无需新增实名或联系方式，参与者代号如有可匿名保存。

四个错误类型不变；正确反馈默认不导出；联调包/Mock 的空协议反馈不进入正式 FB；反馈内容仍经 A 复核才转为训练真值。首轮必须是协议池内至少 20 张不同候选，重复计票不能补足图片预算。

## 修复后请回传的检查

- key1、key2、key2：2 个原始事件、1 条队列问题、report_count=2、一次重试。
- 同一问题、不同修正：原始事件分别存在，冲突可追溯。
- 21 图/22 事件导出为 22 个原始事件，B 能将有 2 次独立反馈的图排在前面。
- 正确反馈、旧版本、无正式协议和已入选候选不混入本轮正式 FB。

请回传修复后的 commit 和合成导出样例。真实用户反馈继续通过受控文件传输，不直接提交到 Git。

## 正式模型路径和准入

正式名称计划为 `R0,FB1,FB2,FB3,RD1,RD2,RD3`。若三人在首次冻结前改为 UC，则 FB 前缀统一改为 UC，不能训练后再改名。

```text
models/R0/bundle.json
models/R0/detector.pt
models/R0/detector.onnx                       # 实际导出后才提供
models/R0/ocr/...
artifacts/protocol.json
artifacts/R0/validation/metrics.json          # torch 默认路径
artifacts/R0/validation/benchmark.json        # C 机器 torch 计时
artifacts/R0/validation/onnx/metrics.json
artifacts/R0/validation/onnx/benchmark.json
```

ONNX 切换请求的相对路径为 `R0/validation/onnx/metrics.json` 和 `R0/validation/onnx/benchmark.json`，协议为 `protocol.json`；这些值相对 C 的 `artifacts_root`，不要再加一层 `artifacts/`。后续版本替换 R0 目录名即可。

正式模型不一定自动过线：B 会交付真实准入结果；未过线就保留拒绝记录，不按成绩反向降低已冻结阈值。至少两版正式训练包用于版本切换演示；同版 Torch/ONNX 只能辅助验证后端，不能冒充两版训练结果。七模型、账本、对照和最终测试仍按真实完成顺序交付。

## 证据及本次范围

- [C 存储代码及队列导出的合成复现](../evidence/28_c_feedback_contract_review/说明.md)：退出码 2 表示发现上述契约问题。
- [B 字段与原始事件语义回归](../evidence/29_c_feedback_schema_regression/说明.md)：检查额外字段可读、原始事件计数、重试去重及无协议反馈拒绝。
- [复现 JSON](../outputs/c_handoff/c-contract-review-6ed5-v1/contract-review.json)。

本次未收集真实反馈、未读取测试真值、未生成正式协议、未开始正式训练，也没有将 C 报告的 6 项服务测试冒充 B 本次运行结果。当前复现针对固定的 queue 导出实现；改为事件日志后应重新跑实际导出端点验收。
