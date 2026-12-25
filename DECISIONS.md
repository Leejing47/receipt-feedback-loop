# 技术决策记录

核查时间：2026-12-25 UTC。仅把已经体现在代码、快照或成员明确确认的做法记为“已定”；提案和待联调设计单列，不把建议写成决议。新决策要附生效版本、理由、备选方案和验证依据，并及时更新本文件。

## 已定并已实施

### D-01 固定 CORD v2 来源与样本身份

- **决定：**公开数据使用 `naver-clova-ix/cord-v2` revision `7f0115a4b758a71d6473b8d085751692da2fef98`；冷启动 train 24、val 6，pool 120，官方 test 100 隔离。
- **理由：**固定来源和清单，便于数据版本与模型复现；同一张小票不跨划分。
- **替代：**每轮重抽样或用测试图补训练会破坏公平对照及锁定测试。没有实施。
- **证据：**`docs/data/split_v1.json`、`data/snapshots/ds-r0-v1/snapshot.json`、B 的结构验收文件。

### D-02 文本行与可读性口径

- **决定：**`text_line-v1` 一框对应一条文字行。可读行保框、准确转录并标 `legible=true`；自然不可读的真实文字行保框，空文字且 `legible=false`；不可逆人工打码块、噪声和分隔线不标为可读文字。训练、验证、回流和测试使用同一规则。
- **理由：**保证 YOLO 检测与 OCR 分母定义一致，不把人工遮盖区猜成原文。
- **替代：**直接照搬 CORD `valid_line`；同批 30 图原始 471 行与复核版 587 行有覆盖差异，因此测试在冻结前逐图复核。
- **证据：**`docs/data/text_line_v1_scope.md`、`label_studio/review_config.xml`、正式 R0 的 587 可读行与锁定测试的 1325 可读/1 不可读行。

### D-03 Label Studio 作为外部服务

- **决定：**任务、预测、提交标注和导出通过 Label Studio 公开 REST API；项目数据库不由本项目直接读写。项目 1/2/3 分别用于冷启动、二次复核、锁定测试；项目 4 独立用于反馈回流复核，当前仍空。
- **理由：**明确接口边界、保留平台记录并方便重放。
- **替代：**直接写平台数据库或把用户反馈直接当训练真值，不采用。
- **证据：**`scripts/local_label_studio.py`、`scripts/prepare_a_review_project.py`、`scripts/prepare_a_locked_test_review.py`、`scripts/audit_a_test_review_export.py`。**项目 3 图片 storage 修复仍未提交；项目 2 目前复用项目 1 图片目录，其依赖在迁移后待核查。**

### D-04 测试锁与金额真值

- **决定：**100 张固定 test 在看正式模型成绩前逐图复核并冻结；最终 `samples.jsonl` 的原始字节 SHA256 为 `b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27`。金额只取原图可确认的最终应付 Total；未知为 JSON `null`，不删除图、不用 0、小计、付款额或找零代替。当前 94 张有金额真值，6 张未知。
- **理由：**防止测试标签随模型表现变化，且保持金额准确率分母可追溯。
- **替代：**以原 CORD 缺字段数直接推定分母为 95，或直接使用未复核的 `valid_line`，均未采用。
- **证据：**本机 `data/snapshots/locked-test-v1/`、`scripts/freeze_a_locked_test_v1.py`、`docs/evidence/A_r0_test_lock_summary.md`；B 的确认文件仅收到锁摘要，没有测试内容。

### D-05 正式 R0 与联调权重分离

- **决定：**正式数据版本为 `ds-r0-v1`，A 经受控渠道交付 B，pool 无真值；Git 不提交原图、测试标签、权重或令牌。B 的 `C-INTEGRATION-v000-e1` 明确标为 `integration_only`，只供 C 工程联调，不作为正式 R0、准入或三轮对照成果。
- **理由：**避免旧一轮兼容训练检查点冒充课程正式实验，也防止测试与候选真值泄漏。
- **替代：**把兼容模型直接上线或把数据、密钥入 Git，未采用。
- **证据：**本机正式快照、B 的验收文件；B 分支 `artifacts/c-integration-v000-e1/manifest.json` 的 `formal_r0_available=false`、`formal_protocol_available=false`。

### D-06 反馈必须保留独立原始事件

- **决定：**C 分支将每次独立反馈保存为原始事件，聚合队列行只用于 UI；幂等重试不增加独立事件。同一图片的多个独立错误上报在导出时仍保留多行。
- **理由：**B 的反馈选样需要区分独立用户事件和重试，不能把 21 张图/22 次事件压成 21 条原始反馈。
- **替代：**只导出合并后的队列行会丢失事件数，已在 C 分支修正。
- **证据：**C 分支 `service/storage.py`、`service/app.py`、`tests/test_service.py`；目前合成 21 图/22 事件测试通过的记录不是实际候选反馈。

### D-07 A→C 候选池只交原图与身份摘要

- **决定：**从 B 已验收的 `ds-r0-v1` 中按 `usage=pool` 精确筛选 120 张候选图，ZIP 内只放原图和仅有 `sample_id`、相对图片路径、`image_sha256` 的清单；原图以稳定 ID 命名。交接走组内私有渠道，不进 Git。
- **理由：**C 需要同一固定候选池图片产生真实识别和反馈，B 需要图片哈希核对身份；C 不需要预先取得任何候选真值。
- **替代：**把整个 R0 包直接交给反馈采集端会同时暴露 train/val 标注与不必要的内容；从原始 CORD 再抽样又可能偏离 B 已冻结的候选身份。均未采用。
- **证据：**`scripts/package_a_c_pool_v1.py`、`docs/A_C候选池交接_v1.md`；本机 ZIP 121 条目 CRC 和 120 张图片逐个 SHA256 核对通过。C 的 `../给A_候选池核验与反馈回流接口修复回传_v1.md` 报告已接收并全部核验通过；A 未在 C 机器重跑。

### D-08 反馈回流与冻结项目隔离

- **决定：**在 A 本机 Label Studio 公开 API 建立独立项目 4“CORD v2 反馈回流复核 v1”，使用 `label_studio/review_config.xml`。项目 1/2/3 的已提交冷启动和锁定测试任务不接受 C 的新反馈。
- **理由：**避免真实反馈和旧预测混入已冻结标注/测试项目；同一行框和可读性控件可继续由 A 人工复核。
- **替代：**直接向项目 2/3 导入回流任务可能改变既有统计与测试隔离，不采用。
- **证据：**`scripts/prepare_a_feedback_project.py` 连续运行分别报告 `newly_created=true`、`false`，项目 ID 均为 4，任务数为 0；真实 C 推送尚未执行。

## 提案或待确认，尚未生效

### P-01 正式实验协议和准入阈值

B 提议 FB 对 RD、种子 2026、每轮 20 张、三轮，YOLO11n 40 epochs/960，英文 PP-OCRv4 30 epochs；五门槛建议 0.70、0.80、0.60、0.80、P95 20,000 ms。C 机器 CPU 4 线程负责正式部署评测。**这仍是提案**：B 分支 `configs/experiment.json` 的 A/B/C 签名空白、五阈值为 `null`，未有正式 `outputs/protocol.json`，不能替人签名或按提案数值写成已达标结果。若首轮无法取得至少 20 张不同候选图的真实有误反馈，需在首次冻结前由三人决定改 UC；不能训练中途换策略。

### P-02 跨机图片传输与真实推送

C 代码计划通过公开 API 向 A 的项目 4 新建任务并附旧预测，但跨机可达的 Label Studio 地址、C 原图 URL、Token 配置和真实导出尚未联调。A 已在主机网络下拉取并只读核对 `7580920` 的任务 ID、幂等及预标注状态修改；16 项测试通过是 C 的回传结果，A 未重跑。令牌只能放 C 本地环境变量，不能进仓库或截图。已建项目和 C 自测均不代表真实反馈链路完成。

### P-03 本机图片挂载修复的持久化

项目 3 图片 404 已定位为缺少项目级 local-files storage。本机经公开 API 补挂载后请求返回 200；`scripts/prepare_a_locked_test_review.py` 的对应修改和 `scripts/diagnose_local_image.py` 仍未提交。后续应审核、验证项目 2 是否同样需要挂载，再决定如何提交。不能将一次本机成功推断为所有机器已修复。
