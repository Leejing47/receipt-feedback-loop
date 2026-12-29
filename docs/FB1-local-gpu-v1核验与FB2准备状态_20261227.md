# C：FB1 local-gpu-v1 交接核验与 FB2 准备状态

## 已完成

- 已收到 `FB1-local-gpu-v1-handoff.zip`。
- ZIP SHA256 已核对为 `8af2db0d1d8057ccedb6ddd7ddac917ecacec84a9be158348ee2341b11907ec6`。
- 已解压到本地受控目录 `artifacts/fb1-local-gpu-v1-handoff/`，该目录被 `.gitignore` 忽略，不进入 Git。
- `models/FB1/bundle.json` 的模型版本为 `FB1`，数据版本为 `ds-fb1-v1`，协议摘要为 `35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`。
- B 提供的包摘要为 `4946de60599f309d1888d6e0e590135c5ff75592a3af91faee5d8e0cf0dc6313`。
- `FB2_eligible_pool.json` 包含 100 张允许样本，规则是排除 FB1 自己入选的 20 张，不排除 RD 入选图。
- 已从远端 B 分支提取 `receipt_b` 源码到本地开发环境，并运行 C 测试，结果为 `17 passed`。

## FB1 质量状态

FB1 的 Torch/ONNX 验证结果一致。OCR 行准确率为 95.54%，端到端行准确率为 63.69%，总额准确率为 83.33%，但 AP50 为 66.82%，低于 70% 准入门槛。因此 FB1 只能作为受控实验模型，不能切入生产服务。

## 下一步

1. 在独立的 FB1 实验数据目录加载 `models/FB1`，保留旧 R0 事件和部署记录。
2. 使用 FB1、协议摘要和阈值 0.25 对 `FB2_eligible_pool.json` 的 100 张候选原图进行预测。
3. 人工确认至少 20 张不同候选图的真实错误，导出原始反馈 JSONL 和完整预测快照。
4. 反馈事件必须使用 `model_version=FB1`、实际 `bundle_sha256` 和 `protocol_sha256`，不能复用旧 R0 事件身份。
5. 交给 B 核验并冻结 FB2 ID，再由 A 复核并生成 `ds-fb2-v1`。

## 复现命令

```powershell
python scripts/verify_fb1_handoff.py artifacts/fb1-local-gpu-v1-handoff
python scripts/verify_fb1_handoff.py D:\path\to\FB1-local-gpu-v1-handoff.zip
```
