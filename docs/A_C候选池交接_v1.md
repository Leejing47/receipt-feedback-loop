# A→C：120 张候选池原图交接 v1

来源为 B 已验收的正式 `ds-r0-v1`，不是旧包或重新抽样。C 只用这些原图和稳定 `sample_id` 发起真实识别与反馈；包内不含 train/val/test 图或任何标注真值。

| 项目 | 实测值 |
| --- | --- |
| A 本机 ZIP | `data/handoffs/a_to_c_pool_v1.zip` |
| ZIP 大小 | 247,755,443 字节 |
| ZIP SHA256 | `781f22f1af85c9019d4336bdbcb1a6818122e1629850d8aa8d1a5099dab2ead0` |
| 包内清单 | `pool_images.jsonl`，120 行，SHA256 `c36ba120ac1c34a99095c9624b39e9219cff0912ebf63ab863a6cef6c4a51f28` |
| 包内文件 | 120 张 `images/cord_train_xxxx.png` + 清单，共 121 个条目 |
| 来源 R0 `samples.jsonl` SHA256 | `9b15651befb3917073b53d409e1e6502f3a587180e309e495bdb9852876eb532` |

清单每行只有 `sample_id`、`image_path`、`image_sha256`。A 已核对 120 个 ID 与 `docs/data/split_v1.json` 的候选池相同；ZIP 条目无多余文件、CRC 正常，逐图从 ZIP 读取计算的 SHA256 与清单完全一致。生成器为 `scripts/package_a_c_pool_v1.py`；本机独立核验摘要在 Git 忽略目录 `data/handoffs/a_to_c_pool_v1.audit.json`。

请 A 经组内私有渠道把 ZIP 发给 C，**不要上传到 Git 或公开链接**。C 收到后先核对大小、SHA256，再解压；页面上传识别时传清单中的 `sample_id`，保存图片 SHA256，以便 B 后续按候选池身份核对真实反馈。此包只是候选原图交接，**不代表已有真实反馈事件或已经完成首轮 20 图覆盖**。

锁定测试内容继续由 A 单独保管。C 若需要固定验证集在其机器上运行正式评测，应另从已验收 R0 按受控方式取得 `val`，不能将验证图混进候选反馈池。
