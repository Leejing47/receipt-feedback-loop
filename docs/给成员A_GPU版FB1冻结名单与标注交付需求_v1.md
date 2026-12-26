# 给 A：GPU 版 FB1 名单已冻结，请复核并交数据包

C 的新 GPU R0 原始批次已由 B 实际验收，并在读取 A 最终标注前冻结 FB1。此后可按本名单进入 A 的复核、导入、提交和导出，不再等待 C 重做这 20 条。

## 身份与输入

- 运行时：local-gpu-v1；前序模型 R0。
- 协议摘要：`35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`。
- R0 bundle：`ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c`。
- [正式 FB1.json](../artifacts/local-gpu-v1/selections/FB1.json)，文件 SHA256：`5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05`。
- 原始反馈、完整预测快照、图片映射与上述清单已备在 `D:\receipt-feedback-loop-runtime\a-handoff\FB1-local-gpu-v1`，由用户沿用组内受控渠道转发；原始 JSONL 不进 Git。A 使用自身同 SHA256 的 pool 原图即可，无需重传整池图片。

B 已核对 12 个文件摘要、20 个独立事件/幂等键/预测 ID、20 张原始 pool 图摘要及尺寸、保存预测和金额规则的一致性。批次包含金额错误 9 张、文字错误 11 张。按冻结源码的错误优先级、独立事件数、首次提交时间和 ID 排序；每图当前均 1 条独立事件。C 的修正文本仍是反馈候选，最终框、文字和总额由 A 对照原图确认，不直接把反馈文本作为训练真值。

## 冻结顺序

| # | sample_id | 反馈类型 |
| --- | --- | --- |
| 1 | `cord_train_0012` | total_amount |
| 2 | `cord_train_0017` | total_amount |
| 3 | `cord_train_0030` | total_amount |
| 4 | `cord_train_0037` | total_amount |
| 5 | `cord_train_0059` | total_amount |
| 6 | `cord_train_0182` | total_amount |
| 7 | `cord_train_0183` | total_amount |
| 8 | `cord_train_0205` | total_amount |
| 9 | `cord_train_0214` | total_amount |
| 10 | `cord_train_0058` | wrong_text |
| 11 | `cord_train_0069` | wrong_text |
| 12 | `cord_train_0070` | wrong_text |
| 13 | `cord_train_0074` | wrong_text |
| 14 | `cord_train_0080` | wrong_text |
| 15 | `cord_train_0114` | wrong_text |
| 16 | `cord_train_0120` | wrong_text |
| 17 | `cord_train_0157` | wrong_text |
| 18 | `cord_train_0195` | wrong_text |
| 19 | `cord_train_0244` | wrong_text |
| 20 | `cord_train_0015` | wrong_text |

其中 0012、0070、0080、0244 与 RD1 重叠，跨分支重叠符合原协议。可对已有标注复用并复核反馈位置，实际操作耗时如实记录；FB 分支仍按 20 个入选图预算计数。不要并入 RD1/RD2 的其他未入选标签。

## 请交付 ds-fb1-v1

1. 独立快照：**44 train（初始 24 + 本名单 20）/ 6 val / 100 无真值 pool**；`parent_version=ds-r0-v1`，不是 RD1 的父链。保留同一 source_revision、text_line-v1 和 locked_test_sha256。
2. 初始 24 图及其标注、6 张固定验证均保持原字节；所有原图身份保持。仅本 FB 名单新增真值，剩余 100 张 pool 无真值，不加入测试内容。
3. 按 text_line-v1 逐框复核、补漏、审核可读文字；人工不可逆打码块不标，自然不可读行保框并设 legible=false。总额独立核对，不能可靠确认时保留 null 并说明，不用小计或付款替代。
4. 保留 prediction_id、feedback_id 与 Label Studio task_id 的对应关系，受控文件导出后由 A 本机导入项目 4；不共享 Token，不依赖跨机 LS API。
5. 交 ZIP、字节数、SHA256、快照/清单、逐图标注和交付摘要；列出新框数、可读/不可读数、金额可靠张数及实际复核范围。人工耗时按已确认模板前瞻记录，未知仍留空。20 条服务器提交只跨 0.631353 秒，这不是人工标注耗时，不据此推算效率。

B 收包后核对摘要，执行 receipt_b validate 和冻结源码训练预检，通过即在本机 GPU 开始 FB1。无需额外实名签名或重复技术确认。RD2 可并行准备；FB1/RD2 哪个合规包先完成就先交，不必等两包齐全。
