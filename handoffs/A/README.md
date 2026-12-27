# A 的 FB2 数据复核交付

本目录通过项目私有 GitHub 仓库交付。A 使用已加入仓库的 GitHub 账户登录后，打开 ZIP 文件页面，点击 **Download raw / 下载原始文件**；也可以拉取 `feat/b-training-experiments` 分支后读取本目录。

- [FB2复核ZIP](FB2-local-gpu-v1-for-A.zip)
- [给A的完整说明与冻结名单](../../docs/给成员A_FB2冻结名单与标注复核交付_20261227.md)
- [正式FB2.json](../../artifacts/local-gpu-v1/selections/FB2.json)

ZIP字节数：**400765**。

```text
SHA256 35512cebd8e96fde433215da14d2562f1e3db66b7392a7f0788683d1a5ff0cff
```

Windows下载后可校验：

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\FB2-local-gpu-v1-for-A.zip'
```

包内原始C事件、预测、图片映射、冻结文件及B金额核对意见保持原字节。0102的修正差异及0338/0541的金额语义仍需A独立复核；交付内容不等于最终训练真值。按完整说明交付ds-fb2-v1后，B再验收和开训。
