# 给 A：ds-rd1-v1 验收结果与修正需求

**后续状态更新：** 原启动尝试在 OCR 阶段退出，已保留失败记录并以原配置另起独立重试；详见[12 月 26 日回执与状态更新](给成员A_RD1回执确认与训练状态更新_2026-12-26.md)。下文启动时间属于原尝试历史，不代表训练一直未中断。

最新结论：**原 v1 文件完整性、冻结 ID/数据契约及 validate 均通过；A 在提交 `483d9b8` 明确确认单字符修订后，B 已建立 `ds-rd1-v1-dotfix1`，修订版 validate 和原冻结源码预检均通过，RD1 已于本机 2026-12-26 01:55:24 启动。** 第 47 项保留原先的真实失败；并非整包退回，也未新增签名或全量人工复读门槛。

## 1. 已实际通过的检查

- ZIP 大小 320,702,487 字节，SHA256 `a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151`，与交接一致。
- ZIP CRC 通过，全部 202 个文件与收到的文件夹及 B 工作副本逐一匹配，没有额外未入选真值或测试内容。
- `receipt_b validate` 退出码 **0**、状态 **`validated`**；划分 44 train / 6 val / 100 pool。
- 初始 30 张图片及标注原字节不变，所有 150 张原图字节不变；验证指纹仍为 `af77d14f4ec71145add54cfa4ee69d1471bfc382aad30e45c6134bf792c74b11`。
- 新 20 张与冻结 RD1 ID 一致；384 框=374 可读+10 不可读。训练集累计 **814 检测框 / 804 可读行**，验证集 157 可读行；100 pool 无真值。
- `parent_version=ds-r0-v1`，source revision、测试锁、初始权重和原协议身份保持一致。新 20 张金额字段均非空，A 单列的四个金额值与包中字段一致；这是字段核对，不冒充 B 已逐图独立复审全部金额。

机器结果：[验收汇总](../artifacts/RD1/acceptance.json)、[完整性明细](../artifacts/RD1/data-integrity.json)。日志与截图见 [validate 记录](../evidence/46_RD1_validate/说明.md)及[预检失败记录](../evidence/47_RD1_training_preflight/说明.md)。

## 2. 原 v1 问题与已执行的确认修订

| 项目 | 定位 |
| --- | --- |
| 样本 | `cord_train_0650` |
| line_id | `7af1e20597e3` |
| 问题 | 文字开头有 `U+00B7 MIDDLE DOT`，不在冻结的英文 OCR 字典中 |
| 预检报错 | `ValueError: OCR dictionary cannot encode all characters: cord_train_0650` |
| 全量扫描 | 全部 961 条可读行中仅这一条字典问题；超长行 0、首尾空格异常 0 |

A 的 [固定提交确认文件](https://github.com/Leejing47/receipt-feedback-loop/blob/483d9b8a6b62c750b78beb9164394f7fe6d1f4a1/docs/A_%E7%BB%99B_0650%E8%A1%8C%E7%82%B9%E5%8F%B7%E8%BD%AC%E5%86%99%E7%A1%AE%E8%AE%A4_v1.md) 明确要求该点转写为 ASCII 句点 `U+002E`，并允许 B 在训练副本执行单字符修订。B 按此处理，不将截图上的建议按钮当作决定。

B 已另建 `data/snapshots/ds-rd1-v1-dotfix1/`：父版本仍为 `ds-r0-v1`，`revision_of=ds-rd1-v1`。只修订该行一个文字字符，原图、框、可读性、金额及其余行不变；更新该标注的 SHA256、清单中对应摘要及快照版本/来源。全包仅 3 个文件变化，原 v1 的 202 个文件及 ZIP 原字节保留。无需 A 为本次重新上传全部图片。

精确原行内容、坐标和原图对照保留在受控本机文件：[兼容问题详单](../outputs/a_handoff/ds-rd1-v1/ocr-compatibility-private.json)、[原图对照页](../outputs/a_handoff/ds-rd1-v1/0650-line-review.html)。修订审计见 [ascii-dot-revision.json](../artifacts/RD1/ascii-dot-revision.json)；本次没有修改字典、模型参数、原交付 v1 或原协议。

## 3. 未全量逐字复读与计时的口径

不因本次交接再追加“高置信行全部由人工逐字重复复读”的硬前置；保留 A 所披露的“预标注+风险分层复核”来源、326 条未逐字人工复读以及 `visual_text_accuracy_certified=false` 的限制。不能把高置信度当成 100% 正确，也不能写成全量纯人工转写认证。后续若发现具体错标，另记修订版本，不覆盖原包；FB/RD 后续应采用一致的复核与记录方式。

收到的交付摘要 JSON 本身没有 `visual_text_accuracy_certified` 字段，B 已按交接文字及 A 最新 HANDOFF 明确记为 false；建议后续摘要直接带上该字段，减少歧义。这不是本轮额外开训阻塞，当前阻塞是上面的实际字典错误。

本轮真实人工耗时按未知保留 `null`；LS lead_time 合计 1468.599 秒只记为页面停留统计，不换算为人工标注分钟，也不计入真实人工效率结论。

下一轮请前瞻记录：每图 sample_id/task_id、分支/轮次、操作者代号、计时开始/结束、暂停/恢复及实际有效人工秒数；模型等待、加载/闲置时间单列。可用秒表或应用计时记录真实操作，未可靠记录仍留未知。无需补造本轮耗时或实名签名。

## 4. RD1 何时开始训练

修订后全部 961 条可读行通过原字典检查，实际生成 **44 张训练图、804 张训练 OCR 裁图、157 张验证裁图**，见 [修订版 validate 与预检记录](../evidence/49_RD1_revised_validate_and_preflight/说明.md)。

**RD1 已于本机 2026-12-26 01:55:24 实际启动，工作进程 PID 5428。** 训练继续使用共同初始权重、YOLO GPU 40 轮、OCR CPU 4 线程 30 轮、原协议与源码 `3fea6f2`，独立保存 RD1 目录。实时状态见 [RD1 status.json](../outputs/training/RD1/status.json)，启动记录见 [training-start.json](../artifacts/RD1/training-start.json)。目前是训练中，尚未宣称完成或通过准入。

## 5. 固定验证数据交 C 的安排

本次由 **B 侧组员直接转发** 已核验的原 `ds-r0-v1.zip` 给 C，使用现有组内受控文件传输（微信文件或本地/局域网拷贝），A 不用再重打包。B 已准备好 [待转发文件夹](../outputs/c_handoff/fixed-validation-ds-r0-v1/C_DATA_RECEIPT_README.md)，数据来源仍为 A。

- 文件大小 320,685,635 字节。
- SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`。
- 全部 182 个文件与 B 已验收 R0 快照匹配，不含 pool 真值或锁定测试。

C 收到后回传大小、SHA256、`receipt_b validate` 输出和固定验证指纹，再在目标机器按既有模型交接说明做 evaluate/benchmark。B 这里只是准备好文件，没有自动发送给任何组员。
