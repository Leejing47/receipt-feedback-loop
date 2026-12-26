# RD1 验收、单字符修订与实际启动

**当前状态更新：原尝试在 OCR 第 2 轮退出；本机 2026-12-26 12:55:18 已以原数据/配置/源码从共同初始权重启动独立重试。** 当前状态改看 [RD1-retry1/status.json](../outputs/training/RD1-retry1/status.json)，尝试历史见 [training-attempts.json](../artifacts/RD1/training-attempts.json)。下文原 PID 和启动快照保留为历史记录，底层退出根因尚未确定。

RD1 已于本机 **2026-12-26 01:55:24**（UTC 2026-12-25 17:55:24）启动。实际工作进程 PID **5428**，启动器 PID 31208。源数据是 A 交付的 `ds-rd1-v1`，训练使用带 A 明确确认的修订副本 `ds-rd1-v1-dotfix1`。

## 验收与修订

1. 原 ZIP 大小 320,702,487 字节，SHA256 `a2bece7e14b89bcc67dfda081b256e579a3b5610a91ad5febdf54c6d78499151`；全部 202 文件逐一核对通过。初始 30 张图片/标注及所有 150 张原图字节不变，剩余 100 pool 不含真值，冻结 RD1 20 ID 一致。
2. 原 v1 的 `receipt_b validate` 成功；冻结训练预检发现 `cord_train_0650` 行 `7af1e20597e3` 含字典外 `U+00B7`，原失败保存在第 47 项。
3. A 提交 `483d9b8a6b62c750b78beb9164394f7fe6d1f4a1` 明确确认转写为 ASCII `U+002E`，并授权 B 在训练副本处理。B 只修改这一个字符，更新相关标注摘要、清单摘要和快照版本；原 v1 与 ZIP 不覆盖。审计：[ascii-dot-revision.json](../artifacts/RD1/ascii-dot-revision.json)。
4. 修订版 validate、961 条可读行的字典/长度/空格检查、原冻结源码训练预检均通过，生成 44 张训练图、804 张训练 OCR 裁图、157 张验证 OCR 裁图。输入累计 814 检测框（含 10 个不可读框）。

数据来源继续保留 A 的风险分层复核说明、326 条高置信行未逐字人工复读、`visual_text_accuracy_certified=false`；未知人工耗时保持 null，LS lead_time 不冒充人工工时。本轮没有临时加入全量人工复读硬门槛，也没有将机器格式检查写成全量文字准确认证。

## 训练和查看

训练源码仍为原协议固定的 `3fea6f2b2d9912393592a85dad5944c77d6b8d25`，共同初始权重不变。RD1 是随机对照第一轮：44 train / 6 val / 100 pool，YOLO 40 轮 GPU，OCR 30 轮 CPU 4 线程。与 R0 独立保存，普通工作区提交文档不会改变运行中的固定代码。

- [实时训练状态](../outputs/training/RD1/status.json)：含阶段、实际轮次/步数、心跳和后续 ETA。
- [主训练记录](../runs/RD1/run.json)。
- [后台标准输出](../outputs/training/RD1/worker.stdout.log)、[错误输出](../outputs/training/RD1/worker.stderr.log)。
- [YOLO 每轮记录](../runs/RD1/detector/results.csv)。
- OCR 启动后日志位于 `runs/RD1/ocr_train.log`。

请保持电脑插电、开机、不合盖或手动休眠，不要结束训练 Python 进程。工作进程已启用空闲防休眠。本轮训练数据更多，需要数小时以上；最初少量批次的 ETA 包含初始化等开销，波动较大，后续以实际批次日志和状态文件为准，不承诺具体完成时刻。

训练成功后自动尝试导出 `models/RD1/` 的 Torch/ONNX 包，并在 `outputs/RD1/preliminary-validation/` 生成 B 机器固定验证与计时。完成前不填写 RD1 最终成绩；B 预评估不代表 C 设备准入。原协议、R0 模型及锁定测试隔离保持。

## 给 A 与 C 的交接

- 给 A：[本轮验收、修订和启动回传](给成员A_ds-rd1-v1_验收结果与修正需求.md)，不需重复上传原图片。
- 给 C：[固定验证数据传输说明](给成员C_固定验证数据传输与核验_v1.md)。本次由 B 侧组员直接转发已重新核验的原始 [ds-r0-v1.zip](../outputs/c_handoff/fixed-validation-ds-r0-v1/ds-r0-v1.zip)，A 不用另打包。C 应回传 SHA256、validate 和验证指纹，再独立运行目标机器评估。

数据文件已本机准备，尚未自动发送；不包含锁定测试或 pool 真值。C 的固定验证数据交付和真实 R0 反馈采集无需等待本次 RD1 训练结束。
