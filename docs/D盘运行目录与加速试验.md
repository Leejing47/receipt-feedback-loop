# D 盘运行目录与加速试验

按用户要求，新增大文件优先保存在 `D:\receipt-feedback-loop-runtime`。当前 C 盘项目与正在运行的 RD1 保持原位，不迁移正在读写的环境、数据或检查点。项目内仅保留少量代码、文档和核验摘要。

**后续方向已调整：** 用户提供教师 Cloud Studio 课程算力，暂停继续本机 GPU 试验，先确认云端 GPU/额度。D 盘环境保留，未测得 GPU 加速；[云端准备与用户操作](CloudStudio迁移_先确认GPU与额度.md)。

| 用途 | D 盘目录 |
| --- | --- |
| GPU OCR 独立试验环境与结果 | `gpu-ocr-pilot/` |
| 安装下载和临时解压 | `tmp/` |
| pip、uv、CUDA、Paddle、Torch 等缓存 | `cache/` 下对应子目录 |

新启动的独立试验使用 [with_d_runtime.ps1](../scripts/with_d_runtime.ps1) 设置本次进程及子进程的临时文件和常用缓存位置；不修改机器/用户全局设置，不重写已运行任务的环境。关闭 Python 自动写入源码旁的 pyc，避免只读复用依赖时新增 C 盘缓存。第三方库未遵守这些环境变量的文件仍需单独核查，不能承诺任何进程绝不写 C 盘。

当前独立试验环境复用 C 盘 `.venv-b` 的既有依赖作为只读搜索路径，GPU Paddle 包安装在 D 盘虚拟环境内。基础 Python 解释器仍来自现有 C 盘安装，没有复制整个旧环境。试验依赖路径、包来源和实际导入位置需要逐项留痕；它不是独立可分发的正式训练环境。

## 稳定性与速度的处理

当前正式训练已有防空闲休眠、Python 故障堆栈、保留进程句柄的退出码监测；这些有助于减少干扰和定位故障，不能保证不再异常。C 盘当时剩余约 9.5 GiB，D 盘约 140.9 GiB；当前内存尚有约 16 GiB 可用，这些观测不能证明之前退出的原因。

OCR 慢的明确原因之一是现有运行时为 CPU 版 PaddlePaddle 3.3.1、4 线程。机器有 RTX 4060 Laptop 8 GiB；官方索引提供同版本 Windows/Python 3.11 GPU 包。安装包是否可下载、GPU 张量是否能反传、原模型是否能训练、是否稳定且实际更快，是四个不同阶段，逐步验证后再报告。

先在 D 盘做独立短试验并记录结果。当前 RD1 继续运行；不原地替换 Paddle，也不把试验输出当成正式 RD1。正式训练运行时若要改为 GPU 或增加线程，应记录新版本和适用范围，保证 FB/RD 同条件比较并保留历史结果。部署验证的 CPU 4 线程与训练设备是不同口径。

参考：[Paddle 官方 Windows 安装说明](https://github.com/PaddlePaddle/docs/blob/develop/docs/install/pip/windows-pip.md)、[官方 CUDA 11.8 包索引](https://www.paddlepaddle.org.cn/packages/stable/cu118/paddlepaddle-gpu/)。本项目当前正式环境无需随文档升级。
