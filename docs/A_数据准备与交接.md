# A：数据准备、标注与交接记录

## 已完成的本地准备

- 源数据：CORD v2，固定提交 `7f0115a4b758a71d6473b8d085751692da2fef98`。原始 Parquet 与全量转换结果位于仓库同级的 `../datasets/cord-v2/`，不入 Git。
- 转换脚本：`scripts/convert_cord.py`。全量转换得到 800/100/100 张图片与 10,987/1,219/1,309 个文本行框；原始 Parquet 保持不变。
- 划分脚本：`scripts/prepare_a_data.py`。在原始 train 800 张里用固定种子和图片 ID 的 SHA256 排序选出 24 张训练、6 张验证、120 张候选图片。剩余 648 张暂不使用，另隔离 2 张完全重复图片。官方 validation 100 张暂不使用；官方 test 100 张列为锁定测试。
- 两组重复：`cord_train_0058`/`cord_train_0109` 和 `cord_train_0265`/`cord_train_0285`。重复组均在原始 train 内，没有发现跨官方 split 的完全重复。详见 `docs/data/split_v0.json`。
- 冷启动包位于本地 `datasets/a_v0/a_cold_start_source_v000/`，24 张训练和 6 张验证，含原始 CORD 转换的标签，共 471 个文本行和同数 OCR 裁图，约 89.6 MB。**这是待 Label Studio 人工复核的来源包，不能称为已审核训练集。**
- 仅含图片与 ID 的候选池位于本地 `datasets/a_v0/candidate_images_v000/`，120 张，约 278.2 MB。包内无原始文本行真值或总额真值。
- 已生成 Label Studio 冷启动任务文件 `datasets/a_v0/label_studio/tasks_v000.json`，30 条任务不含任何真值。标注界面配置为 `label_studio/config.xml`。
- Label Studio 1.22.0 项目 ID 为 1，已通过公开 API 导入 30 条任务；PaddleOCR 3.2.0 英文预训练模型生成 30 条预测，共 663 个文本行框并通过公开 API 导入。预标注范围为 0–84 框/图；`cord_train_0100` 为 0 框，需人工从头标注。接口核验见 `docs/evidence/A_api_import_summary.json`。**当前人工标注 0/30。**

## 下一步执行顺序

1. 真人登录 `http://127.0.0.1:8080/projects/1/data`，逐张检查模型框和文字，补漏、改框、改字后提交。尤其检查 `cord_train_0100` 的空预标注。原始 CORD 真值没有进入预测字段。
2. 单独做纯人工和预标注纠错的交叉计时，保留逐图耗时、漏标与错字原始记录。对照图不能提前向标注员展示 CORD 真值。
3. 全部 30 张提交后，运行 `.venv/Scripts/python.exe scripts/export_reviewed.py`。该脚本经公开导出 API 拉取任务，要求每张恰好一份有效人工标注，并生成**审核后**的 `datasets/a_v0/b_cold_start_v000` 数据包和 manifest，供 B 加载。版本包不可覆盖旧版。
4. 将 Label Studio 导入、预标注、纠错、导出、版本统计的截图与 JSON 证据放在 `evidence/A/`。截图露出项目名、任务 ID/数量和时间；遮盖访问令牌与个人信息。自动保存网页截图受当前浏览器安全策略阻止，需人工在电脑上截图保存。

## 本机复现命令

在仓库根目录运行：`python scripts/prepare_a_data.py` 从已转换的 CORD 数据生成数据包（只在全新目录运行，不覆盖现有版本）；`.venv/Scripts/python.exe scripts/local_label_studio.py start` 启动 Label Studio；另开终端运行 `.venv/Scripts/python.exe scripts/local_label_studio.py import` 导入任务；`.venv-ocr/Scripts/python.exe scripts/preannotate_paddleocr.py run` 生成模型预测；再运行同脚本的 `import` 子命令。`scripts/verify_a_import.py` 保存不含令牌的接口摘要。环境依赖分别见 `requirements-a-label.txt` 与 `requirements-a-ocr.txt`。原始数据和模型缓存仍在本机，未提交 Git。

## 数据边界

`docs/data/split_v0.json` 可以提交 Git，只有图片 ID 和摘要。`datasets/` 已被 `.gitignore` 忽略。B 在每轮选样前只能得到候选图片与 ID，不能得到候选原始真值。锁定测试的标签始终由 A 保管，模型、阈值和选样策略冻结后才统一评估。

报告中将本页的计划与**实际结果**分开写；没有真实标注/训练记录的项目保持“待完成”。CORD 是印尼小票，不能据此报告中文小票性能。
