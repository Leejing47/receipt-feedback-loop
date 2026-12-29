# 发给 B、C 的协作消息（复制后按组员姓名修改）

## 发给 B

> 我负责 A。30 张冷启动小票已在 Label Studio 人工提交，并通过 API 导出正式 `b_cold_start_v000` 包：24 张训练、6 张验证，597 个文本行。包内有 YOLO `data.yaml`/图像/标签和 PaddleOCR 裁图/`train.txt`/`val.txt`。我会通过组内私有渠道发你 79,385,036 字节的 `b_cold_start_v000.zip`，请核对 SHA256 `052a21ab69c0f92c937418cc4fb23ef3c224fea395476eeb3f47e29047221ec7`，不要从 Git 下载原图。候选池 120 张和官方 test 100 张仍隔离。请给我你的 YOLO 预标注后端权重/推理 JSON、训练数据读取结果、首版训练配置及最迟完成时间。每轮反馈组与随机组各补 20 张的预算也请确认。

## 发给 C

> 我负责 A。Label Studio 冷启动任务将用公开 API 导入，样本字段为 `sample_id`、`planned_split`、`dataset_version`，标注为 `text_line` 框和逐框文字。请确认服务反馈要给我的字段：`prediction_id`、`image_sha256`、`model_version`、`error_type`、`corrected_text`、`idempotency_key`。我会提供任务导入/导出封装和 task ID 映射；你负责错误上报去重、队列状态和将反馈推送至标注队列。请给我一份你希望使用的反馈 JSON 样例和本地服务接口地址。

## 三人共同确认

1. 固定数据版本与类别：YOLO 单类 `text_line`；OCR 以同一文本行框裁图；总额缺失真值单列。
2. 冷启动 30 张，候选池 120 张，两组每轮各 20 张，三轮。B 的选样名单先冻结，A 再揭开并复核标签。
3. 官方测试集不用于训练、选模型、调参或量化校准；评估脚本与模型冻结后统一跑。
4. 所有模型版本指向数据版本、训练配置摘要和代码提交；C 的部署版本指向模型包摘要。
