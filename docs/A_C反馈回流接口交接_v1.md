# A→C：反馈回流接口准备与待联调项 v1

本文件是 A 侧接口准备记录，**不是“真实反馈已回流”证明**。测试、冷启动、二次复核项目均保持独立。

## A 侧已完成

- 本机 Label Studio 1.22.0 使用 `http://127.0.0.1:8080`（此地址仅在 A 本机有效；C 跨机器访问需另确定可达地址）。
- 已通过公开 API 建立独立项目：ID **4**，标题“CORD v2 反馈回流复核 v1”，页面为 `http://127.0.0.1:8080/projects/4/data`。重复执行 `scripts/prepare_a_feedback_project.py` 不会重复建项；检查时任务数为 **0**。
- 标注配置沿用 `label_studio/review_config.xml`：`image` 图片、`label` 的 `text_line` 框、`transcription` 行文字、逐框 `legibility`（可读/不可读）。C 的预测结果使用的 `image` / `label` / `transcription` 控件名与前三者相符；预测本身不等于人工已复核。
- 本机项目元信息保存在 Git 忽略的 `data/handoffs/a_feedback_project_v1.json`，**不含 API Token**。

## C 分支当前存在的接口阻断

本次只读核对 `origin/feat/c-feedback-api` @ `4d76466` 的 `service/label_studio.py`：`create_task` POST 到 `/api/projects/{project_id}/import`，随后从响应读取 `id` 或 `task_id`。A 本机安装的 Label Studio 1.22.0 `data_import/api.py` 的 `sync_import` 默认响应只有 `task_count` 等统计；仅在请求加 `?return_task_ids=true` 且创建了任务时才包含 `task_ids` 数组。故当前 C 实现对本机实例可能**已建任务却报告“无 task id”**；重试还可能多建任务。此判断基于两端实际代码，真实 C→A 调用尚未执行。

请 C 在自己的分支修复并自测：请求 `/api/projects/{project_id}/import?return_task_ids=true`，检查 `task_count==1`、`len(task_ids)==1`，返回该唯一 ID；未取得任务 ID 时先按 `feedback_id` 查询已建任务再重试，避免“创建成功、响应丢失”导致重复任务。保留当前 `POST /api/predictions` 附旧预测；预标注失败要显式记录，不应把任务标成已人工复核。修复后把代码提交、测试结果和一条真实推送返回的 `label_studio_task_id` 告诉 A。

## 仍需 A/C 同机或跨机联调

1. C 当前推送 `data` 字段为 `feedback_id`、`prediction_id`、`sample_id`、`image_sha256`、`model_version`、`deployment_id`、`error_type`、`corrected_text`、`image`。A 的 XML 只直接消费 `image`，其余字段仍留在任务 `data` 中供导出追踪；真实导出需验证字段完整性。
2. C 的 `image` 是 `{C_PUBLIC_BASE_URL}/uploads/{name}`。A 的 Label Studio 浏览器必须能访问这个 URL；C 自己机器上的 `127.0.0.1:8000` 对 A 机器无效。请 C 提供可从 A 机器访问的地址或约定受控的图片转存/共享方案，再做真实推送。
3. `LABEL_STUDIO_URL`、`LABEL_STUDIO_PROJECT_ID=4`、`LABEL_STUDIO_TOKEN` 只在 C 本地环境变量配置。Token 不进 Git、交接文档或截图；A 通过私有渠道与 C 协调凭据。若 A/C 不在可互访网络，先解决可达性，不要把本机地址误写成已联通。
4. 首次真实联调按顺序保存证据：C 识别一张候选图并上报有误 → 推送生成 ID 为 4 项目的任务且附旧预测 → A 看图复核并提交 → A 用公开 API 导出、核对 `feedback_id`/图像摘要/人工标注 → **仅在复核后**纳入后续数据快照。当前以上步骤均待执行。

候选池纯图片 ZIP 已就绪，见 [A_C候选池交接_v1.md](A_C候选池交接_v1.md)；用户尚需私下发给 C 并收回哈希核验。不要把测试内容或候选真值一起发送。
