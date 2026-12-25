# 给成员 A：候选池核验与反馈回流接口修复回传（v1）

- 日期：2026-12-25
- C 分支：`feat/c-feedback-api`
- 对应你的文档：《A_C候选池交接_v1》《A_C反馈回流接口交接_v1》
- 修复提交：`7580920 Fix Label Studio task import idempotency and record preannotation status`
- 当前状态：候选池 120 张原图已收到并全部核验通过；反馈回流接口阻断已修复并自测通过；**真实推送尚未执行**，需要你先提供可达的 Label Studio 地址与私有令牌（原因见第 3 节）。

## 1. 候选池原图核验结果

| 项目 | A 交接值 | C 实测 | 结果 |
|---|---|---|---|
| ZIP 大小 | 247,755,443 字节 | 247,755,443 字节 | 一致 |
| ZIP SHA256 | `781f22f1af85c9019d4336bdbcb1a6818122e1629850d8aa8d1a5099dab2ead0` | 同左 | 一致 |
| 包内条目 | 121（120 图 + 清单） | 121 | 一致 |
| `pool_images.jsonl` 行数 | 120 | 120 | 一致 |
| `pool_images.jsonl` SHA256 | `c36ba120ac1c34a99095c9624b39e9219cff0912ebf63ab863a6cef6c4a51f28` | 同左 | 一致 |
| 逐图 `image_sha256` | 120 张 | 120/120 与清单一致，无缺失 | 通过 |

- 解压位置：C 本机忽略目录 `data/handoffs/a_to_c_pool_v1/`（`images/cord_train_xxxx.png` + `pool_images.jsonl`），未进 Git、未上传公开链接。
- 未使用任何标注真值；后续识别将按清单中的 `sample_id` 和图片 SHA256 绑定。
- 该核验只证明原图交接完成，**不代表已有真实反馈事件或已完成首轮 20 图覆盖**。

## 2. 反馈回流接口修复（对应你指出的阻断）

修改 `service/label_studio.py`，并在 `service/app.py` / `service/storage.py` 补齐预标注状态记录：

1. **导入请求带 `?return_task_ids=true`**：`POST /api/projects/{project_id}/import?return_task_ids=true`。
2. **严格校验导入响应**：Label Studio 1.22 返回 `task_count` 与 `task_ids` 时，要求 `task_count==1` 且 `len(task_ids)==1` 并返回该唯一 ID；`task_count==0` 或多于 1 条时显式抛错；兼容旧版返回任务列表的响应。
3. **按 `feedback_id` 幂等查重**：
   - 导入前先查项目已有任务，若 `data.feedback_id` 已存在直接复用其 ID（重试不重复建任务）；
   - 导入响应缺少任务 ID 或请求结果不确定（如超时/连接中断）时，先按 `feedback_id` 反查已建任务，查到则返回其 ID；查不到才抛错让队列进入 `retry`；
   - 项目任务列表通过公开 GET 接口分页读取，不触碰 Label Studio 数据库。
4. **预标注（旧预测）失败显式记录**：保留 `POST /api/predictions` 附旧预测；成功/失败与错误文本写入 `feedback` 表的 `ls_prediction_status` / `ls_prediction_error`，导出 JSONL 增加 `label_studio_prediction_status`、`label_studio_prediction_error`；任务状态保持 `pushed`（等待 A 复核），**不会自动标记 `reviewed`**。
5. **补充图片宽高**：`/predict` 对缺少有效 `width`/`height` 的预测（如 Mock）从原图读取真实像素宽高，保证 `to_label_studio_prediction` 生成合法预标注。

### 自测结果（`.\.venv-c\Scripts\python.exe -m pytest tests -q`）

- **16 passed**（原 9 项 + 新增 6 项 Label Studio 客户端 HTTP 模拟测试 + 1 项预标注失败记录测试）。
- 新增客户端测试覆盖：`return_task_ids=true` 请求与唯一 ID 校验、已有 `feedback_id` 任务复用不重复导入、响应缺任务 ID 时反查、响应丢失后重试不重复建任务、`task_count=0`/多任务报错、旧版列表响应兼容。
- 预标注测试覆盖：任务创建成功但附预测失败时记录 `failed` 与错误文本，`review_status` 仍为 `pushed`，导出可见。

## 3. 真实推送的未完成项与需要 A 配合

C 目前**无法直接调用你本机的 `http://127.0.0.1:8080`**（该地址只在 A 机器有效）；本机也未配置 `LABEL_STUDIO_URL` / `LABEL_STUDIO_TOKEN` / `LABEL_STUDIO_PROJECT_ID`，且未安装内网穿透工具。因此项目 4 目前仍是 0 任务，**C 侧不能把“真实回流”记为完成**。需要 A 提供：

1. **从 C 机器可达的 Label Studio 地址**：在 A 机器把 Label Studio 暴露到双方网络可达的位置（同一局域网/校园网地址，或用隧道将 8080 端口映射为公网 HTTPS 地址），把该 URL 告诉 C。
2. **私有渠道提供 API Token**（不要进 Git、交接文档或截图），并确认项目 ID 为 `4`、项目标题“CORD v2 反馈回流复核 v1”。
3. **图片可达方案**：C 当前推送的 `image` 为 `{C_PUBLIC_BASE_URL}/uploads/{文件名}`，A 的 Label Studio 浏览器需要能访问。可选其一：
   - A 提供可达图片共享方式（如 A 侧可读的临时共享目录/上传接口）；或
   - C 临时把本机 8000 端口通过隧道暴露为 HTTPS 前缀，配置 `C_PUBLIC_BASE_URL` 后推送，联调结束关闭。该隧道需 C 本机安装穿透客户端，当前未安装，需用户同意后配置。

### 拿到地址与令牌后 C 的执行步骤

1. 在 C 机器设置 `LABEL_STUDIO_URL`、`LABEL_STUDIO_TOKEN`、`LABEL_STUDIO_PROJECT_ID=4`、`C_PUBLIC_BASE_URL`，重启 C 服务。
2. 从候选池选一张图（如 `cord_train_0009`），通过 C 页面或 `POST /predict?sample_id=cord_train_0009` 识别，提交一条有误反馈（`POST /feedback`）。
3. `POST /queue/{feedback_id}/push`：核验返回 `label_studio_task_id`、`prediction_status=attached`，项目 4 恰好 1 条任务且带旧预测；重复 push 返回 `duplicate=true` 且不新增任务。
4. 把 `feedback_id`、`label_studio_task_id`、图片 SHA256、模型版本、部署 ID 和时间戳发给 A；由 A 在项目 4 复核、提交并用公开 API 导出，再核对 `feedback_id`/图像摘要/人工标注。
5. 说明：当前 C 本机运行的是 Mock 占位模型（正式 R0 尚未冻结协议并训练），这次若先做的是联调推送，会如实标注为联调任务，不冒充首轮正式 FB 事件；正式 FB 仍需正式 R0 与冻结协议后再采集导出。