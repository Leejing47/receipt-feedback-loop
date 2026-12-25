# 给 A：RD1 冻结入选与增量标注需求 v1

R0 双模型已完成训练和 B 机器固定验证。现从冻结的 120 张 pool 中，用原冻结源码和 Python `random.Random(2027).sample(sorted(pool_ids), 20)` 实际冻结 RD1。这是随机对照组第一轮的正式入选清单，不代表已标注或已训练 RD1。不依赖 FB 反馈是否收齐。

原始选样 JSON：[artifacts/selections/RD1.json](../artifacts/selections/RD1.json)。

- 入选文件字节 SHA256：`a61c288f11c275f34f23e75b1a257f54fb2e61d13e08eeeb5ea0a71435aa4030`。
- 协议逻辑摘要：`27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`。
- 实际调用的选样源码：`3fea6f2b2d9912393592a85dad5944c77d6b8d25`。
- 自身分支历史为空；不按 FB 入选、错误分数、标签或验证成绩排除候选图。

| 序号 | sample_id |
| --- | --- |
| 1 | `cord_train_0080` |
| 2 | `cord_train_0794` |
| 3 | `cord_train_0416` |
| 4 | `cord_train_0070` |
| 5 | `cord_train_0012` |
| 6 | `cord_train_0544` |
| 7 | `cord_train_0272` |
| 8 | `cord_train_0650` |
| 9 | `cord_train_0337` |
| 10 | `cord_train_0540` |
| 11 | `cord_train_0779` |
| 12 | `cord_train_0661` |
| 13 | `cord_train_0156` |
| 14 | `cord_train_0295` |
| 15 | `cord_train_0514` |
| 16 | `cord_train_0147` |
| 17 | `cord_train_0244` |
| 18 | `cord_train_0247` |
| 19 | `cord_train_0555` |
| 20 | `cord_train_0535` |

## 请 A 交付

A 可从 [R0 模型预发布](https://github.com/Leejing47/receipt-feedback-loop/releases/tag/b-r0-v1) 获取同一版 `models/R0/detector.pt` 用于预标注：YOLO 单类 `class_id=0`、标签 `text_line`，推理尺寸 960、默认置信度 0.25，框为原图像素 `xyxy`。如使用 Label Studio，沿用现有坐标转换；预标注需人工逐框复核和补漏，不直接视作真值。

1. 只对上述 20 张做 `text_line-v1` 人工复核标注：人工不可逆打码块不算 text_line；自然不可读文字保框并设 `legible=false`，可读行审核文字；总额独立复核，无可靠真值保留 null 并说明。
2. 生成独立 RD1 增量快照（建议版本 `ds-rd1-v1`）：44 train（原 24 + 入选 20） / 6 val / 100 无真值 pool。初始 24 图标注、6 张验证的图和标注保持原字节；所有图的身份、group/source/original_split 不变；存留的 100 张 pool 不带真值。
3. 快照保留同一来源 revision 和锁定测试摘要，`parent_version=ds-r0-v1`；附 `snapshot.json`、`samples.jsonl`、逐图标注及完整文件摘要，打包后给 ZIP SHA256。请另附新增可读/不可读行数、可靠金额张数及实际人工标注耗时；未记录的耗时可保留未知，不倒填估算当实测。
4. 通过组内受控渠道交 B，原图和标注不进 Git。B 将运行 `receipt_b validate` 及绑定 RD1 选样历史的训练预检，通过后再开训。

跨 FB/RD 允许同图入选，但各分支只接收自身已冻结 ID 的标注，并各自计算 20 张预算。未冻结 FB1 前不把 RD1 标注整包当作 FB1 训练数据；C 的真实反馈采集不使用 RD1 标签或根据这份随机名单挑选错误图。锁定测试内容仍暂不发送。
