# 给 B：FB2 目标机复评与 FB3 真实反馈批次交付（v1）

## 1. 交付结论

- FB3 真实反馈候选批次已完成采集：20 条真实错误事件、20 条完整预测快照、20 张不同允许池图片，全部来自 `FB3_eligible_pool.json` 的 80 张允许图。
- 所有事件均由 C 目标机受控服务以真实加载的 FB2 模型产生，`model_version=FB2`、`backend=torch`、`confidence_threshold=0.25`、`postprocess_version=idr-total-v1`。
- 本批次为 **FB3 候选批次，等待 B 验收与冻结**；在 B 冻结 20 张名单并交 A 生成 `ds-fb3-v1` 前，不称为正式 FB3 数据集，也不代表 FB3 模型已训练。
- FB2 在 C 目标机的 Torch/ONNX 复评均完成；两者 `eligible=false`，失败检查项均为 `total_amount_accuracy` 和 `latency_p95_ms`。

## 2. 运行时与身份核对

| 项目 | 值 |
|---|---|
| C 代码 commit | `36d00b6be1c5f02accbb580d115e8a5a36eceb08` |
| C 分支 | `feat/c-feedback-api` |
| 受控服务地址 | `http://127.0.0.1:8003`（WLAN `http://10.57.145.187:8003`） |
| 数据目录 | `service/data-experiment-local-gpu-v1-fb2` |
| 模型目录 | `artifacts/fb2-handoff/models` |
| FB2 模型包 | `FB2-local-gpu-v1-handoff.zip`，21,364,497 字节，SHA256 `112be35e30d45322428f806dd4d2396155313f2d80c79b681334b331e519645c` |
| FB2 bundle SHA256 | `9dcd08dc1975231dbc9f998aac081cc35dcfd620e0f2c6bd77e68283fae7ede3` |
| 协议逻辑摘要 | `35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff` |
| 当前 deployment_id | `dep-0894a56956514fddb64228d034e86448` |
| `/health` | `ready=true`、`model_version=FB2`、`backend=torch`、detector/ocr=`cpu`、`cpu_threads=4`、`postprocess_version=idr-total-v1`、`artifact_purpose=formal_experiment`、`admission_status=requires_separate_validation`、`experiment_mode=true`、`startup_error=null` |
| 模型包校验 | 解压后包内 `SHA256SUMS.txt` 全部通过，0 项不匹配 |
| 80 张允许池校验 | `sample_id` 无重复；80 张原图全部存在且实际 SHA256 与 JSON 一致，0 bad |

## 3. C 目标机 FB2 固定验证复评

验证集为 `ds-r0-v1` 的 6 张验证图（157 个 GT 文本框）；指标使用与 B 相同的 `receipt_b evaluate`、`benchmark`、`gate` 流程，但由 C 目标机重新实测，未复用 B 的机器计时。

| 指标 | Torch | ONNX |
|---|---:|---:|
| YOLO AP50 | 0.7043005012（70.43%） | 0.7043005012（70.43%） |
| OCR 行准确率 | 0.9299363057（92.99%） | 0.9299363057（92.99%） |
| OCR CER | 0.0123318386 | 0.0123318386 |
| 端到端准确率 | 0.6624203822（66.24%） | 0.6624203822（66.24%） |
| 端到端 F1 | 0.6500 | 0.6500 |
| 总额准确率 | 0.6666666667（4/6） | 0.6666666667（4/6） |
| 检测框数 / 匹配数 | 163 / 114 | 163 / 114 |
| 错误计数 | missing_box 43、wrong_box 49、wrong_text 10、total_amount 2 | missing_box 43、wrong_box 49、wrong_text 10、total_amount 2 |
| median latency | 2,797.93 ms | 2,904.27 ms |
| P95 latency | 26,527.92 ms | 30,557.70 ms |
| 准入结果 | `eligible=false`；失败：`total_amount_accuracy`、`latency_p95_ms` | `eligible=false`；失败：`total_amount_accuracy`、`latency_p95_ms` |

说明：Torch 与 ONNX 的精度指标相同；C 目标机 P95 与 B 机器结果不同，符合“机器相关计时不可替代”的要求。完整结果见 `validation/torch/` 与 `validation/onnx/` 下的 `metrics.json`、`benchmark.json`、`admission.json`。

## 4. FB3 真实反馈批次

| 项目 | 值 |
|---|---|
| 事件数 | 20 |
| 完整预测快照数 | 20 |
| 不同 sample_id 数 | 20（均为允许池原图） |
| 不同 feedback_id / prediction_id | 20 / 20 |
| 错误类型计数 | `total_amount`: 15；`wrong_text`: 5 |
| 事件时间范围（UTC） | `2026-12-28T06:38:23.318278+00:00` 至 `2026-12-28T06:38:24.373727+00:00`（CST 14:38:23–14:38:24） |
| 事件文件 | `FB2_official_events.jsonl`，20,157 字节，SHA256 `d927aab7381349cfd31a532172357e6064ce099affab4c601de1ec47bdb439c0` |
| 预测快照 | `FB2_official_predictions.jsonl`，118,070 字节，SHA256 `729f0526fbd042f6faf2bafa7aca284047dcfcd839cfb3e78d2e1ed13211184b` |
| 图片摘要映射 | `FB2_image_digest_map.jsonl`，20 行，SHA256 `86774b0312524455150b3efc2d0804b875fb47d5bdf8ef8ba817324395aecba3` |
| 一致性核对 | 20 条事件与 20 条预测按 `prediction_id` 一一匹配；`sample_id`、`image_sha256`、`model_version=FB2`、bundle、protocol、deployment_id、backend、threshold 全部一致；所有事件 `correct=false`、`review_status=pending`；无重复事件 |
| 提交方式 | 通过 8003 `/feedback` 逐条原始提交，未使用合并队列替代；20 条均 `accepted=true`、`queued=true`、`duplicate=false` |
| 导出方式 | 通过 `/feedback/export?model_version=FB2&official_only=true&include_correct=false` 与 `/predictions/export?model_version=FB2&official_only=true&only_feedback=true` 导出 |

### 本批 20 张样本与人工确认的纠正值

| # | sample_id | error_type | corrected_text |
|---:|---|---|---|
| 1 | `cord_train_0544` | `total_amount` | `196350` |
| 2 | `cord_train_0625` | `total_amount` | `28000` |
| 3 | `cord_train_0555` | `total_amount` | `90000` |
| 4 | `cord_train_0777` | `total_amount` | `1303112` |
| 5 | `cord_train_0717` | `total_amount` | `55000` |
| 6 | `cord_train_0671` | `total_amount` | `20000` |
| 7 | `cord_train_0304` | `total_amount` | `35000` |
| 8 | `cord_train_0324` | `total_amount` | `39200` |
| 9 | `cord_train_0509` | `total_amount` | `53999` |
| 10 | `cord_train_0650` | `total_amount` | `76000` |
| 11 | `cord_train_0695` | `total_amount` | `20000` |
| 12 | `cord_train_0545` | `total_amount` | `376640` |
| 13 | `cord_train_0416` | `total_amount` | `133000` |
| 14 | `cord_train_0779` | `total_amount` | `14999` |
| 15 | `cord_train_0464` | `total_amount` | `54000` |
| 16 | `cord_train_0147` | `wrong_text` | `1 CHOCO ALMOND` |
| 17 | `cord_train_0514` | `wrong_text` | `2 APPLE PIE` |
| 18 | `cord_train_0733` | `wrong_text` | `4001-Plastic Bag Small` |
| 19 | `cord_train_0321` | `wrong_text` | `1 Creamed Spinach` |
| 20 | `cord_train_0295` | `wrong_text` | `REGULAR FRIES` |

说明：以上纠正值均由 C 对照原图人工确认后填写；其中 `total_amount` 按小票上对应总额行转为 ASCII 数字（最多两位小数、无千分位和货币符号），`wrong_text` 为对应文本行的原文纠正值。最终真值与是否纳入仍由 A 按标注规范复核；若 A 对个别金额或文本行口径有异议，以 A 复核结果为准，但不影响原始事件与预测快照的真实性。`created_at` 只是服务事件写入时间，不代表人工审核耗时。

## 5. 交付包内容

`FB3_C_delivery_20261228.zip` 内含：

- `FB2_official_events.jsonl`（20 行原始事件）
- `FB2_official_predictions.jsonl`（20 行完整预测快照，含 lines、total_amount、prediction_id、模型与部署元数据）
- `FB2_image_digest_map.jsonl`（20 行图片摘要映射：sample_id、pool 原图相对路径、实际 image_sha256、宽高、prediction_id、feedback_id、error_type、corrected_text）
- `FB2_runtime_identity.json`（8003 服务 `/health`、`/models` 摘要、当前 deployment、FB2 bundle 元数据、C 代码 commit、依赖版本及交付包校验信息）
- `batch_summary.json`（本批次数量、错误类型、时间范围、模型/协议/bundle/deployment、哈希与状态）
- `validation/torch/{metrics,benchmark,admission}.json` 与 `validation/onnx/{metrics,benchmark,admission}.json`
- `SHA256SUMS.txt`（包内所有文件校验清单，不含本文件自身）
- 本说明文档

## 6. 请 B 验收与冻结

1. 核对 ZIP 外层 SHA256（见主目录同名说明/消息）及包内 `SHA256SUMS.txt`。
2. 复核本批 20 条事件与预测的 `model_version=FB2`、bundle、protocol、deployment_id、时间戳和 `prediction_id` 一一匹配关系。
3. 按协议错误优先级、独立事件数、最早时间、`sample_id` 规则冻结 20 张 FB3 名单；本批已满足“至少 20 张不同允许图真实错误”的最低数量，无需随机或合成填充。
4. 由 B 把冻结名单交 A 生成 `ds-fb3-v1` 与标注图；C 随后按需配合导出、截图和报告整合。

冻结前请勿将本批命名为正式 FB3 模型产物。