# 成员 B 操作手册

## 当前先做什么

正式 `ds-r0-v1` 已验收，协议已冻结，R0 已在后台训练，见 [实时进度与当前操作](R0_训练已启动与操作说明.md)。现在不要重复启动 R0；C 可获取正式协议，准备后续模型复评与反馈采集。

当前代码已实现数据验收、协议冻结、FB/RD/UC 选样、双模型训练封装、模型包、固定验证/最终测试评估、计时、准入检查和账本绘图。旧包已有真实 1 轮双模型联调产物，正式 R0 和七条主账仍未生成，不能混写。

## 环境与入口

在仓库根目录打开 PowerShell。不要直接使用系统默认 Python 3.7。

```powershell
$env:PYTHONUTF8 = '1'
$pythonB = '.\.venv-b\Scripts\python.exe'
& $pythonB -m receipt_b --help
& $pythonB -m pytest -q
& $pythonB -m receipt_b envcheck --probe
```

全新电脑或需要重装本项目环境时运行：

```powershell
.\scripts\setup_b.ps1 -OcrCpuOnly
.\scripts\prepare_assets.ps1
```

安装只针对 `.venv-b`；Python 与工具缓存放在 `.cache`。当前采用 CUDA 11.8 的 PyTorch 2.6.0 / torchvision 0.21.0 使用 RTX 4060，OCR 使用 PaddlePaddle 3.3.1 CPU。官方 Paddle GPU 索引在本次安装中发生网络错误，因此先固定可复现的混合路线；OCR 仍执行真实微调，只是训练较慢。若在首次冻结前解决 GPU 下载，可用不带参数的 setup 脚本安装 Paddle GPU 3.2.2，并同步把 `training_runtime.ocr_device` 改为 `gpu:0`。没有可用 GPU 的电脑可使用 `setup_b.ps1 -CpuOnly`，并在首次冻结前将两个训练设备都改为 `cpu`。整个对照实验中保持设备与依赖一致。

`prepare_assets.ps1` 下载的只是共用初始预训练权重和固定 PaddleOCR v3.7.0 源码，不是小票微调成果。来源和首次摘要写在 `weights/pretrained-manifest.json`。PaddleOCR 上游源码是稀疏检出，不提交到本仓库。

本机中文路径触发了 Paddle C++ 导出接口的目录错误，已通过实际模型图检查定位并修复。入口会在运行期间将项目临时映射到空闲英文盘符，并在退出时移除**该别名**；文件仍保存在原目录。生成的 OCR YAML 里可能出现临时盘符，应使用本项目入口执行训练/导出，而非在映射已移除后手动运行那份 YAML。C 的模型目录放在同一项目内或使用纯英文路径。

## 首次冻结前定稿的参数

- 明确各成员交接责任；可用成员代号/账号记录来源，不必收集三人实名或手填日期。
- C 能否收集真实反馈：能则保留 `strategy_branch=FB`，否则首次冻结前改为 UC。
- 初始划分 24/6/120、每轮每组 20 张、三个轮次，以及候选/测试真值隔离。
- 固定 YOLO/OCR 训练超参、字典、最大行长、阈值与相同金额规则。
- 在 `configs/experiment.json` 填入定稿的五项 `deployment_gate` 阈值。`signoff` 只是可选备注，可空或省略，程序不会因此拒绝冻结，也不会替别人填写同意记录。协议自动记录创建时间和代码提交。

修改代码/配置后先提交到 Git，再冻结。`freeze` 要求工作区干净，并将数据身份、权重摘要、配置和代码提交一起记录；不要在一个实验中途改协议或原地覆盖旧快照。

## R0：真实数据验收与训练

A 当前提供的旧 `b_cold_start_v000` 已单独完成 ZIP/YOLO/OCR 读入检查，不能直接当作 `ds-r0`。双方最终口径见 [给 A 的最终确认](给成员A_数据契约最终确认与预标注接口_v1.md)。首张原图/标注可先用 `validate-sample --image ... --annotation ...` 检查，无需完整数据快照。

```powershell
& $pythonB -m receipt_b validate --snapshot data/snapshots/ds-r0-v1/snapshot.json
& $pythonB -m receipt_b freeze --snapshot data/snapshots/ds-r0-v1/snapshot.json --out outputs/protocol.json

# 可先使用新的独立输出目录检查转换产物，不执行训练。
& $pythonB -m receipt_b train --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol outputs/protocol.json --branch R0 --round 0 --out runs/R0-preflight --dry-run

# 正式训练另外使用新目录；YOLO和OCR都从同一份各自预训练权重重新开始。
& $pythonB -m receipt_b train --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol outputs/protocol.json --branch R0 --round 0 --out runs/R0 --device 0 --ocr-device cpu
& $pythonB -m receipt_b bundle --run runs/R0 --out models/R0 --with-onnx
```

CPU 路线在首次冻结前修改 `training_runtime`，命令使用 `--device cpu --ocr-device cpu`。同一个正式对照实验中保持运行条件一致；不能只给某个分支增加训练轮次或从上一轮 best 权重继续训练。省略两个设备参数时会直接使用冻结配置。

`runs/R0/prepared` 可检查两种训练格式：YOLO `images/labels/data.yaml`，以及 OCR 行裁图与制表符分隔的列表。请与 A 共同抽查反投影框和对应文字。`run.json` 只有双模型训练和 OCR 导出成功后才变为 `trained`；失败会保留真实日志与 `failed` 状态。

## 固定验证集、完整流水线计时和 C 的准入

```powershell
& $pythonB -m receipt_b evaluate --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol outputs/protocol.json --out outputs/validation/R0-torch
& $pythonB -m receipt_b benchmark --bundle models/R0 --snapshot data/snapshots/ds-r0-v1/snapshot.json --protocol outputs/protocol.json --out outputs/validation/R0-torch-benchmark.json
& $pythonB -m receipt_b gate --metrics outputs/validation/R0-torch/metrics.json --benchmark outputs/validation/R0-torch-benchmark.json --protocol outputs/protocol.json --out outputs/validation/R0-admission.json
```

计时默认 Torch 检测器和 OCR 都在 CPU、4 线程下进行；同时包含图片读取/摘要/解码、检测、OCR、金额规则，不包括 HTTP 传输和 JSON 落盘。先预热，再逐图多次计时，记录原始耗时和 P50/P95。与 C 的答辩电脑不同时，不能直接宣称两台机器的时延可比。

AP50 使用固定低置信度下限的全体检测结果、IoU=0.5 和 101 点插值；端到端、金额与错误分布使用服务工作阈值。OCR 严格整行准确率和 CER 始终在可读**真值行框裁图**上单独计算。端到端准确率定义为正确检测且整行文字完全正确的可读真值行比例，另给 precision/F1；不要把它和 OCR 单模块准确率混写。

## 三轮选样与两条独立累积分支

首轮由 C 收集 R0 在候选原图上的真实纠错，再将反馈文件放在本地受控目录：

```powershell
& $pythonB -m receipt_b select --protocol outputs/protocol.json --branch FB --round 1 --events data/feedback/R0_events.jsonl --out outputs/selections/FB1.json
& $pythonB -m receipt_b select --protocol outputs/protocol.json --branch RD --round 1 --out outputs/selections/RD1.json
```

把两份选样 JSON 发给 A，再让 A 审核并分别给出 `ds-fb1`、`ds-rd1`。之后训练命令与 R0 相同，但分别使用对应快照、branch、round 和累计 selections：

```powershell
& $pythonB -m receipt_b train --snapshot data/snapshots/ds-fb1/snapshot.json --protocol outputs/protocol.json --branch FB --round 1 --selections outputs/selections/FB1.json --out runs/FB1 --device 0 --ocr-device cpu
& $pythonB -m receipt_b train --snapshot data/snapshots/ds-rd1/snapshot.json --protocol outputs/protocol.json --branch RD --round 1 --selections outputs/selections/RD1.json --out runs/RD1 --device 0 --ocr-device cpu
```

第 2 轮选样传 `--previous outputs/selections/FB1.json`，第 3 轮传 `--previous outputs/selections/FB1.json outputs/selections/FB2.json`。随机组同理。训练的 `--selections` 则包含到当前轮为止的全部选样文件。累计 train 数量是 24/44/64/84，各轮 val 始终 6。

FB2 使用 FB1 预测的真实反馈，FB3 使用 FB2；不是拿 R0 的历史反馈一直排名。组内不重复，组间自然重叠允许。FB 没有 20 张真实反馈时会明确报错。

如果首次协议选择 UC，用 `predict-pool --bundle models/R0 --snapshot ... --out outputs/R0-pool.jsonl` 生成完整候选预测，再用 `select --branch UC --round 1 --predictions outputs/R0-pool.jsonl ...`。后续使用对应 UC 上一轮模型，图表与论文统一称“不确定性选样”。

## 全部模型冻结后才统一最终测试

```powershell
& $pythonB -m receipt_b finalize-test --protocol outputs/protocol.json --bundles models/R0 models/FB1 models/RD1 models/FB2 models/RD2 models/FB3 models/RD3 --out outputs/final-test-lock.json
```

UC 实验替换三个 FB 名称。现在才请 A 开放独立 `ds-test`，其测试清单原始摘要必须匹配最早的锁。

```powershell
& $pythonB -m receipt_b evaluate --bundle models/R0 --snapshot data/snapshots/ds-test/snapshot.json --protocol outputs/protocol.json --split test --final-lock outputs/final-test-lock.json --out outputs/test/R0-torch
& $pythonB -m receipt_b benchmark --bundle models/R0 --snapshot data/snapshots/ds-test/snapshot.json --protocol outputs/protocol.json --split test --final-lock outputs/final-test-lock.json --out outputs/test/R0-torch-benchmark.json
& $pythonB -m receipt_b record --run runs/R0/run.json --metrics outputs/test/R0-torch/metrics.json --benchmark outputs/test/R0-torch-benchmark.json --out reports/evolution-test.csv
```

依次对其余六版运行。固定最终测试结果，不用它选超参/阈值或决定轻量化方案。逐图预测和 GT 裁图 OCR 结果保存在各输出目录，历史包可用同一命令重放评估。

## 轻量化与图表

用同一模型包增加 `--backend onnx`，在**相同 CPU/线程、相同图片、相同阈值**下分别运行 evaluate/benchmark，保存到新目录。必须比较完整 YOLO+OCR 的质量、时延和权重体积；ONNX 的导出成功不等于加速成功。

七条真实主账生成后：

```powershell
& $pythonB -m receipt_b report --ledger reports/evolution-test.csv --out reports/figures-final
```

生成两组质量曲线、错误分布、精度时延散点和同轮策略差。表中没有实测的字段保持空白；标注分钟数从 A 的真实记录填入 `record --annotation-minutes ...`，不能用计划值代替。单个随机种子的差异不应写成统计显著因果结论。

## 截图留痕

详见 [截图与证据说明](../evidence/README.md)。`scripts/capture_evidence.py` 会执行真实命令、保存完整原始日志/结构化记录，再对本地记录页面截图。生成的图明确标注含义及适用范围，不是伪造终端界面。

正式训练时同样包住 train/evaluate/benchmark 命令并使用新的证据 ID；保留开始/结束时间、输出路径和模型/数据版本。暂不要对包含真实小票全文的日志或画面直接公开分享。

初始模型图的非成果验证可用 `python scripts/smoke_runtime.py` 重放：只用合成文字图执行真实图导出/推理，不读取 CORD 或测试集。`python scripts/check_training_entry.py` 检查固定上游训练入口的依赖和帮助参数；这不等于训练已经完成。

## 资料与实现依据

- [Ultralytics 自定义训练](https://docs.ultralytics.com/modes/train/)、[ONNX 导出](https://docs.ultralytics.com/modes/export/)
- [PaddleOCR 识别模型训练、评估和导出](https://www.paddleocr.ai/v3.4.1/en/version3.x/module_usage/text_recognition.html)
- [当前固定的 PaddleOCR v3.7.0 源码](https://github.com/PaddlePaddle/PaddleOCR/tree/b03f46425e8ff4442b268ce449e3eef758146cd4)，实际配置路径为 `configs/rec/PP-OCRv4/en_PP-OCRv4_mobile_rec.yml`
- [PaddlePaddle Windows 安装](https://www.paddlepaddle.org.cn/documentation/docs/en/install/pip/windows-pip_en.html)、[PyTorch 历史版本安装](https://pytorch.org/get-started/previous-versions/)
