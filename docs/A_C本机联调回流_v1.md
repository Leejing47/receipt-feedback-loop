# A/C 本机联调回流记录 v1

两位成员不在同一地点，原 A/C 局域网地址双向超时。为了验证实际代码链路，A 在自己的电脑另建 **C 分支独立工作树** `../receipt-feedback-loop-c-local`（`888a2b8`）和 B 分支只读工作树 `../receipt-feedback-loop-b-local`（`e711694`）；C 服务只监听 `127.0.0.1:8000`，A 的 Label Studio 在本机 `127.0.0.1:8080`。这验证的是 **A 电脑上的 B/C 代码集成**，不是 C 电脑跨机推送，也不证明正式模型性能。

## 已执行且可核对

1. C 分支的 `requirements-c.txt` 安装后 `import service.app` 报 `ModuleNotFoundError: PIL`；本地 `.venv-c` 额外安装 `Pillow 11.3.0` 后导入成功。C 应在自己的分支补全该依赖；A 未修改 C 业务代码。
2. C 服务以 `R0-mock` 启动，`GET /health` 返回 `service=ok`、模型 ready、`label_studio.configured=true`。B 的 `receipt_b.label_studio` 从只读 B 工作树经 `PYTHONPATH` 导入；不用正式训练权重。
3. A 从正式 pool 原图取 `cord_train_0009.png`，SHA256 `0422ba24bb9491b49c2f0e9e39379d6adb32792633519ef884bcc8baf8d98936`。`POST /predict` 返回 `pred-23238a1438cc4cca9e583ae0709535ce`、`R0-mock`、0 行（Mock 结果），图片地址在本机返回 HTTP 200、1,964,317 字节。
4. `POST /feedback` 以上述预测创建 `missing_box` 联调事件，ID `feedback-14e9962b2e1443929cd2f3a7a2267874`。`POST /queue/{id}/push` 返回 `pushed=true`、任务 **161**、`prediction_status=attached`、`prediction_attached=true`；第二次同样推送返回 `duplicate=true`，仍为任务 161。
5. A 通过 Label Studio 公开 API 读取项目 4：当前 **1** 个任务，任务 161 的 `feedback_id`、`sample_id`、图片 SHA256、模型版本正确；旧预测数 **1**、人工标注数 **0**。无令牌摘要保存在本机 Git 忽略文件 `data/handoffs/a_c_local_integration_task161_audit.json`。
6. C `GET /queue` 返回 `pending=0`、`pushed=1`、`reviewed=0`、`retry=0`；`GET /feedback/export?official_only=true` 返回 `count=0`，Mock 事件未进入正式反馈导出。

## 尚未完成

- A 的浏览器尚未登录 Label Studio，任务 161 的界面截图和人工复核提交仍待完成；API 记录不能冒充人工已复核。
- 复核后 API 导出、与 C 反馈事件核对、新数据快照尚未完成。
- Mock 没有检测框，其“旧预测已附上”是空预测结构，不是 PaddleOCR 智能预标注的效果，也不计正式 R0/FB 数据或评估。
- `127.0.0.1` 只在 A 电脑有效；如未来要由 C 电脑直接调用 A 的服务，仍需解决异地网络，不可把本次本机联调写成跨机互通。

下一步：A 在本机浏览器打开 `http://127.0.0.1:8080/projects/4/data?tab=2&task=161`，确认原图可见，保存截图并通知用户；实际复核后提交，再通过公开 API 导出核对。截图与审计中不包含令牌。
