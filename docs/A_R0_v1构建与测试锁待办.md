# A 的 R0 v1 数据构建状态

2026-12-24，A 从 Label Studio 项目 2 的公开导出 API 保存 30 张已提交任务到本地忽略目录 `data/audits/a_review_project_v1_export.json`。金额复核记录在本地 `data/audits/a_amount_review_blind_v1.csv`。这些文件包含数据内容，不进入 Git。

运行 `scripts/build_a_r0_v1.py` 后生成本地 `data/snapshots/ds-r0-v1-pending-test-lock/`：24 张 train、6 张 val、120 张无真值 pool。train 有 430 框，val 有 157 框，共 587 框；本轮复核中所有保留框均标为可读，不可读框为 0。输出为**候选快照**，缺少 `snapshot.json` 和最终测试锁摘要，不能交给 B 作为正式 `ds-r0-v1`。

## 冻结测试集前的口径问题

在同一批 30 张冷启动图上，原始 CORD `valid_line` 转换给出 471 行，Label Studio 最终人工复核给出 587 行；26 张人工框数更多，1 张更少，3 张相同。这说明原始 CORD `valid_line` 与当前训练标注的覆盖粒度存在系统差异。原始 100 张 test 的同一转换目前有 1309 行，若直接锁定，不能确信测试框覆盖范围与训练标注口径一致。冻结前需要对原始 test 文本行做独立口径复核，或由 A/B 明确采用原始 CORD 口径及其误检评估限制，并固定评估方案。选择必须发生在看模型测试结果之前。

原始 test 的 100 条来源记录中有 5 条没有 `total_price` 字段；须依据原图独立补充金额或明确置 `null`，不能把缺失当零。测试图和标签在模型及评估方案冻结前只由 A 保管；向 B 先给最终 `samples.jsonl` 摘要。

## 复现命令

```powershell
& .\.venv\Scripts\python.exe scripts/build_a_r0_v1.py
```

脚本拒绝覆盖已有候选快照。重建时先将旧候选快照归档为新路径并核对摘要，再运行；不得覆盖已经冻结或交付的正式版本。
