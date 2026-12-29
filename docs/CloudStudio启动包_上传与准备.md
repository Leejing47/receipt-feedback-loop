# Cloud Studio 启动包：上传与准备

根据用户截图记录：Tesla T4，15360 MiB 显存，当前无 GPU 进程；Python 3.11.1；`/workspace` 为当前目录，overlay 约 224G 可用。定时关机还剩约 23 小时 57 分钟，课程机时仍受额度约束。截图表明硬件可见，不代表 Paddle GPU 训练已通过。

本机启动包：`D:\receipt-feedback-loop-runtime\cloudstudio-starter-v1.zip`。这是本轮新准备的单文件传输包，包含冻结代码 Git bundle、已验收数据、共同初始权重、选样链及校验/准备脚本。**不包含 Windows GPU 安装环境或锁定测试内容。** 大文件都在 D 盘，Git 只保存脚本、文档及摘要。

## 当前操作

将该 ZIP 上传到云端文件区的 `/workspace`，上传完成后在终端执行：

```bash
cd /workspace
python -m zipfile -e cloudstudio-starter-v1.zip .
python cloudstudio-starter-v1/cloudstudio_prepare.py
```

脚本先核对包内文件的 SHA256，然后在独立的 `/workspace/receipt-cloud-runtime/project` 中恢复冻结源码 `3fea6f2`、R0/RD1 数据和初始权重；使用本地 Git bundle，不需要输入私有仓库的 GitHub 凭据。课程现有文件保留。

准备结束会输出包版本和环境信息，完整报告保存为 `/workspace/receipt-cloud-runtime/environment-report.json`。把终端输出回传 B，下一步依据云端现有 Torch/Paddle/CUDA 运行库制定独立 GPU 短训练安装命令，避免盲目混装两套 CUDA 依赖。

**这一步只做上传、校验、解包和环境清点，不安装训练依赖、不创建云端正式协议、不启动训练。** PaddleOCR 固定源码 `b03f46425e8ff4442b268ce449e3eef758146cd4` 待云端准备；暂不停止本机 RD1。

## 验证边界

脚本在本机 D 盘测试目录执行了同一准备函数，实际核对启动材料并恢复冻结仓库与两个数据快照；本机测试不冒充 Cloud Studio 执行。云端 GPU 短训练与速度仍待实际验证。后续正式运行时另记版本，原协议和选样历史字节保留。
