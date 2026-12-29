# 给 A：固定验证回执、R0 状态与真实反馈样例（v1）

- 日期：2026-12-26
- 发起：成员 C
- 收件：成员 A（陈泳锟）
- 主题：回复 A 的三项要求：① `ds-r0-v1.zip` 收件回执与可达方式；② B 的 `b-r0-v1` 取得情况、Pillow/CORS 修复与当前服务；③ 一条真实 R0 反馈事件样例。

## 1. 固定验证包收件与核验回执

**当前可达收件方式**：本次会话附件/CDN 链接可用。我已从 `https://aka.doubaocdn.com/s/gDBvLDWm1R` 完整下载 `ds-r0-v1.zip`；微信/会话文件通道传递约 320 MB 压缩包可行。C 与 A 的局域网直连双方已实测不通，不再依赖局域网互传。

| 项目 | 值 |
|---|---|
| 文件 | `data/handoffs/fixed_validation/ds-r0-v1.zip` |
| 字节数 | `320,685,635` |
| 文件 SHA256 | `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`（与 A 提供值一致） |
| 解压目录 | `data/snapshots/ds-r0-v1/`（182 个文件，含 `snapshot.json`、`samples.jsonl`、`annotations/`、`images/`） |
| 校验命令 | `.\.venv-c\Scripts\python.exe -m receipt_b validate --snapshot data/snapshots/ds-r0-v1/snapshot.json` |
| 校验结果 | 退出码 `0`，`status=validated`，`counts train=24 val=6 pool=120` |
| `validation_sha256` | `af77d14f4ec71145add54cfa4ee69d1471bfc382aad30e45c6134bf792c74b11` |
| `locked_test_sha256` | `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`（锁定测试不在包内） |

使用边界已遵守：6 张 `val` 仅用于固定验证，不作为页面反馈候选；`pool` 120 张仅用于页面真实预测与反馈采集；`train/val` 真值不会写入页面或反馈库。

## 2. R0 取得情况、Pillow/CORS 修复与当前服务

已从 B 的预发布 `b-r0-v1` 取得全部附件并核对 `SHA256SUMS.txt` 一致：

- `receipt-b-R0-v1.zip` SHA256 `c31c9421f7d33d591f1cfe49bca9acefb90de67164a4c0d533319e8bb25aede2`
- `receipt_b-0.1.2-py3-none-any.whl` SHA256 `499d9250fa241350e108246990999eb06d294bd10b2b009396733b2b5593a556`
- 已安装 `receipt_b 0.1.2`，解压到 `models/R0`，复制 `artifacts/protocol.json` 与 `artifacts/selection-policy-v1.json`
- `protocol.json` 文件 SHA256 `90950bd6c941a1588222e0f1fbe9dd23bc71beaf68635bdf8ddb4d4cd0986999`，逻辑协议摘要 `27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`
- R0 `bundle_sha256`：`505529bfae56e8688aaa3504e10d0778574e90ada12ca4cb587504b8064853ef`
- 实机加载 health：`ready=true`、`model_version=R0`、`backend=torch`、`detector_device=cpu`、`ocr_device=cpu`、`cpu_threads=4`、`postprocess_version=idr-total-v1`、`artifact_purpose=formal_experiment`、`admission_status=requires_separate_validation`

**A 指出的两处问题已修复并推送 C 分支 `feat/c-feedback-api`**：

- `requirements-c.txt` 已加入 `pillow>=10.4.0,<12`；
- `service/app.py` 已加 CORS 中间件，`/uploads/<name>` 支持跨域 `GET/HEAD/OPTIONS`，并有跨域断言；
- 另外新增 `C_EXPERIMENT_MODE=1` 受控实验标识（`/health`、`/api/config`、页面横幅均明确显示“未准入”）；
- 测试：`.\.venv-c\Scripts\python.exe -m pytest tests -q` → `16 passed`。

**当前服务运行状态（C 本机，当前 WLAN IP `10.57.145.187`）**：

| 入口 | 地址 | 模型 | 数据目录 | 说明 |
|---|---|---|---|---|
| 生产/展示服务 | `http://10.57.145.187:8000`（本机 `127.0.0.1:8000`） | `R0-mock`（mock 占位，torch，阈值 0.25） | `service/data/` | `experiment_mode=false`；**没有**把 R0 加载进生产 |
| R0 受控实验入口 | `http://10.57.145.187:8001`（本机 `127.0.0.1:8001`） | `R0`（torch，阈值 0.25） | `service/data-experiment-r0-v1/` | `C_EXPERIMENT_MODE=1`，`/health` 明确 `experiment_notice=controlled experiment only...NOT admitted`；独立端口/独立库，不覆盖生产 |

R0 仍未通过生产准入，生产切换接口对 R0 保持拒绝，不会伪造 `approved=true`；R0 仅用于受控实验的真实预测与人工反馈采集。

### C 本机固定验证重放结果（Windows 11，AMD Ryzen 7 H 255，CPU 4 线程）

产地位于本机忽略目录 `artifacts/R0/C-validation/{torch,onnx}/`：

| 指标 | C 实测 Torch | C 实测 ONNX | 门槛 | 判定 |
|---|---:|---:|---:|---|
| 检测 AP50 | 60.20% | 60.20% | ≥70% | 不通过 |
| GT 行文字准确率 | 93.63%（147/157） | 93.63%（147/157） | ≥80% | 通过 |
| 端到端行准确率 | 51.59%（81/157） | 51.59%（81/157） | ≥60% | 不通过 |
| 总额准确率 | 66.67%（4/6） | 66.67%（4/6） | ≥80% | 不通过 |
| P95 延迟（3 预热 + 6 图×5 次） | 39.64 秒 | 39.17 秒 | ≤20 秒 | 不通过 |
| 准入结论 | `eligible=false` | `eligible=false` | — | 保持拒绝 |

两后端质量指标逐项一致；准入失败项均为 `yolo_map50`、`end_to_end_accuracy`、`total_amount_accuracy`、`latency_p95_ms`。C 机延迟显著慢于 B 机（中位数 Torch 3.34 秒、ONNX 3.12 秒，P95 约 39 秒），属 C 目标机实测结果。

## 3. 真实反馈事件样例（供 A 核对契约）

- 候选图：`pool` 中 `cord_train_0012.png`（576×864，`image_sha256=79d2dc2e4118ec1c7a3620c79885eded2929f76055ad5f5d81cbc2f19fe2597b`）
- 真实预测：R0 torch 经 `POST /predict?sample_id=cord_train_0012`，`prediction_id=e24096f2-b281-4dcc-bc35-68ba04223c05`，耗时 12.86 秒，返回 37 个框，`total_amount=null`
- 人工核对：原图底部 `Total...... 96,000` 且 `DEBIT BCA : 96,000`，R0 未给出总金额，属真实 `total_amount` 错误
- 提交反馈：`POST /feedback`，`error_type=total_amount`，`corrected_text="96000"`，`correct=false`
- 生成事件：`feedback_id=feedback-af97105ddef94569bc4362d694973caf`，`created_at=2026-12-26T04:21:43.021119+00:00`（北京时间 2026-12-26 12:21:43）

**字段与格式**：

| 项目 | 值 |
|---|---|
| 导出接口 | `GET /feedback/export?model_version=R0&official_only=true&include_correct=false` |
| 文件名 | `R0_official_events.jsonl`（单条事件） |
| 落盘路径（服务） | `service/data-experiment-r0-v1/feedback/R0_official_events.jsonl` |
| 仓库证据副本 | `docs/evidence/R0_sample_feedback_cord_train_0012_v1.jsonl` |
| 时间范围 | 单事件，`created_at` 为带时区 UTC ISO8601，见上 |
| 格式 | UTF-8 JSONL，一行一个独立事件，LF 换行，1000 字节 |
| 文件 SHA256 | `dcae43075f7676d4ab166e9fe3409fc961af11bcbe8485deb94852a64998bdce`（与接口返回 `sha256` 一致） |

事件完整内容：

```json
{"feedback_id": "feedback-af97105ddef94569bc4362d694973caf", "queue_feedback_id": "feedback-af97105ddef94569bc4362d694973caf", "prediction_id": "e24096f2-b281-4dcc-bc35-68ba04223c05", "idempotency_key": "c-r0-sample-cord_train_0012-total-20261226", "sample_id": "cord_train_0012", "model_version": "R0", "image_sha256": "79d2dc2e4118ec1c7a3620c79885eded2929f76055ad5f5d81cbc2f19fe2597b", "protocol_sha256": "27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2", "deployment_id": "dep-d9c05e436b804eb3bf79964de2f78ad2", "bundle_sha256": "505529bfae56e8688aaa3504e10d0778574e90ada12ca4cb587504b8064853ef", "backend": "torch", "confidence_threshold": 0.25, "error_type": "total_amount", "corrected_text": "96000", "created_at": "2026-12-26T04:21:43.021119+00:00", "correct": false, "retry_count": 0, "queue_report_count": 1, "queue_duplicate_count": 0, "review_status": "pending", "label_studio_task_id": null, "label_studio_prediction_status": null, "label_studio_prediction_error": null}
```

说明：该事件为第一条真实 R0 样例，当前 `review_status=pending`，尚未向 Label Studio 推送；`label_studio_*` 字段为空符合预期。样例仅用于 A 核对契约，不计入最终 FB 批次；A 确认字段与错误类型规则后，C 再按批采集并另行导出正式批次（不会把这条重复计为新增）。

## 4. 请 A 确认 / 下一步

1. 请核对上面 1 条真实事件的字段、文件名、时间范围和格式是否符合 A 侧 Label Studio 导入契约；如需调整，请指出字段或错误类型口径。
2. 当前 C 已审阅候选图 1 张、不同错误图 1 张（缺口至少 19 张不同候选图的真实有误反馈）；A 确认后 C 再继续批量采集，不把未完成说成已完成。
3. 请继续通过私有渠道给出 Label Studio API 配置方式（令牌不要发在群里或截图）；A 的 `172.29.43.87:8080` 从 C 仍不可达，跨机推送前需先解决可达路径或由 A 提供可访问入口。
4. C 分支最新改动（Pillow/CORS、实验入口标识、导出 LF 换行修复）已推送 `feat/c-feedback-api`，A 可据此复验。