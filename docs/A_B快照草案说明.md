# A → B：`ds-r0` 快照草案

当前本机目录是 `data/snapshots/ds-r0-draft-v1/`，**不是最终 `ds-r0`，暂不能运行 B 的 `receipt_b validate`**。生成命令依次为 `python scripts/revise_a_pool_v1.py`、`python scripts/build_b_snapshot_draft.py`、`python scripts/audit_b_near_duplicates.py`。脚本拒绝覆盖已生成的版本，重跑须使用新的版本目录。

草案包括 `samples.jsonl`、`images/` 150 张、`annotations/` 30 份，以及 `DRAFT_STATUS.json`。数量为 train 24、val 6、pool 120。训练/验证标注仅来自 Label Studio 人工提交结果，每条有 `line_id`、原图像素 `bbox`、`text`、`legible: true`；候选池只有图片和身份、路径、图片 SHA256，没有标注或金额真值。清单 SHA256 为 `8c18f781a9e4974a256928498a9ae361cdba41699c75ce6bb2292b7f3127058e`。已核对 150 张图片和 30 份标注摘要全部匹配。

近重复审查见 `docs/data/near_duplicate_review_v1.json`。v0 候选中的 `cord_train_0764` 与 `cord_train_0595` 几乎同图，v1 保留后者，以 parked train 的 `cord_train_0058` 替换前者；冷启动 30 张、验证分配和锁定测试不变。原始 v0 不覆盖。

## 等 B 确认后补齐

1. `total_amount` 的语义来源、人工复核及无法判定时的写法。草案标注中暂未写此字段，不能把缺失当作 `null` 或 `0`。
2. 不可读文本行：A 人工复核时删除了无法可靠转录的框；B 提案要求保留框并设 `legible:false`。这会改变标注口径，须先由 A/B/C 冻结，再决定是否重审 30 张。
3. 最终锁定测试 `samples.jsonl` 的原始字节 SHA256。若要先提供摘要，必须先确定测试标注是否人工复核以及最终路径、顺序和换行；当前没有提供占位哈希。
4. B 的单张样本验收及 `receipt_b validate`。B 的代码尚未出现在当前仓库分支；获得最终契约后才写 `snapshot.json`、命名为 `ds-r0` 并交付完整快照。

**当前已有的 YOLO/OCR 压缩包 `b_cold_start_v000.zip` 是另一种训练格式，不可当作 B 提案的 `ds-r0`。**
