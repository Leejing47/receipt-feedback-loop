# B 首张格式验收样本

本机文件位于忽略目录 `data/handoff/first-sample-v1/`，包含 `cord_train_0026.png` 和 `cord_train_0026.json`；图片与标注需通过组内私有渠道发送给 B，不入 Git。

此图来自固定 CORD train 和已提交的 Label Studio 人工标注，共 14 个可读文本行。原图应付总额是 `Total Rp 16.500`，已独立核对来源语义字段 `total_price=Rp 16.500`，标注 JSON 使用无千分位字符串 `"total_amount": "16500"`。`Rp 15.000` 是小计，`Rp 50.500` 是现金支付，均未作为总额。

图片与标注 JSON 的 SHA256：

- 图片：`973282EC60C140C6C1B971C458DF9F0AD188905A36005DEE50C8C57E09021311`
- 标注：`C6954C3313150ECD3AB22F988A2BC65FF7B02834053020796767783DD176C342`

请 B 运行 `python -m receipt_b validate-sample --image <样本图片> --annotation <逐图标注.json> --out outputs/a_handoff/first-sample-check.json` 并对照原图验收。此文件仅用于首张格式核对，不是完整 `ds-r0-v1`。
