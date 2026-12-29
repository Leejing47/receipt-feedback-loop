# 给 A：R0 真实反馈正式候选批次交付（FB1 候选，v1）

- 日期：2026-12-26
- 发起：成员 C
- 收件：成员 A（陈泳锟）
- 说明：按 A《给C_固定验证回执与反馈样例字段核对回复_2026-12-26》要求，C 通过独立受控实验入口采集并导出 **20 张不同候选图**的真实有误反馈，附对应预测快照 JSONL；原始事件与预测文件只经组内私有渠道交付，不提交 Git，本文件仅记录统计与核对信息。

## 1. C 分支推送核对

A 之前看到的 `e86474e` 是旧提交；C 分支后续已推送并在远端确认：

- `9282841`：Pillow 依赖、`/uploads` CORS、README；
- `cdcb3e4`：`C_EXPERIMENT_MODE` 受控实验入口标识；
- `42dee6f`：R0 固定验证回执、真实反馈样例、导出 LF 换行修复；
- `4e54315`：新增 `/predictions/export` 预测快照导出接口与测试。

远端核对：`git ls-remote origin refs/heads/feat/c-feedback-api` → `4e54315a9f7ce6ed869063978fa922c968a1a762`。测试：`17 passed`。

## 2. 正式批次总体统计

| 项目 | 值 |
|---|---|
| 采集入口 | 独立 R0 受控实验服务 `127.0.0.1:8001`（`C_EXPERIMENT_MODE=1`，模型 `R0`，torch，阈值 0.25，独立数据目录 `service/data-experiment-r0-v1`；生产 8000 仍为 `R0-mock`） |
| 已审阅候选图数 | 20 张 pool 原图（均对照原图确认有误并提交）；另有 4 张已预测但尚未人工审阅（`cord_train_0104/0120/0121/0195`），未纳入本批 |
| 不同错误候选图数 | 20 张（`cord_train_0009/0012/0017/0030/0037/0058/0059/0060/0069/0074/0076/0087/0098/0102/0114/0115/0156/0157/0158/0182`） |
| 事件数 / 独立 `feedback_id` | 20 / 20 |
| 与早先样例关系 | `cord_train_0012` 的既有样例计入本批 1 次，不重复计数；另新增 19 张不同候选图 |
| 错误类型分布 | `total_amount`：7；`wrong_text`：13；`missing_box`：0；`wrong_box`：0 |
| 版本与协议 | 全部 `model_version=R0`、`backend=torch`、`confidence_threshold=0.25`、`protocol_sha256=27f03d85…b4a2`、`bundle_sha256=505529bf…53ef` |
| 时间范围 | `2026-12-26T04:21:43.021119+00:00` 至 `2026-12-26T05:05:16.111127+00:00`（北京时间 12:21:43 至 13:05:16） |
| 参与角色 | 成员 C（对照原图核对预测，AI 辅助查看与整理）；未使用锁定测试集、未读取 train/val 真值；全部为 pool 候选 |
| 预测对应 | 20 条预测与 20 条事件按 `prediction_id` 一一对应 |

## 3. 交付文件与摘要

原始文件只在组内私有渠道发送（主项目目录 `FB1_C交付_A_20261226/` 与同名 ZIP），不提交 Git：

| 文件 | 字节数 | 行数 | SHA256 | 说明 |
|---|---:|---:|---|---|
| `R0_official_events.jsonl` | 20,158 | 20 | `cf73d81a22a8e6bc13f9b6edd1a0181d4d911256013114c69c97daa196183cd4` | UTF-8 JSONL、LF、一行一独立反馈事件 |
| `R0_official_predictions.jsonl` | 110,620 | 20 | `8614ea71d38fb24d2684b4a4df5f15d5494629af7208381a0e9cb456d63489c0` | UTF-8 JSONL、LF、一行一预测原始 payload，按 `prediction_id` 对应 |

导出命令（均由 C 本机 8001 实验服务执行）：

```powershell
Invoke-RestMethod 'http://127.0.0.1:8001/feedback/export?model_version=R0&official_only=true&include_correct=false'
Invoke-RestMethod 'http://127.0.0.1:8001/predictions/export?model_version=R0&official_only=true&only_feedback=true'
```

预测快照每行字段：`schema_version`、`prediction_id`、`sample_id`、`image_sha256`、`model_version`、`bundle_sha256`、`protocol_sha256`、`width`、`height`、`lines`、`total_amount`、`total_source_line_ids`、`postprocess_version`、`inference_ms`、`backend`、`confidence_threshold`、`artifact_purpose`、`admission_status`、`deployment_id`、`image_url`。其中 `lines` 每项含 `line_id`、`bbox`、`det_confidence`、`text`、`rec_confidence`。

## 4. 提交方式与待 A / B 处理

1. A 通过组内私有渠道接收 ZIP 后核对上方两个 SHA256；无需 C 直推 Label Studio，也不需要 Token。
2. A 按 `sample_id` 映射 A 侧 pool 原图导入项目 4，并用预测快照附旧预测后逐条复核；复核前不纳入任何快照。
3. A 复核完成后将入选 ID 交 B 冻结 FB1；再由 A 生成 FB1 增量快照交 B 训练。C 不自行认定 FB1 已验收。
4. 若 A 核对后认为 `cord_train_0012` 的既有样例不计入正式 20 张，请告知，C 可再补 1 张不同候选图的真实错误（当前 23 张预测中还有 3 张未作为正式错误提交的已审阅图）。
5. C 未修改任何事件字段、未伪造预测或真值；`corrected_text` 均来自 C 对照原图的可见文字或金额，最终真值由 A 独立复核确定。