# A 锁定测试集交付说明 v1（给 B 的统一最终测试快照，2026-12-28）

A 陈泳锟，面向 B 的七模型完成回执《给成员A_七模型完成与锁定测试集交付需求_20261228.md》（4,251 字节，SHA256 `dbf2d781e15d85df0a6d8a856d19d729a89bf747e5c7c184be7c36c389ac4f51`，与 B 分支提交 `289333a` 的 `docs/` 原件逐字节一致；本地忽略归档 `data/handoffs/received_from_B/FB3_complete_20261228/`）。

## 1. 交付状态与边界

- B 已完成七模型训练与 B 机固定验证，并冻结最终测试锁、同预算评估计划与七模型 bundle；A 仅按原锁交付，不修改模型、阈值、标签或协议。
- A 已按原锁生成独立 test 交付包：`data/snapshots/locked-test-v1.zip`，**207,565,370 字节**，SHA256 `175f1f3f8037c3c6265bd20e5845a512d0bc610449425ed750fb344def067ab8`。
- **待用户经组内受控渠道保存至 B 的 D 盘后通知 B**；ZIP 不入 Git，测试内容不交 C，不用于训练、调参或模型选择。
- 最终测试尚未执行，本说明不宣称最终测试结果、准入结论或任何模型最优。

## 2. 七模型与最终锁对齐

- 七模型训练及 B 机固定验证完成：R0、RD1、RD2、FB1、RD3、FB2、FB3（各模型 bundle 摘要见 `docs/evidence/A_locked_test_delivery_v1.json`；FB3 bundle SHA256 `631a6f8eacb733d03da407fa6a4537946e027f040e77f85275795edb6070e13c`）。
- B 的 `final-test-lock.json` 文件 SHA256 `13b2f838ff14e0870218c47c541bc00db78629fc91d8c56f4bd016c8f439f3a2`，其中锁逻辑摘要 `d9cc8234…d697d` 已按 B 摘要规则重算一致；`final-evaluation-plan.json` SHA256 `33acae7c…f660`；协议与阈值摘要 `35791aa0…4cff` 不变。
- B 最终锁中的 `locked_test_sha256` 为 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`，与 A 原锁及交付包内 `samples.jsonl` 原始字节 SHA256 完全一致。

## 3. 交付包内容与计数

ZIP 顶层为快照文件（共 **202** 个文件，CRC 与解压后逐文件字节均自检一致）：

| 条目 | 数量 | 说明 |
| --- | --- | --- |
| `snapshot.json` | 1 | `receipt-dataset-v1`，`dataset_version=locked-test-v1`，`parent_version=null`，`source_revision=7f0115a4…fef98`，`label_schema_version=text_line-v1`；文件 SHA256 `5d1117b1…9101` |
| `samples.jsonl` | 1 | **41,900 字节**，SHA256 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`；100 条全部 `usage=test`、`original_split=test` |
| `images/` | 100 | 100 张原测试图 PNG，沿用冻结快照原字节 |
| `annotations/` | 100 | 对应 100 份已审核逐图标注 JSON，沿用冻结快照原字节；每图含 `lines`（`line_id`、`bbox`、`legible`、`text`）与 `total_amount` |

- 检出框合计 **1326** 个 = **1325 可读** + **1 自然不可读**（不可读行保框、`text` 为空、不进入 OCR 分母）。
- 金额真值：**94 图有效非空**，**6 图原缺保持显式 `null`**；不删图、不换图、不填 0；金额指标按实际有效分母 94 报告，并保留 6 图 `null` 说明。
- 文本均为 ASCII、最长 73 字符；无重复图像内容（100 个图像 SHA256 互异），与最新七模型训练快照 `ds-fb3-v1` 的 150 张图像内容交集为 **0**。
- A 的本地私有审计文件 `A_PRIVATE_LOCK_AUDIT.json`（SHA256 `cdaa20fd…2926`）保留在 A 工作区，不放入交 B 的 ZIP。

## 4. 校验结果

- 原锁与源数据：`samples.jsonl` 原始字节未变；100 条 `sample_id=cord_test_0000…cord_test_0099` 顺序与身份不变；图像/标注逐文件摘要与 `samples.jsonl` 一致；源修订、`text_line-v1` 与锁摘要不变。
- 打包自检：ZIP 成员数 202，CRC 通过，全部成员字节与冻结目录一致，包内 `samples.jsonl` SHA256 与 B 最终锁一致。
- 用 B 的 `receipt_b` 校验器对 ZIP 解压目录执行 `validate_snapshot(..., allow_test=True)`：**通过**，返回 `locked-test-v1`、100 条、全部 `usage=test`、samples SHA256 `b76ccb8c…1d5c27`。
- 可复核证据：`docs/evidence/A_locked_test_delivery_v1.json`；说明：`docs/A_锁定测试集交付说明_v1.md`。

## 5. 交接与后续

- A 将 ZIP 交用户，请用户通过组内受控传输保存至 B 的 D 盘后通知 B；B 解压并核验 ZIP 大小/SHA256、202 文件、CRC、`snapshot.json`、`samples.jsonl` 与逐图标注后，按已冻结的七模型与评估计划执行统一最终测试。
- A 不在测试集上做任何调参、纠错或模型重选；测试错误与结果由 B 按协议记录，最终测试、C 目标机 FB3 复评与正式准入结果待 B/C 回传后再回填报告与答题纸。
