# Cloud Studio 迁移：先确认 GPU 与额度

课程入口：<https://cloudstudio.net/courses/36835559150264320>。用户截图显示总量 100 机时，已用 9.1，剩余 90.90；尚不知道该课程可选 GPU、抵扣因子和运行时环境，不能直接换算为 GPU 小时或承诺能训练全部版本。

## 用户当前需要操作

1. 登录课程并进入实际 IDE。查看顶部算力面板的 GPU 型号、显存、规格及抵扣因子；GPU 未确认前不启动多份工作空间。
2. 打开终端运行 `nvidia-smi`、`python --version`、`df -h`，回传输出。也可上传并运行 [只读检查脚本](../scripts/cloudstudio_preflight.py)，它不安装依赖、不启动训练。
3. 查看自动关机设置，调整到能覆盖计划训练及保存结果的时间。官方说明默认 1 小时自动关机、单次最长 24 小时；具体以当前课程界面为准。持续保留结果，训练结束后导出模型与日志，并主动停止不用的算力。

机时按算力规格折算，进入 IDE 即可能产生消耗，不能只按 Python 实际训练秒数计算。准备和上传文件可优先使用课程允许的低算力配置，待数据与环境就绪再使用 GPU。不要购买资源或开启额外付费模式来替代教师已提供额度。

## B 已准备在 D 盘的材料

目录：`D:\receipt-feedback-loop-runtime\cloudstudio-handoff`，8 个内容文件合计 756,653,782 字节，另附校验清单和摘要。

- `ds-r0-v1.zip`：原验收包字节不变。
- `ds-rd1-v1-dotfix1.zip`：202 个文件与 B 接受的修订快照逐项一致；本次为方便云端传输重新封装，ZIP SHA256 与 A 原始 RD1 ZIP 不同，不能混用摘要。
- 两个共同初始权重，原协议、选样口径及 RD1/RD2 选样文件。
- `SHA256SUMS.txt`、`handoff-manifest.json`：云端上传完成后用于核验。

只读检查脚本另放入该目录，未计入上述冻结内容清单。原图/标注、权重及大包不推 Git，不包含锁定测试内容。当前只是本机准备，未访问云端终端、未上传、未云端训练。

## 迁移顺序

先确认 GPU、额度和关机策略 → 核对 Python/CUDA/现有 Paddle → 在云端独立环境实际完成有限损失的短训练 → 记录实际 batch 耗时和显存 → 再冻结云端训练运行时与正式命令，按真实耗时安排队列。

现有 Windows CPU 4 线程协议原字节保留。换为云端 GPU 需要新运行时记录，不能只在旧协议里手改一项后继续沿用旧哈希。云端正式 FB/RD 使用一致环境、共同初始权重、相同预算和轮数；原本机 R0 和 RD1 记录保留。若决定云端重跑统一实验，需明确 R0 模型/协议身份，C 后续真实反馈绑定正确的新身份，不把旧反馈悄悄改哈希复用。

本机 GPU 试验已暂停：D 盘安装了 GPU Paddle，补齐 CUDA 库前首次张量检查失败；cuDNN 已下载核验并提取，但未再次运行成功张量反传或 OCR 短训练，因此没有 GPU 提速倍数。当前本机正式 RD1 继续运行，在云端实际跑通前不终止。

参考：[算力切换](https://cloudstudio.net/docs/guide/code_editing/basic_operations/compute-switching/)、[机时介绍](https://cloudstudio.net/docs/guide/billing/machine_time/compute-time-introduction/)、[课程机时分配](https://cloudstudio.net/docs/guide/billing/machine_time/time-allocation/)、[定时关机](https://cloudstudio.net/docs/guide/code_editing/basic_operations/auto-shutdown/)。
