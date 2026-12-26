# 本机 GPU 加速：运行状态与耗时

用户选择继续本机训练并要求尽量加速。已暂停云端迁移，本机新增大文件、环境、数据副本、训练输出与模型均在 `D:\receipt-feedback-loop-runtime`；原 C 盘环境、CPU 模型和失败/中断日志保留。

## 已实际验证

- PaddlePaddle GPU 3.3.1 / CUDA 11.8 / cuDNN 8.9.6.50，RTX 4060 Laptop 8 GiB；张量与卷积反向传播通过。
- 完整 RD1 的 804 条训练裁图、157 条验证裁图，独立运行 3 轮训练、训练内验证及 OCR 导出，实际共 **56.593 秒**，记录批次中位耗时 **0.2734 秒**，损失有限。
- 同一 GPU 环境中，Torch GPU 卷积与旧 R0 的完整 CPU 推理通过；CPU 推理检查不是新 GPU 模型成绩。
- 首次 160 条短测进程退出码为 0、实际 9 批损失有限；检查脚本因预期 10 批而判失败。第 58 项原记录保留。上游 Windows 循环跳过末批，第 59 项按真实训练、验证、保存和导出核验。

短测批次与原 CPU 约 16 秒/批的观察差异说明 GPU 有加速潜力，不当作严格同条件的整项加速倍数。完整导出和 CPU 固定验证仍需另外实际执行。

## 当前正式训练

新运行时命名为 **local-gpu-v1**。原 CPU 版 R0 已完成结果保留；CPU RD1 重试于本机 2026-12-26 15:04:13 主动中断，当时最后观测为第 9 轮、step 420，日志和检查点保留。此次停止是明确的加速迁移，不是又一次原生故障。

新队列于 15:04:13 实际启动，顺序为：

1. GPU 版 R0：40 轮检测 + 30 轮 OCR → 导出 Torch/ONNX → B 机器 CPU 4 线程完整验证与计时。
2. GPU 版 RD1：在同一运行时下从共同初始权重训练，执行相同导出与评估。

两版均从共同初始权重开始，不恢复 CPU 中断检查点，也不从 R0 热启动 RD1。旧协议不覆盖，新协议完整内容在 [artifacts/local-gpu-v1/protocol.json](../artifacts/local-gpu-v1/protocol.json)，摘要 `35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff`。源码仍为冻结的 `3fea6f2`，PaddleOCR 源码提交不变。种子、40/30 轮数、批量、学习率、数据预算、初始权重、固定验证和测试锁不变，OCR 训练设备由 CPU 改为 GPU，并显式记录运行时身份。

原 CPU 与新 GPU 是两个实验命名空间。最终七模型须来自同一个协议；因此 GPU 体系重新训练自己的 R0，不将旧 CPU 基线混进严格同环境七模型对照。

## 查看实际进度

- [队列实时状态](D:/receipt-feedback-loop-runtime/formal-gpu-v1/queue-status.json)
- [GPU R0 实时状态](D:/receipt-feedback-loop-runtime/formal-gpu-v1/source/outputs/training/R0/status.json)
- [GPU R0 日志](D:/receipt-feedback-loop-runtime/formal-gpu-v1/jobs/R0/worker.stdout.log)
- [GPU RD1 实时状态](D:/receipt-feedback-loop-runtime/formal-gpu-v1/source/outputs/training/RD1/status.json)：队列进入该任务后才会生成。

初步安排按每版含完整评估约 **30～60 分钟**、两版约 **1～2 小时**预留；这是估计，不能将 3 轮短测时间直接等比例作为全部任务承诺。以各状态文件和实际结束时间为准。训练进程防空闲休眠，保留故障堆栈和只读退出码监测；队列遇到失败停止，不无限自动重试。队列重复启动会拒绝覆盖已有状态。

## 组员同步

A 的 RD1 数据和修订仍然有效；新协议下重新冻结的 RD1、RD2 随机 ID 和顺序与原来完全一致，不重新随机挑图，也不要求 A 重做已有标注。

C 后续正式 FB 事件须绑定 GPU 体系实际完成的 R0/FB 模型及新协议。旧 R0 反馈保留为旧实验记录，不改写原事件哈希冒充新模型反馈；新模型需重新真实预测和人工核对。模型逻辑名仍为 R0、RD1，交付时必须同时核对实验/协议身份，不直接覆盖原发布附件或只靠同名判定同模型。新模型正式交付、实机准入与后续真实反馈仍待实际完成。

Cloud Studio 若仍处于运行中，用户可点击“停止”释放不再使用的云端算力。本次没有在云端安装依赖或启动训练。
