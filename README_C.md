# C 成员服务骨架

这是成员 C 在 B 的真实模型包到位前可以独立联调的服务骨架。当前默认使用 `MockReceiptModel`，它只验证 API、持久化、反馈去重、队列、部署切换和回滚流程，不产生真实识别结果。

## 启动

```bash
python -m venv .venv-c
.venv-c/Scripts/pip install -r requirements-c.txt
.venv-c/Scripts/python -m uvicorn service.app:app --reload
```

默认数据保存在 `service/data/`。设置 `C_SERVICE_DATA` 可更换位置，设置 `C_ADMIN_TOKEN` 后模型管理接口需要 `X-Admin-Token`。

## 接口

- `GET /health`
- `POST /predict`，multipart 字段 `file`，可选 `sample_id`
- `POST /feedback`
- `GET /queue`
- `POST /models/switch`
- `POST /models/rollback`
- `GET /feedback/export`

## 接入 B

将 `service/model_adapter.py` 中的 `MockReceiptModel` 替换为 B 的 `receipt_b.pipeline.ReceiptModel` 适配器。外部 API 和 SQLite 数据契约保持不变。真实模型接入后仍需补充 B 的固定验证集准入检查、预热检查和模型包摘要核验。
