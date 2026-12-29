# 给 C：固定验证数据传输与核验 v1

本次由 B 侧组员通过现有组内受控文件传输直接转发已核验的 A 原始 `ds-r0-v1.zip`；A 无需重复打包。文件已在 B 本机准备好，尚未自动发送。

- [数据 ZIP（B 本机）](../outputs/c_handoff/fixed-validation-ds-r0-v1/ds-r0-v1.zip)。
- [SHA256 清单（B 本机）](../outputs/c_handoff/fixed-validation-ds-r0-v1/SHA256SUMS.txt)。
- 大小：320,685,635 字节。
- SHA256：`541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`。
- 内容：原 R0 的 24 train / 6 val / 120 无真值 pool。全部 182 文件已与 B 验收快照重核；无 pool 真值，无锁定测试内容。
- 固定验证指纹：`af77d14f4ec71145add54cfa4ee69d1471bfc382aad30e45c6134bf792c74b11`。

请 C 核验大小和 SHA256，受控解压后运行：

```powershell
python -m receipt_b validate --snapshot data/snapshots/ds-r0-v1/snapshot.json
```

回传实际输出、大小/SHA256 和验证指纹，再按 [R0 模型交接说明](给成员C_R0模型交接与真实反馈采集_v1.md)在目标机器运行固定验证与计时。结果由 C 实测，不直接复制 B 的预评估。

仅固定 val 用于验证，正式反馈只来自 pool 原图；train/val 不纳入正式反馈池。数据 ZIP、原图和逐图标注不进入 Git。RD1 新增训练数据与本次 C 固定验证交付独立，不等待 RD1 开训，也不向 C 发送锁定测试图或标签。
