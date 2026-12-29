# A→C 固定验证数据交接准备 v1

## 已核验的 A 本机原件

- 路径：`data/snapshots/ds-r0-v1.zip`；320,685,635 字节；SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`。
- ZIP 182 个条目，逐条 CRC 检查无损坏；根目录有 `snapshot.json`、`samples.jsonl`。
- 清单为 24 张 train、6 张 val、120 张 pool。C 在同一个数据版本上运行 B 的固定验证 CLI 时，使用这份**完整快照 ZIP**；6 张 val 是评测子集，pool 不带真值。A 已单独交 C 的候选池原图 ZIP 用于页面采集，不得用 train/val 图片冒充反馈候选。
- 锁定测试 `locked-test-v1` 不在上述 ZIP，仍由 A 单独保管；不要把测试图片、逐图标注或金额真值发给 C 用于训练、调参和准入。

## 交付时的操作

1. 通过组内私有文件渠道把 A 本机 `data/snapshots/ds-r0-v1.zip` 交给 C。不要上传到公开 Git 仓库。A 不能从本机文件存在推断 C 已收到；实际发送由组员完成并保存交接记录。
2. 请 C 回传接收文件的字节数、SHA256，以及在其机器上的 `python -m receipt_b validate --snapshot <解压目录>/snapshot.json` 结果。收到一致验收后才记为 C 已接收固定验证集。
3. B 的正式 R0 包与协议原件到位后，C 按 B 的命令在本机固定 6 张 val 上重放 `evaluate` 和 `benchmark`；记录真实设备、线程数、指标与计时。不能把 B 机器开发计时当成 C 答辩机准入计时。

## B 协议原件核对（2026-12-26 更新）

B 的《A提案核对回复与选样口径 v1》回传了协议逻辑 SHA256 `27f03d85e5948708213c6c66ccaf854860b8ec64422bf0b9e68fb630caf5b4a2`、协议 JSON 字节 SHA256 `90950bd6c941a1588222e0f1fbe9dd23bc71beaf68635bdf8ddb4d4cd0986999`。

A 于 2026-12-26 再次 `git fetch origin feat/b-training-experiments`，远端已更新到 `5040571`，包含 `artifacts/protocol.json`、`artifacts/selection-policy-v1.json`、`artifacts/selections`、`artifacts/R0`。A 从远端读取 `artifacts/protocol.json` 原字节（49,325 字节），计算 SHA256 为 `90950bd6c941a1588222e0f1fbe9dd23bc71beaf68635bdf8ddb4d4cd0986999`，与 B 回传的字节摘要一致（逻辑摘要未重算，沿用 B 回传值）；此前“远端仍为 `e711694`、缺协议原件”的结论已过时。
