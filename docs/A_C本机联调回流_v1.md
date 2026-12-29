# A/C 本机联调回流记录 v1

两位成员不在同一地点，原 A/C 局域网地址双向超时。为了验证实际代码链路，A 在自己的电脑另建 **C 分支独立工作树** `../receipt-feedback-loop-c-local`（`888a2b8`）和 B 分支只读工作树 `../receipt-feedback-loop-b-local`（`e711694`）；C 服务只监听 `127.0.0.1:8000`，A 的 Label Studio 在本机 `127.0.0.1:8080`。这验证的是 **A 电脑上的 B/C 代码集成**，不是 C 电脑跨机推送，也不证明正式模型性能。

## 已执行且可核对

1. C 分支的 `requirements-c.txt` 安装后 `import service.app` 报 `ModuleNotFoundError: PIL`；本地 `.venv-c` 额外安装 `Pillow 11.3.0` 后导入成功。C 应在自己的分支补全该依赖；A 未修改 C 业务代码。
2. C 服务以 `R0-mock` 启动，`GET /health` 返回 `service=ok`、模型 ready、`label_studio.configured=true`。B 的 `receipt_b.label_studio` 从只读 B 工作树经 `PYTHONPATH` 导入；不用正式训练权重。
3. A 从正式 pool 原图取 `cord_train_0009.png`，SHA256 `0422ba24bb9491b49c2f0e9e39379d6adb32792633519ef884bcc8baf8d98936`。`POST /predict` 返回 `pred-23238a1438cc4cca9e583ae0709535ce`、`R0-mock`、0 行（Mock 结果），图片地址在本机返回 HTTP 200、1,964,317 字节。
4. `POST /feedback` 以上述预测创建 `missing_box` 联调事件，ID `feedback-14e9962b2e1443929cd2f3a7a2267874`。`POST /queue/{id}/push` 返回 `pushed=true`、任务 **161**、`prediction_status=attached`、`prediction_attached=true`；第二次同样推送返回 `duplicate=true`，仍为任务 161。
5. A 通过 Label Studio 公开 API 读取项目 4：当前 **1** 个任务，任务 161 的 `feedback_id`、`sample_id`、图片 SHA256、模型版本正确；旧预测数 **1**、人工标注数 **0**。无令牌摘要保存在本机 Git 忽略文件 `data/handoffs/a_c_local_integration_task161_audit.json`。
6. C `GET /queue` 返回 `pending=0`、`pushed=1`、`reviewed=0`、`retry=0`；`GET /feedback/export?official_only=true` 返回 `count=0`，Mock 事件未进入正式反馈导出。
7. 初次在浏览器打开任务 161 时，C 的 `/uploads/...` GET 返回 200 但没有 `Access-Control-Allow-Origin`，Label Studio 页面报图片加载失败。A 核对原 C 上传图与本地正式 pool 图 SHA256 完全一致后，运行 `scripts/repair_a_feedback_task_image.py 161`：通过公开 API 给项目 4 挂载 A 的候选图目录、把任务 `data.image` 改成同源 `/data/local-files/?d=candidate_images_v001/images/cord_train_0009.png`，并保留 `data.source_image_url`。同源图经鉴权 GET 返回 `200 image/png`、1,964,317 字节；Edge 刷新后小票原图可见，旧预测与 0 标注状态未变。重复运行修复脚本结果相同。
8. A 界面截图已保存在忽略目录 `evidence/A/14_反馈回流任务161原图可见.jpg`（1280×752），画面显示项目/任务 161、`R0-mock` 旧预测标签和原图。此截图证明任务可查看，**不证明人工已复核或正式模型识别成功**。
9. 用户在 Label Studio 界面提交任务 161 后，A 通过公开 API 读到 **1 条 annotation、36 个结果项**，按 region ID 组成 **12 个文本行框**，每个都有 `label`、`legibility`、`transcription` 三种结果；本次 12 行均填了文字、均选择可读。这证明字段结构完整，不等于已独立核验转写逐字准确。已保存 `evidence/A/15_反馈回流任务161人工提交完成.jpg`。
10. A 调用 `GET /api/projects/4/export?exportType=JSON&ids[]=161`，仅导出任务 161；私有完整结果在 Git 忽略文件 `data/handoffs/a_c_local_integration_task161_export.json`，SHA256 `42b0c1efde8bd345ecf3812466c0b263f3cce8df18ed2f4b2cbe5e8a1e2307c7`。导出里 `feedback_id`、原图 SHA256 与 C 事件一致，原 C 图片 URL 保留。项目列表截图 `evidence/A/16_反馈回流项目1任务1提交1预测.jpg` 显示 Tasks 1/1、Submitted annotations 1、Predictions 1。
11. A 在导出核对后调用本机 C `POST /queue/{feedback_id}/review`，返回 `reviewed=true`；`GET /queue` 为 `pending=0`、`pushed=0`、`reviewed=1`、`retry=0`。汇总证据见 `docs/evidence/A_feedback_local_integration_summary.json`。

## 尚未完成

- 用户已提交任务 161 的人工标注，但逐字转写和每个框的正确性尚未经过第二人独立质量复核；不能把“已提交”写成“已独立验收”。
- 本次已完成 API 导出与 C 事件身份核对；**不创建正式增量数据快照**，因为该事件来自 `R0-mock`，不满足正式实验协议。
- Mock 没有检测框，其“旧预测已附上”是空预测结构，不是 PaddleOCR 智能预标注的效果，也不计正式 R0/FB 数据或评估。
- `127.0.0.1` 只在 A 电脑有效；如未来要由 C 电脑直接调用 A 的服务，仍需解决异地网络，不可把本次本机联调写成跨机互通。

11. API 导出和身份核对后，A 调用本机 C 的队列复核接口；该反馈现为 `reviewed=true`，队列计数 pending 0、pushed 0、reviewed 1。`official_only=true` 在复核前导出为 0 条；本次 Mock 事件不进入正式训练数据版本。

下一步：与 B/C 确认正式实验协议、R0 模型和真实反馈的采集方式。任务 161 的本机 Mock 联调已完成提交、API 导出与队列状态回写；需要独立核验文字准确性时，应另行逐框复核。截图与审计中不包含令牌。
