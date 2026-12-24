# A 组 R0 与测试锁证据摘要

来源：CORD v2，revision `7f0115a4b758a71d6473b8d085751692da2fef98`。行级口径：`text_line-v1`。Label Studio 为外部服务，任务导入、预标注、提交和导出均通过公开 REST API。

| 项目 | 结果 |
| --- | ---: |
| R0 train / val / pool | 24 / 6 / 120 图 |
| R0 train 检测框 / 可读行 / 自然不可读行 | 430 / 430 / 0 |
| R0 val 检测框 / 可读行 / 自然不可读行 | 157 / 157 / 0 |
| R0 OCR 裁图 | 587 张 |
| 锁定测试图 | 100 张 |
| 测试检测框 / 可读行 / 自然不可读行 | 1326 / 1325 / 1 |
| 测试金额有效 / 未知 | 94 / 6 图 |

- 正式 R0 ZIP SHA256：`541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`。
- 正式 R0 `samples.jsonl` SHA256：`9b15651befb3917073b53d409e1e6502f3a587180e309e495bdb9852876eb532`。
- 最终测试 `samples.jsonl` SHA256：`b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`。
- 生成脚本：`scripts/build_a_r0_v1.py`、`scripts/submit_a_test_review_decisions.py`、`scripts/audit_a_test_review_export.py`、`scripts/freeze_a_locked_test_v1.py`、`scripts/release_a_r0_v1.py`。
- 校验：100 个测试任务均有一份提交标注；逐框完整性、边界、重复框、非 ASCII 字符和超过 100 字符的行检查通过；ZIP 182 个条目完整性检查通过。测试金额对照图片中的最终 Total，无法可靠确认者保留图片并记录 `null`。

实验报告应将上述复核写为 **AI 辅助逐图检查，A 对歧义样本确认**。旧版 597 行与正式 R0 587 个可读框分别记录，不能混算。测试真值不随模型分数调整。

已保存的 A 界面证据：`evidence/A/09_三十张全部完成.png`、`11_第二轮三十张复核完成.jpg`、`12_测试集预标注导入100张.jpg`、`13_锁定测试集100张复核完成.png`。最后一张由 A 提供，显示项目标题、底栏 `Tasks: 100/100` 和 `Submitted annotations: 100`，不显示逐图测试标签或金额。
