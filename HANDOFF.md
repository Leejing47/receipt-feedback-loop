# 项目交接与启动说明

核查时间：2026-12-25 UTC。先读 [AGENTS.md](AGENTS.md)、[PROGRESS.md](PROGRESS.md)、[DECISIONS.md](DECISIONS.md)。本文件记录可从现有代码和本机文件核对的状态；B/C 分支中的运行结果有各自证据，但本次未在 A 的环境重跑 B/C 全套测试。

## 当前停留的环节

**A 的冷启动数据、正式 `ds-r0-v1` 与锁定测试集已形成；B 已验收 R0 数据包；正式实验协议尚未签署和冻结，正式 R0 训练尚未开始。C 的在线服务和 B 的旧检查点联调已跑通，但真实候选池反馈、真实 Label Studio 回流、后续三轮选样及新数据快照尚未开始。** GitHub 预发布 `b-c-integration-v000-e1` 的 `artifact_purpose=integration_only`，不能写成正式 R0 或上线模型。

这是一个多分支项目，不能只看当前工作区来断言 B/C 没有实现：

| 位置 | 本次核到的提交 | 内容与限制 |
| --- | --- | --- |
| 本机 `feat/a-data-foundation` | 业务代码基线 `bc83af5` | A 数据/Label Studio/版本脚本；本次另提交交接文档，有两处未提交代码改动，见下文 |
| `origin/feat/b-training-experiments` | `e711694` | `receipt_b/`、训练/评估/协议/选样/打包工具；正式配置签名为空、门槛为空 |
| `origin/feat/c-feedback-api` | `4d76466` | `service/`、FastAPI/网页/反馈事件导出/切换回滚；真实 Label Studio 未联调 |
| `origin/main` | `1b1f4d2` | 仅项目初始化；A/B/C 工作尚未合并，不能从 `main` 启动完整系统 |
| 标签 `b-c-integration-v000-e1` | `4ba0bc0` | 旧一轮兼容训练模型的联调发行物；不是正式 R0 |

远端分支提交号是本次 `git fetch` 后读取的时点状态，新会话开始应重新核对。A/B/C 代码不能直接假定已在同一个分支；合并前注意工作区未提交改动。

## 架构与数据边界

1. A：CORD v2 固定 revision `7f0115a4b758a71d6473b8d085751692da2fef98`；`text_line-v1` 标注范围；Label Studio 只经公开 REST API 交互。R0 为 24 train、6 val、120 pool，train/val 合计 587 个可读框。生成器见 `scripts/build_a_r0_v1.py`、`scripts/release_a_r0_v1.py`。
2. B：`receipt_b` 负责 YOLO11n、英文 PP-OCRv4 微调、相同预算的反馈/随机选样、版本验证、指标/计时、准入与 Torch/ONNX。正式配置由 A/B/C 确认后在 B 分支冻结。提案在 B 分支 `configs/experiment.proposal-v1.json`；当前 `configs/experiment.json` 的三方签名与五个门槛仍空。
3. C：`service/` 负责图片识别网页、反馈原始事件、去重合并、队列、Label Studio 推送、部署切换/回滚。C 的 `README_C.md` 给出安装和接口。当前真实模型接入只证明 `integration_only` 联调；C 的 Label Studio 客户端在假客户端测试通过，尚未用 A 的真实回流项目实测。
4. 数据流：原图 → B 模型预测 → C 页面反馈/事件/队列 → Label Studio 新任务和旧预测 → A 复核 → API 导出 → 新数据快照 → B 同预算训练/评估 → C 准入/切换/回滚。**反馈文本不是训练真值，必须经 A 复核。**

数据、权重、`.env`、证据图片在 Git 忽略目录或受控交接，不要将测试图片/逐图标注/金额表提前交给 B/C。A 的测试锁清单在本机 `data/snapshots/locked-test-v1/samples.jsonl`，SHA256 为 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`；只有七模型与最终评估方案冻结后才交付内容。A 的汇总证据见 [A_r0_test_lock_summary.md](docs/evidence/A_r0_test_lock_summary.md)。

## 本机路径、启动与验证

仓库根目录：`C:\Users\MR\Desktop\人工智能大作业\receipt-feedback-loop`。以下命令均从该目录执行；不要输出 `.env` 的令牌。

```powershell
# A 的 Label Studio；若未运行，前台启动后访问 http://127.0.0.1:8080
& .\.venv\Scripts\python.exe scripts\local_label_studio.py start

# 检查项目 3 的一张本地测试图是否能经公开图片接口读取
& .\.venv\Scripts\python.exe scripts\diagnose_local_image.py

# 查当前分支和未提交改动；不要直接切换到 B/C 分支覆盖它们
git status --short --branch
git branch -a
```

本机正式 R0：`data/snapshots/ds-r0-v1/` 与 `data/snapshots/ds-r0-v1.zip`（320,685,635 字节；ZIP SHA256 `541ff8b165b9a7a372cae4f428375f60f1fa23aaf4ca00f12463d069cf335d36`）。B 的[验收文件](../给成员A_ds-r0-v1_验收结果.md)记录了实际 `receipt_b validate` 退出码 0、状态 `validated`。本次也读取了本机 `snapshot.json` 并重新核对 ZIP/测试清单 SHA256；未重建或修改冻结数据。

Label Studio 本机项目：1 为冷启动 30 图，2 为第二轮可读性复核 30 图，3 为锁定测试逐图复核 100 图。A 截图在本机忽略目录 `evidence/A/`；`13_锁定测试集100张复核完成.png` 显示 100/100 提交。C 要接入回流时应新建独立项目，不应写入已冻结的 1/2/3 项目；项目配置与安全边界仍需和 C 对齐。

B/C 必须在各自分支或独立工作树按其说明安装运行；本机 A 分支不含 `receipt_b/`、`service/`，也没有正式 R0 权重。B 的实际启动/训练命令见其 `docs/B_操作手册.md`，C 的启动命令见其 `README_C.md`。不要用旧联调包的空检测或低阈值性能代替正式准入数据。

## 本次已知问题与未提交状态

- `git status` 显示 **`scripts/prepare_a_locked_test_review.py` 已修改**、**`scripts/diagnose_local_image.py` 未跟踪**。前者为项目 3 补本地图片目录挂载，后者检查图片接口。此前图片接口 404；补挂载后在服务运行时返回 `200 image/png`、338392 字节。**代码仍未提交**；服务现在是否仍在运行要重新测，不能把一次 200 当持续在线。不要为了整理文档替用户提交或丢弃这两处改动。
- `scripts/prepare_a_review_project.py` 未创建项目 2 自己的本地图片 storage。项目 2 复用项目 1 的同一批图片及同一账号，因此项目 1 的 storage 目前可能覆盖这些图片；若迁移或删除项目 1 挂载，项目 2 的图片访问需重验。本次未在服务运行时验证项目 2，不能写成已确认故障。
- 仓库旧 `README.md`、`docs/A_金额与不可读行复核状态.md`、`docs/A_R0_v1构建与测试锁待办.md`、`docs/evidence/A_报告配图清单.md` 含已过时的“待冻结/旧包”描述。以本文件和 [PROGRESS.md](PROGRESS.md) 的核查时点为准；后续应清理旧文档或显著标记其历史性。
- C 的真实 Label Studio 推送、图片 URL 可达性、任务字段/预测后端格式、API 导出回流均未端到端验证。C 的合成反馈事件修复已在其分支提交，**不能把合成 21 图/22 事件当成真实线上回流**。
- 预标注纠错与纯人工计时原始表、数据版本/交接/AI 协作表目前只有表头；没有可报告的严格计时对照。未见正式 R0、三轮 FB/RD、七模型账本、最终测试指标和正式轻量化对照成果。

## 下一位 Codex 直接执行的第一条任务

**制作 A→C 的“120 张候选池纯图片交接包”。** 从已冻结的 `data/snapshots/ds-r0-v1/samples.jsonl` 精确筛选 `usage=pool`，只复制对应 120 张 `images/` 原图，另写 `sample_id`、相对图片路径、`image_sha256` 清单；逐张核对哈希、ID 唯一和总数。包内禁止出现 `annotations/`、文字、金额、框、train/val/test 图或标签。输出放 Git 忽略目录，先留在本机供用户私下转交 C；**不要未经授权直接向他人发送或上传**。执行前先读本文件、`PROGRESS.md`、`DECISIONS.md`，核对 `git status` 并保护上述未提交改动。完成后按 `AGENTS.md` 更新三份文档中的实际状态。

后续依次：与 C 约定独立回流项目和可访问图片 URL → 一次真实反馈到 Label Studio 并复核导出 → 构建首轮增量快照；同时完成计时对照和表格；三人对实验协议、签名和准入阈值作真实确认。具体待办见 [PROGRESS.md](PROGRESS.md)。
