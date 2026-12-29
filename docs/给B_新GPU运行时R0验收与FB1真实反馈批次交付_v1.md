# 给 B：新 GPU 运行时 R0 验收与 FB1 真实反馈批次交付（v1）

- 日期：2026-12-26
- 发起：成员 C
- 收件：成员 B（主送）；成员 A（供后续 FB1 冻结后复核）
- 对应清单：`给成员A和C_当前待交付清单_2026-12-26.md` 中“请 C：接收新模型并准备新运行时 FB1”三项
- 交付 ZIP：`FB1_GPU_C交付_B_20261226.zip`

## 1. B 侧交付包收件与完整性核验

| 项目 | 值 |
|---|---|
| 文件 | `local-gpu-v1-handoff.zip` |
| 字节数 | `42,773,959` |
| ZIP SHA256 | `3ce62726a50ff11cbac3ad697c40e4c060d53b9835414f0aab47e99915bfbff5`（与 B 提供一致） |
| 包内清单校验 | `SHA256SUMS.txt` 全部通过，0 项不匹配 |
| 解压目录 | `artifacts/local-gpu-v1-handoff/`（本机忽略目录，不提交 Git） |
| 新协议摘要 | `35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff` |
| 协议文件 SHA256 | `fb49df85d93088e85d80f8fcd5c9f31839fb1e29008bac58dcfe75a6f326c4ad` |
| 新 R0 bundle SHA256 | `ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c` |
| 固定验证快照 | `ds-r0-v1`，`receipt_b validate` 通过：train 24 / val 6 / pool 120 |

已按 `local-gpu-v1` 独立运行时使用新模型目录和新数据命名空间；旧 CPU R0 的 `models/R0`、`service/data-experiment-r0-v1/`、8001 端口服务与旧事件记录均保留，不覆盖、不改写旧事件哈希。

## 2. 新 R0 真实加载与受控实验服务

| 项目 | 值 |
|---|---|
| 入口 | `http://127.0.0.1:8002`（本机）；`http://10.57.145.187:8002`（WLAN） |
| 数据目录 | `service/data-experiment-local-gpu-v1-r0/` |
| 模型目录 | `artifacts/local-gpu-v1-handoff/models/` |
| 运行模式 | `C_EXPERIMENT_MODE=1`，受控实验入口；不是已准入生产服务 |
| `/health` 模型字段 | `ready=true`、`model_version=R0`、`backend=torch`、`detector_device=cpu`、`ocr_device=cpu`、`cpu_threads=4`、`postprocess_version=idr-total-v1`、`artifact_purpose=formal_experiment`、`admission_status=requires_separate_validation` |
| `/health` deployment | `deployment_id=dep-35a52f3124664fa2819c43d20ba84451`；`bundle_sha256=ee521eae…6ee71c`；`threshold=0.25`；`experiment_mode=true`；`startup_error=null` |
| `/models` R0 元数据 | `dataset_version=ds-r0-v1`、`protocol_sha256=35791aa0…5da94cff`、`bundle_sha256=ee521eae…6ee71c`；Torch/ONNX 均可用 |

注：受控服务 `/health` 的 `model` 字段未单列 `protocol_sha256`，协议摘要取自已加载 bundle 的 `bundle.json` 与 `/models` 返回，已确认 bundle 摘要、协议摘要与新运行时身份一致。完整实测响应见交付包 `R0_runtime_identity.json`。

## 3. C 目标机完整固定验证、benchmark 与准入输出

执行环境：Windows 11（10.0.26200），AMD Ryzen 7 H 255，CPU 4 线程；`ds-r0-v1` 固定验证 `val=6`；3 次预热 + 6 图 × 5 次计时。输出位于交付包 `validation/{torch,onnx}/`。

| 指标 | C 目标机 Torch | C 目标机 ONNX | 准入门槛 | 判定 |
|---|---:|---:|---:|---|
| 检测 AP50 | 60.20% | 60.20% | ≥70% | 不通过 |
| GT 行文字准确率 | 94.27% | 94.27% | ≥80% | 通过 |
| 端到端行准确率 | 52.23% | 52.23% | ≥60% | 不通过 |
| 总额准确率 | 50.00%（3/6） | 50.00%（3/6） | ≥80% | 不通过 |
| 时延中位数 | 3,256.57 ms | 3,214.08 ms | — | — |
| P95 时延 | 39,190.20 ms | 40,110.19 ms | ≤20,000 ms | 不通过 |
| 模型体积 | 13,356,959 字节 | 18,657,291 字节 | — | — |
| 准入结论 | `eligible=false` | `eligible=false` | — | 不纳入生产 |

两后端 `failed_checks` 均为：`yolo_map50`、`end_to_end_accuracy`、`total_amount_accuracy`、`latency_p95_ms`。质量指标两后端一致；C 机 P95 仍约 39–40 秒，未用 B 机约 15–20 秒结果替代目标机实测。完整字段见 `validation/torch/metrics.json`、`benchmark.json`、`admission.json` 与 `validation/onnx/` 同名文件。

与旧 CPU R0 分开记账：新旧 R0 逻辑名相同，但 bundle 与协议不同。旧 CPU 验证结果保留在旧目录，不覆盖为新运行时结果。

## 4. 新运行时 R0 真实反馈批次（FB1 候选，待 B 核验与冻结）

采集方式：通过 8002 受控实验入口对新 `R0`（bundle `ee521eae…`）上传 pool 候选原图调用 `/predict`，逐张对照原图人工确认当前新模型仍存在错误后，调用 `/feedback` 提交；未复用或改写旧 CPU 事件。

| 项目 | 值 |
|---|---|
| 事件数 | 20 条 |
| 不同候选图数 | 20 张（均来自 pool，不含 train/val/test 真值） |
| 不同 `feedback_id` | 20 个 |
| 不同 `prediction_id` | 20 个 |
| 错误类型分布 | `total_amount=9`，`wrong_text=11`，`missing_box=0`，`wrong_box=0` |
| 事件时间范围 | `2026-12-26T15:01:31.291948+00:00` 至 `2026-12-26T15:01:31.923301+00:00`（北京时间 23:01:31） |
| 模型/协议 | `model_version=R0`、`backend=torch`、`confidence_threshold=0.25`、`protocol_sha256=35791aa0…5da94cff`、`bundle_sha256=ee521eae…6ee71c` |
| 事件 JSONL | `R0_official_events.jsonl`，20,268 字节，SHA256 `a571b8bd373aa86a4e6d21e35bf6213bbf5aee546b8e579b5557fd26a81fae6e` |
| 预测快照 JSONL | `R0_official_predictions.jsonl`，106,018 字节，SHA256 `d38bf7033617d035a484d85f51ef76e92a96ec27237566ec3b75a8501317eacf` |
| 图片摘要映射 | `R0_image_digest_map.jsonl`，20 行，SHA256 `5471fa3afd15639532e3ad730d9d705830be1bbe43a661dd1d554c522ea90456` |
| 一致性核对 | 20 条事件与 20 条预测按 `prediction_id` 一一匹配；事件 `image_sha256` 与 pool 原图重算哈希、预测 payload 一致；所有事件 `correct=false`、`review_status=pending` |

本批 20 张样本与人工修正值：

| # | sample_id | error_type | corrected_text |
|---:|---|---|---|
| 1 | cord_train_0015 | wrong_text | `SVC CHG 6%` |
| 2 | cord_train_0012 | total_amount | `96000` |
| 3 | cord_train_0017 | total_amount | `24500` |
| 4 | cord_train_0030 | total_amount | `9000` |
| 5 | cord_train_0037 | total_amount | `13500` |
| 6 | cord_train_0058 | wrong_text | `Change:` |
| 7 | cord_train_0059 | total_amount | `25000` |
| 8 | cord_train_0069 | wrong_text | `1 CHOCO DONUT PRETZEL` |
| 9 | cord_train_0070 | wrong_text | `1 PIRATES TREASURE` |
| 10 | cord_train_0074 | wrong_text | `2 APPLE CREAMCHEESE PASTRY` |
| 11 | cord_train_0080 | wrong_text | `Jumlah Item` |
| 12 | cord_train_0114 | wrong_text | `Silky Cotton Candy` |
| 13 | cord_train_0120 | wrong_text | `1 SAM DA SOO MINERAL WATER` |
| 14 | cord_train_0157 | wrong_text | `2X S-Matcha Macchiato @25,000` |
| 15 | cord_train_0182 | total_amount | `22500` |
| 16 | cord_train_0183 | total_amount | `15000` |
| 17 | cord_train_0195 | wrong_text | `1 CRISPY APPLE RAISIN PASTR` |
| 18 | cord_train_0205 | total_amount | `45000` |
| 19 | cord_train_0214 | total_amount | `58000` |
| 20 | cord_train_0244 | wrong_text | `BASO TAHU BIHUN` |

说明：`cord_train_0012` 在本批为**新模型重新预测、重新人工核对、重新提交**的新 `prediction_id` 与新 `feedback_id`，与旧 CPU 样例不是同一条事件；如果 B 复核后认为样例不占正式额度，本批仍可按实际核验结果决定是否补充，不将未冻结批次写成已冻结 FB1。金额类 `corrected_text` 均为 ASCII 数字、最多两位小数且无千分位/货币符号；文字类保留原图文本。

## 5. 交付文件清单与处理边界

`FB1_GPU_C交付_B_20261226.zip` 内含：

- `R0_official_events.jsonl`（20 行原始反馈事件）
- `R0_official_predictions.jsonl`（20 行完整预测快照，含所有检测框、文字、置信度、总额与模型/协议摘要）
- `R0_image_digest_map.jsonl`（20 行图片摘要映射：sample_id、pool 原图相对路径、image_sha256、尺寸、prediction_id、feedback_id、error_type、corrected_text）
- `R0_runtime_identity.json`（8002 `/health`、`/models`、R0 bundle/protocol 摘要）
- `batch_summary.json`（批次统计与文件哈希）
- `validation/torch/{metrics,benchmark,admission}.json`
- `validation/onnx/{metrics,benchmark,admission}.json`
- `SHA256SUMS.txt`（交付包内文件校验清单）
- 本说明文档副本

边界：

- 原始事件和预测 JSONL 仅在本地忽略目录与私有交付包，不提交 Git；仓库仅保留本统计与核对说明。
- 请 B 先核验原始事件字段、图片哈希、去重、错误类型和选样，并冻结 FB1 ID；再由 A 按冻结名单复核真值、导入/导出与截图，不由 C 直推 A 的 Label Studio 或传递 Token。
- 本批为 FB1 候选输入，尚未经 B 冻结或验收；`review_status=pending`。旧 CPU 批次的 20 条事件/预测继续保留为旧实验材料，不等同于本批。

## 6. 请 B 处理

1. 核对本 ZIP、`SHA256SUMS.txt` 与三条 JSONL 的哈希、行数及 `prediction_id` 一一匹配关系。
2. 按 B 侧核验流程检查真实错误事件、去重与选样，冻结新运行时 FB1 的 20 个 ID。
3. 冻结后将 FB1 名单与真值复核任务交给 A；由 A 按名单从 pool 原图导入 Label Studio 并完成复核、导出及截图。
4. 将 FB1 增量快照交 B 进入下一步训练；C 侧保留 8002 受控实验入口与旧 8001、8000 服务记录。