"""将 C 导出的正式批 R0 反馈事件校验后导入 A 本机 Label Studio 项目 4。

默认只做离线校验（dry-run），不连接 Label Studio、不创建任务；确认通过后加 --apply。

用法：
  python scripts/import_a_feedback_batch.py --events <R0_official_events.jsonl> --batch-id FB1
  python scripts/import_a_feedback_batch.py --events <R0_official_events.jsonl> \
      --predictions <R0_prediction_snapshot.jsonl> --batch-id FB1 --apply

输入契约：
- events：C 的 /feedback/export?model_version=R0&official_only=true&include_correct=false
  导出的原始事件 JSONL，UTF-8、无 BOM、LF、一行一事件。
- predictions：可选，C 导出的旧预测快照 JSONL（按 prediction_id 唯一）。暂按 C 服务
  现有 receipt-prediction-v1 payload 形状解析：一行一预测，含 prediction_id、width、height、
  lines；lines 每项含像素 bbox [x1,y1,x2,y2]、text、det_confidence、rec_confidence。
  若 C 实际导出字段不同，只需调整 build_ls_prediction() 与校验入口。
- 原始事件与预测快照只在本机读取，审计写到 Git 忽略的 data/audits/；脚本不记录 Token。

不做的事：不改 C 的队列状态、不判定 FB1 入选、不生成数据快照；A 在项目 4 复核后才可进快照。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import uuid
from datetime import datetime, timezone
from pathlib import Path

from local_label_studio import ROOT, api, local_env, paged


PROJECT_ID = 4
PROJECT_TITLE = "CORD v2 反馈回流复核 v1"
CONFIG = ROOT / "label_studio" / "review_config.xml"
POOL_MANIFEST = ROOT / "data" / "handoffs" / "a_to_c_pool_v1" / "pool_images.jsonl"
IMAGES = ROOT / "datasets" / "a_v0" / "candidate_images_v001" / "images"
LOCAL_IMAGE_DIR = "candidate_images_v001/images"
AUDITS = ROOT / "data" / "audits"

MODEL_VERSION = "R0"
# 默认参数为 local-gpu-v1 运行时 R0（2026-12-26 B 验收的 GPU 批次）；
# 旧 CPU 协议批次需显式传入 --protocol-sha256 / --bundle-sha256。
PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
BUNDLE_SHA256 = "ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c"
ERROR_TYPES = ("total_amount", "missing_box", "wrong_box", "wrong_text")
FB1_MIN_DISTINCT_CANDIDATES = 20

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
AMOUNT_RE = re.compile(r"^[0-9]+(?:\.[0-9]{1,2})?$")
REQUIRED_EVENT_STRINGS = (
    "feedback_id",
    "prediction_id",
    "idempotency_key",
    "sample_id",
    "model_version",
    "image_sha256",
    "protocol_sha256",
    "created_at",
    "error_type",
)


class Issues:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as stream:
        header = stream.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"{path.name} 不是可读取的 PNG")
    return struct.unpack(">II", header[16:24])


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def relative_display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def read_jsonl_strict(path: Path, label: str, issues: Issues) -> tuple[list[tuple[int, dict]], dict]:
    """读取 UTF-8/LF JSONL，尽量收集格式问题而不是在第一条错误处退出。"""
    meta: dict = {"path": str(path), "bytes": 0, "sha256": None, "line_count": 0, "record_count": 0}
    if not path.is_file():
        issues.error(f"{label}: 文件不存在 {path}")
        return [], meta
    raw = path.read_bytes()
    meta["bytes"] = len(raw)
    meta["sha256"] = sha256_bytes(raw)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        issues.error(f"{label}: 不是合法 UTF-8（{exc}）")
        return [], meta
    if text.startswith("\ufeff"):
        issues.error(f"{label}: 文件带 UTF-8 BOM，契约要求无 BOM")
        text = text[1:]
    if "\r" in text:
        issues.error(f"{label}: 含 CR 字符，契约要求 LF-only JSONL")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        issues.error(f"{label}: 文件为空")
        return [], meta
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    meta["line_count"] = len(lines)
    rows: list[tuple[int, dict]] = []
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            issues.error(f"{label}: 第 {lineno} 行为空行")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            issues.error(f"{label}: 第 {lineno} 行不是合法 JSON（{exc}）")
            continue
        if not isinstance(obj, dict):
            issues.error(f"{label}: 第 {lineno} 行不是 JSON 对象")
            continue
        rows.append((lineno, obj))
    meta["record_count"] = len(rows)
    return rows, meta


def load_pool(issues: Issues) -> dict[str, dict]:
    if not POOL_MANIFEST.is_file():
        issues.error(f"pool 清单不存在：{POOL_MANIFEST}")
        return {}
    pool: dict[str, dict] = {}
    for lineno, line in enumerate(POOL_MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            issues.error(f"pool 清单第 {lineno} 行非法：{exc}")
            continue
        sample_id = row.get("sample_id")
        image_sha256 = row.get("image_sha256")
        if not isinstance(sample_id, str) or not isinstance(image_sha256, str) or not SHA256_RE.match(image_sha256):
            issues.error(f"pool 清单第 {lineno} 行缺少 sample_id/image_sha256")
            continue
        if sample_id in pool:
            issues.error(f"pool 清单 sample_id 重复：{sample_id}")
            continue
        pool[sample_id] = row
    if len(pool) != 120:
        issues.warn(f"pool 清单应有 120 张，实际读取 {len(pool)} 张")
    return pool


def verify_image(sample_id: str, expected_sha: str, issues: Issues, cache: dict) -> dict | None:
    if sample_id in cache:
        info = cache[sample_id]
        if info.get("error"):
            issues.error(f"sample {sample_id}: {info['error']}")
            return None
        return info
    image = IMAGES / f"{sample_id}.png"
    if not image.is_file():
        info = {"error": f"本机原图不存在 {relative_display(image)}"}
        cache[sample_id] = info
        issues.error(f"sample {sample_id}: {info['error']}")
        return None
    file_sha = sha256_file(image)
    if file_sha != expected_sha:
        info = {"error": f"本机原图 SHA256 {file_sha} 与 pool 清单 {expected_sha} 不一致"}
        cache[sample_id] = info
        issues.error(f"sample {sample_id}: {info['error']}")
        return None
    try:
        width, height = png_dimensions(image)
    except ValueError as exc:
        info = {"error": str(exc)}
        cache[sample_id] = info
        issues.error(f"sample {sample_id}: {info['error']}")
        return None
    info = {"sha256": file_sha, "width": width, "height": height, "path": image}
    cache[sample_id] = info
    return info


def check_event(
    ev: dict,
    lineno: int,
    pool: dict[str, dict],
    image_cache: dict,
    issues: Issues,
) -> None:
    prefix = f"events 第 {lineno} 行"
    for key in REQUIRED_EVENT_STRINGS:
        if not isinstance(ev.get(key), str) or not ev[key].strip():
            issues.error(f"{prefix}: 缺少非空字符串字段 {key}")

    feedback_id = ev.get("feedback_id")
    if isinstance(feedback_id, str) and feedback_id:
        prefix = f"{prefix}（feedback_id={feedback_id}）"

    if ev.get("model_version") not in (None, "") and ev.get("model_version") != MODEL_VERSION:
        issues.error(f"{prefix}: model_version 必须为 {MODEL_VERSION}，实际 {ev.get('model_version')!r}")

    protocol = ev.get("protocol_sha256")
    if isinstance(protocol, str) and protocol and protocol != PROTOCOL_SHA256:
        issues.error(f"{prefix}: protocol_sha256 与冻结协议摘要不一致")

    bundle = ev.get("bundle_sha256")
    if bundle is None:
        issues.warn(f"{prefix}: 缺少 bundle_sha256，无法核对 R0 包摘要")
    elif bundle != BUNDLE_SHA256:
        issues.error(f"{prefix}: bundle_sha256 与 R0 包不一致，实际 {bundle!r}")

    image_sha = ev.get("image_sha256")
    if isinstance(image_sha, str) and image_sha and not SHA256_RE.match(image_sha):
        issues.error(f"{prefix}: image_sha256 不是 64 位小写十六进制")

    created_at = ev.get("created_at")
    if isinstance(created_at, str) and created_at:
        try:
            parsed = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                issues.error(f"{prefix}: created_at 缺少时区")
        except ValueError:
            issues.error(f"{prefix}: created_at 不是合法 ISO8601 时间：{created_at!r}")

    error_type = ev.get("error_type")
    if isinstance(error_type, str) and error_type and error_type not in ERROR_TYPES:
        issues.error(f"{prefix}: error_type={error_type!r} 不在四类错误中")

    corrected = ev.get("corrected_text")
    if not isinstance(corrected, str):
        issues.error(f"{prefix}: corrected_text 必须是字符串")
    elif error_type == "total_amount":
        if not corrected or not AMOUNT_RE.match(corrected):
            issues.error(f"{prefix}: total_amount 的 corrected_text 必须是纯 ASCII 十进制数字（最多两位小数、无千分位/货币符号），实际 {corrected!r}")
    elif not corrected:
        issues.warn(f"{prefix}: error_type={error_type} 的 corrected_text 为空，复核时需由 A 对照原图判定")

    if "correct" in ev and ev.get("correct") is not False:
        issues.error(f"{prefix}: 正式反馈导出要求 correct=false，实际 {ev.get('correct')!r}")
    elif "correct" not in ev:
        issues.warn(f"{prefix}: 缺少 correct=false 字段")

    if "review_status" in ev and ev.get("review_status") != "pending":
        issues.error(f"{prefix}: 新批事件 review_status 应为 pending，实际 {ev.get('review_status')!r}")
    elif "review_status" not in ev:
        issues.warn(f"{prefix}: 缺少 review_status=pending 字段")

    if ev.get("label_studio_task_id") is not None:
        issues.error(f"{prefix}: label_studio_task_id 非空，事件可能已推过 Label Studio，拒绝重复导入")

    sample_id = ev.get("sample_id")
    if isinstance(sample_id, str) and sample_id:
        if sample_id not in pool:
            issues.error(f"{prefix}: sample_id={sample_id} 不在 A 冻结的候选 pool 清单中")
        else:
            pool_sha = pool[sample_id]["image_sha256"]
            if isinstance(image_sha, str) and image_sha != pool_sha:
                issues.error(f"{prefix}: image_sha256 与 pool 清单不一致")
            verify_image(sample_id, pool_sha, issues, image_cache)


def finite_number(value: object, name: str, low: float | None = None, high: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} 必须是数字")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} 必须是有限数字")
    if low is not None and number < low:
        raise ValueError(f"{name}={number} 小于 {low}")
    if high is not None and number > high:
        raise ValueError(f"{name}={number} 大于 {high}")
    return number


def positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} 必须是正整数")
    return value


def unwrap_prediction(row: dict) -> dict:
    """兼容 C 可能给出的包装：顶层直接展开，或 prediction/payload 嵌套。"""
    if "lines" in row:
        return row
    for key in ("prediction", "payload"):
        nested = row.get(key)
        if isinstance(nested, dict):
            return {**nested, **row}
    return row


def build_ls_prediction(event: dict, pred: dict, width: int, height: int) -> dict:
    """把旧预测转换为 Label Studio /api/predictions 的 result 结构（与 B 的转换格式一致）。"""
    version = pred.get("model_version") or event["model_version"]
    if version != event["model_version"] or version != MODEL_VERSION:
        raise ValueError(f"model_version 不一致（pred={version!r}, event={event['model_version']!r}）")
    if pred.get("sample_id") not in (None, event["sample_id"]):
        raise ValueError(f"sample_id 不一致（pred={pred.get('sample_id')!r}, event={event['sample_id']!r}）")
    if pred.get("image_sha256") not in (None, event["image_sha256"]):
        raise ValueError("image_sha256 与事件不一致")
    if pred.get("protocol_sha256") not in (None, PROTOCOL_SHA256):
        raise ValueError("protocol_sha256 与冻结协议摘要不一致")
    if pred.get("bundle_sha256") not in (None, BUNDLE_SHA256):
        raise ValueError("bundle_sha256 与 R0 包不一致")
    lines = pred.get("lines")
    if not isinstance(lines, list):
        raise ValueError("缺少 lines 列表（零检测也必须是 []）")
    identity = pred.get("sample_id") or pred.get("prediction_id") or event["sample_id"]
    if not isinstance(identity, str) or not identity:
        raise ValueError("缺少 sample_id/prediction_id，无法绑定预测区域")

    results: list[dict] = []
    scores: list[float] = []
    for index, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ValueError(f"lines[{index}] 不是对象")
        box = line.get("bbox")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError(f"lines[{index}].bbox 必须是像素 [x1,y1,x2,y2]")
        x1, y1, x2, y2 = [finite_number(value, f"lines[{index}].bbox") for value in box]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"lines[{index}].bbox 越界或为空（width={width}, height={height}）")
        text = line.get("text")
        if not isinstance(text, str):
            raise ValueError(f"lines[{index}].text 必须是字符串")
        detection = finite_number(line.get("det_confidence"), f"lines[{index}].det_confidence", 0, 1)
        recognition = finite_number(line.get("rec_confidence"), f"lines[{index}].rec_confidence", 0, 1)
        region_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{version}/{identity}/{index}/{line.get('line_id', index)}").hex[:12]
        base = {
            "id": region_id,
            "to_name": "image",
            "original_width": width,
            "original_height": height,
            "image_rotation": 0,
        }
        results.append({
            **base,
            "from_name": "label",
            "type": "rectanglelabels",
            "score": detection,
            "value": {
                "x": 100 * x1 / width,
                "y": 100 * y1 / height,
                "width": 100 * (x2 - x1) / width,
                "height": 100 * (y2 - y1) / height,
                "rotation": 0,
                "rectanglelabels": ["text_line"],
            },
        })
        results.append({
            **base,
            "from_name": "transcription",
            "type": "textarea",
            "score": recognition,
            "value": {"text": [text]},
        })
        scores.append(min(detection, recognition))
    return {
        "model_version": version,
        "result": results,
        "score": sum(scores) / len(scores) if scores else 0.0,
    }


def validate_predictions_for_events(
    prediction_rows: list[tuple[int, dict]] | None,
    events: list[tuple[int, dict]],
    image_cache: dict,
    issues: Issues,
) -> dict[str, dict]:
    """返回 feedback_id -> 待附加到任务的 LS prediction payload（不含 task）。"""
    if prediction_rows is None:
        issues.warn("未提供 --predictions：本轮只导入任务，不附旧预测（C 若已导出预测快照，建议一并提供）")
        return {}
    by_prediction_id: dict[str, tuple[int, dict]] = {}
    for lineno, raw in prediction_rows:
        pred = unwrap_prediction(raw)
        prediction_id = pred.get("prediction_id")
        if not isinstance(prediction_id, str) or not prediction_id.strip():
            issues.error(f"predictions 第 {lineno} 行缺少非空 prediction_id")
            continue
        if prediction_id in by_prediction_id:
            issues.error(f"predictions 第 {lineno} 行 prediction_id 重复：{prediction_id}")
            continue
        by_prediction_id[prediction_id] = (lineno, pred)

    payloads: dict[str, dict] = {}
    used_prediction_ids: set[str] = set()
    for lineno, ev in events:
        prediction_id = ev.get("prediction_id")
        feedback_id = ev.get("feedback_id")
        if not isinstance(prediction_id, str) or not isinstance(feedback_id, str) or not feedback_id:
            continue
        entry = by_prediction_id.get(prediction_id)
        if entry is None:
            issues.error(f"events 第 {lineno} 行（feedback_id={feedback_id}）的 prediction_id={prediction_id} 在预测快照中不存在")
            continue
        used_prediction_ids.add(prediction_id)
        pred_lineno, pred = entry
        prefix = f"predictions 第 {pred_lineno} 行（prediction_id={prediction_id}）"
        try:
            info = image_cache.get(ev.get("sample_id"))
            if not info or info.get("error"):
                # 原图错误已在事件校验中记录；这里无法继续转换
                continue
            width = pred.get("width")
            height = pred.get("height")
            if width is None and height is None:
                width, height = info["width"], info["height"]
            else:
                width = positive_int(width, "width")
                height = positive_int(height, "height")
                if (width, height) != (info["width"], info["height"]):
                    raise ValueError(f"width/height=({width},{height}) 与本机原图 ({info['width']},{info['height']}) 不一致")
            payloads[feedback_id] = build_ls_prediction(ev, pred, width, height)
        except ValueError as exc:
            issues.error(f"{prefix}: {exc}")

    unused = sorted(set(by_prediction_id) - used_prediction_ids)
    if unused:
        issues.warn(f"预测快照有 {len(unused)} 条未被本批事件引用：{', '.join(unused[:5])}{' 等' if len(unused) > 5 else ''}")
    return payloads


def validate_selection(
    selection_path: Path,
    selection_sha256: str | None,
    image_map_path: Path | None,
    events: list[tuple[int, dict]],
    image_cache: dict,
    issues: Issues,
) -> dict | None:
    """核对 B 冻结清单和图片摘要映射与 events/predictions 的身份一致。"""
    if not selection_path.is_file():
        issues.error(f"selection: 文件不存在 {selection_path}")
        return None
    raw = selection_path.read_bytes()
    actual_sha = sha256_bytes(raw)
    if selection_sha256 and actual_sha != selection_sha256.lower():
        issues.error(f"selection 文件 SHA256 {actual_sha} 与预期 {selection_sha256} 不一致")
    try:
        selection = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        issues.error(f"selection: 不是合法 UTF-8 JSON（{exc}）")
        return None
    selected = selection.get("selected_ids")
    if not isinstance(selected, list) or not all(isinstance(s, str) and s for s in selected):
        issues.error("selection: selected_ids 必须是字符串列表")
        return None
    if len(selected) != len(set(selected)):
        issues.error("selection: selected_ids 有重复")
    event_by_sid = {ev.get("sample_id"): ev for _, ev in events}
    if set(selected) != set(event_by_sid) or len(selected) != len(events):
        missing = sorted(set(selected) - set(event_by_sid))
        extra = sorted(set(event_by_sid) - set(selected))
        issues.error(f"selection 与 events 样本集合不一致：selection missing={missing} extra={extra}")
    reasons = selection.get("reasons") or {}
    for sid in selected:
        ev = event_by_sid.get(sid)
        reason = reasons.get(sid) or {}
        if ev is None:
            continue
        if reason.get("feedback_ids") and ev.get("feedback_id") not in reason["feedback_ids"]:
            issues.error(f"selection: {sid} 的 feedback_id 不在 FB1.json 冻结清单中")
        if reason.get("error_types") and ev.get("error_type") not in reason["error_types"]:
            issues.error(f"selection: {sid} 的 error_type 与 FB1.json 不一致")
        if reason.get("independent_event_count") not in (None, 1):
            issues.warn(f"selection: {sid} 独立事件数非 1：{reason.get('independent_event_count')}")

    map_meta = None
    if image_map_path is not None:
        rows, meta = read_jsonl_strict(image_map_path, "image_map", issues)
        map_meta = meta
        by_sid = {}
        for lineno, row in rows:
            sid = row.get("sample_id")
            if not isinstance(sid, str) or not sid:
                issues.error(f"image_map 第 {lineno} 行缺少 sample_id")
                continue
            if sid in by_sid:
                issues.error(f"image_map 第 {lineno} 行 sample_id 重复：{sid}")
                continue
            by_sid[sid] = row
        if set(by_sid) != set(selected):
            issues.error("image_map 样本集合与 selection 不一致")
        for sid, row in by_sid.items():
            ev = event_by_sid.get(sid)
            if ev is None:
                continue
            for key in ("image_sha256", "prediction_id", "feedback_id", "error_type",
                        "corrected_text", "protocol_sha256", "bundle_sha256", "model_version"):
                if row.get(key) != ev.get(key):
                    issues.error(f"image_map: {sid} 的 {key} 与事件不一致")
            info = image_cache.get(sid)
            if info and not info.get("error"):
                if row.get("width") != info["width"] or row.get("height") != info["height"]:
                    issues.error(f"image_map: {sid} 的尺寸与本机原图不一致")
                if row.get("image_sha256") != info["sha256"]:
                    issues.error(f"image_map: {sid} 的 image_sha256 与本机原图不一致")
    return {
        "selection_sha256": actual_sha,
        "selection_schema_version": selection.get("schema_version"),
        "branch": selection.get("branch"),
        "round": selection.get("round"),
        "model_version": selection.get("model_version"),
        "protocol_sha256": selection.get("protocol_sha256"),
        "selected_count": len(selected),
        "selected_ids_order": selected,
        "image_map": map_meta,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="校验并导入 C 正式批 R0 反馈事件到 A 本机 Label Studio 项目 4")
    parser.add_argument("--events", required=True, type=Path, help="R0_official_events.jsonl 路径")
    parser.add_argument("--predictions", type=Path, default=None, help="可选：预测快照 JSONL 路径")
    parser.add_argument("--selection", type=Path, default=None, help="可选：B 冻结清单 FB1.json 路径")
    parser.add_argument("--selection-sha256", default=None, help="可选：B 回报的 FB1.json SHA256")
    parser.add_argument("--image-map", type=Path, default=None, help="可选：R0_image_digest_map.jsonl 路径")
    parser.add_argument("--batch-id", default=None, help="批次代号（如 FB1）；默认取 events 文件名")
    parser.add_argument("--expect-sha256", default=None, help="可选：来源方回报的 events 文件 SHA256，用于核对文件一致")
    parser.add_argument("--expect-count", type=int, default=None, help="可选：来源方回报的事件行数")
    parser.add_argument("--protocol-sha256", default=PROTOCOL_SHA256, help="冻结协议摘要（默认 local-gpu-v1 R0）")
    parser.add_argument("--bundle-sha256", default=BUNDLE_SHA256, help="前序模型 bundle 摘要（默认 local-gpu-v1 R0）")
    parser.add_argument("--min-distinct-samples", type=int, default=FB1_MIN_DISTINCT_CANDIDATES,
                        help="报告 FB1 门槛用的不同候选图下限（默认 20；仅提示，不阻止导入）")
    parser.add_argument("--apply", action="store_true", help="真正写入 Label Studio 项目 4；不加则只做 dry-run")
    parser.add_argument("--report", type=Path, default=None, help="审计 JSON 输出路径；默认 apply 时写 data/audits/")
    return parser.parse_args()


def build_report(args: argparse.Namespace, batch_id: str) -> dict:
    issues = Issues()
    event_rows, events_meta = read_jsonl_strict(args.events, "events", issues)
    if args.expect_sha256 is not None:
        if events_meta["sha256"] != args.expect_sha256.lower():
            issues.error(f"events 文件 SHA256 {events_meta['sha256']} 与 C 回报 {args.expect_sha256} 不一致")
    if args.expect_count is not None and events_meta["record_count"] != args.expect_count:
        issues.error(f"events 事件数 {events_meta['record_count']} 与预期 {args.expect_count} 不一致")

    pool = load_pool(issues)
    image_cache: dict = {}
    event_ids: dict[str, int] = {}
    idempotency_keys: dict[str, int] = {}
    sample_counts: dict[str, int] = {}
    error_counts: dict[str, int] = {}
    created_times: list[datetime] = []
    valid_images = 0

    for lineno, ev in event_rows:
        check_event(ev, lineno, pool, image_cache, issues)
        feedback_id = ev.get("feedback_id")
        if isinstance(feedback_id, str) and feedback_id:
            if feedback_id in event_ids:
                issues.error(f"events 第 {lineno} 行 feedback_id 重复：{feedback_id}（首次见第 {event_ids[feedback_id]} 行）")
            else:
                event_ids[feedback_id] = lineno
        key = ev.get("idempotency_key")
        if isinstance(key, str) and key:
            if key in idempotency_keys:
                issues.error(f"events 第 {lineno} 行 idempotency_key 重复：{key}（首次见第 {idempotency_keys[key]} 行）")
            else:
                idempotency_keys[key] = lineno
        sample_id = ev.get("sample_id")
        if isinstance(sample_id, str) and sample_id:
            sample_counts[sample_id] = sample_counts.get(sample_id, 0) + 1
            if pool.get(sample_id) and ev.get("image_sha256") == pool[sample_id]["image_sha256"]:
                valid_images += 1
        error_type = ev.get("error_type")
        if isinstance(error_type, str) and error_type:
            error_counts[error_type] = error_counts.get(error_type, 0) + 1
        created = ev.get("created_at")
        if isinstance(created, str):
            try:
                parsed = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if parsed.tzinfo is not None:
                    created_times.append(parsed)
            except ValueError:
                pass

    multi = {sample: count for sample, count in sample_counts.items() if count > 1}
    if multi:
        issues.warn(f"{len(multi)} 张候选图有多条反馈事件（同候选多条只算 1 张不同候选图）：{', '.join(sorted(multi)[:5])}{' 等' if len(multi) > 5 else ''}")

    prediction_rows: list[tuple[int, dict]] | None = None
    predictions_meta: dict | None = None
    if args.predictions is not None:
        prediction_rows, predictions_meta = read_jsonl_strict(args.predictions, "predictions", issues)

    prediction_payloads = validate_predictions_for_events(prediction_rows, event_rows, image_cache, issues)

    selection_meta = None
    if args.selection is not None:
        selection_meta = validate_selection(
            args.selection, args.selection_sha256, args.image_map, event_rows, image_cache, issues
        )

    distinct_samples = len(sample_counts)
    min_distinct = max(1, args.min_distinct_samples)
    report = {
        "kind": "a_feedback_project4_batch_import_v1",
        "schema_version": 1,
        "generated_at": utc_now(),
        "mode": "apply" if args.apply else "dry_run",
        "batch_id": batch_id,
        "policy": {
            "project_id": PROJECT_ID,
            "project_title": PROJECT_TITLE,
            "model_version": MODEL_VERSION,
            "protocol_sha256": PROTOCOL_SHA256,
            "bundle_sha256": BUNDLE_SHA256,
            "error_types": list(ERROR_TYPES),
            "fb1_min_distinct_candidates": min_distinct,
        },
        "inputs": {
            "events": {**events_meta, "expect_sha256": args.expect_sha256, "expect_count": args.expect_count},
            "predictions": predictions_meta,
            "selection": selection_meta,
        },
        "summary": {
            "event_count": len(event_rows),
            "distinct_sample_count": distinct_samples,
            "sample_events_with_verified_image": valid_images,
            "error_type_counts": error_counts,
            "created_at_min": min(created_times).isoformat() if created_times else None,
            "created_at_max": max(created_times).isoformat() if created_times else None,
            "prediction_rows": 0 if prediction_rows is None else len(prediction_rows),
            "events_with_valid_old_prediction": len(prediction_payloads),
            "fb1_threshold_satisfied": distinct_samples >= min_distinct,
            "fb1_distinct_candidate_gap": max(0, min_distinct - distinct_samples),
            "fb1_note": "同候选多条事件只算 1 张不同候选图；样例事件不计入 FB1；门槛满足也不等于 B 已冻结 FB1。",
        },
        "validation": {
            "passed": not issues.errors,
            "errors": issues.errors,
            "warnings": issues.warnings,
        },
        "apply": {
            "performed": False,
            "note": "dry-run：未连接 Label Studio，未创建任务或预测。",
        },
    }
    return {"report": report, "events": event_rows, "prediction_payloads": prediction_payloads, "issues": issues}


def ensure_local_image_storage(settings: dict) -> None:
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={PROJECT_ID}")
    image_root = str(IMAGES.resolve())
    if not any(item.get("path") == image_root for item in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": PROJECT_ID,
            "title": "feedback-candidate-pool-images",
            "path": image_root,
            "synchronizable": False,
        })


def find_task_id_by_feedback_id(settings: dict, feedback_id: str) -> int | None:
    for task in paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100"):
        if (task.get("data") or {}).get("feedback_id") == feedback_id:
            return int(task["id"])
    return None


def extract_single_task_id(response: object) -> int | None:
    if isinstance(response, list):
        if len(response) == 1 and isinstance(response[0], dict):
            value = response[0].get("id") or response[0].get("task_id")
            return int(value) if value is not None else None
        if len(response) != 1:
            raise RuntimeError(f"Label Studio import 返回列表长度 {len(response)}，预期 1")
        return None
    if isinstance(response, dict):
        task_count = response.get("task_count")
        if task_count is not None and int(task_count) != 1:
            raise RuntimeError(f"Label Studio import 返回 task_count={task_count}，预期 1")
        task_ids = response.get("task_ids")
        if isinstance(task_ids, list):
            if len(task_ids) == 1 and task_ids[0] is not None:
                return int(task_ids[0])
            if len(task_ids) > 1:
                raise RuntimeError(f"Label Studio import 返回 {len(task_ids)} 个 task_ids，预期 1")
            return None
        value = response.get("id") or response.get("task_id")
        if value is not None:
            return int(value)
    return None


def apply_batch(report: dict, events: list[tuple[int, dict]], prediction_payloads: dict[str, dict]) -> bool:
    """把已通过离线校验的事件写入项目 4。返回是否全部成功。"""
    settings = local_env()
    try:
        project = api(settings, "GET", f"/api/projects/{PROJECT_ID}/")
        if project.get("title") != PROJECT_TITLE:
            raise RuntimeError(f"项目 {PROJECT_ID} 标题为 {project.get('title')!r}，不是预期反馈复核项目")
        if project.get("label_config", "").strip() != CONFIG.read_text(encoding="utf-8").strip():
            raise RuntimeError(f"项目 {PROJECT_ID} 的 label_config 与 {relative_display(CONFIG)} 不一致，停止导入")
        ensure_local_image_storage(settings)
        existing_tasks = paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100")
    except Exception as exc:
        report["apply"] = {"performed": False, "note": f"预检查 Label Studio 失败，未做任何改动：{type(exc).__name__}: {exc}"}
        return False

    task_count_before = len(existing_tasks)
    existing_by_feedback: dict[str, dict] = {}
    for task in existing_tasks:
        data = task.get("data") or {}
        feedback_id = data.get("feedback_id")
        if not isinstance(feedback_id, str) or not feedback_id:
            continue
        if feedback_id in existing_by_feedback:
            report["apply"] = {
                "performed": False,
                "note": f"项目 4 内已存在重复 feedback_id={feedback_id} 的任务，停止导入，请先人工清理",
            }
            return False
        existing_by_feedback[feedback_id] = task

    # 先检查已有任务是否与本批事件身份一致，避免误改/误复用
    conflicts = []
    for _, ev in events:
        existing = existing_by_feedback.get(ev["feedback_id"])
        if existing is None:
            continue
        data = existing.get("data") or {}
        if data.get("sample_id") != ev["sample_id"] or data.get("image_sha256") != ev["image_sha256"]:
            conflicts.append(f"feedback_id={ev['feedback_id']} 的已有任务 sample_id/image_sha256 与事件不一致")
    if conflicts:
        report["apply"] = {"performed": False, "note": "已有任务冲突，未做任何改动：" + "；".join(conflicts)}
        return False

    tasks_report: list[dict] = []
    runtime_errors: list[str] = []
    newly_imported = 0
    reused = 0
    predictions_attached = 0
    task_ids: dict[str, int] = {}

    for _, ev in events:
        feedback_id = ev["feedback_id"]
        sample_id = ev["sample_id"]
        existing = existing_by_feedback.get(feedback_id)
        if existing is not None:
            task_id = int(existing["id"])
            action = "reused"
            reused += 1
        else:
            data = dict(ev)
            if ev.get("image"):
                data["source_image_url"] = ev["image"]
            data["image"] = f"/data/local-files/?d={LOCAL_IMAGE_DIR}/{sample_id}.png"
            try:
                response = api(settings, "POST", f"/api/projects/{PROJECT_ID}/import?return_task_ids=true", [{"data": data}])
                task_id = extract_single_task_id(response)
                if task_id is None:
                    task_id = find_task_id_by_feedback_id(settings, feedback_id)
                if task_id is None:
                    raise RuntimeError("import 响应无可用 task id，且按 feedback_id 回查未找到任务")
                action = "created"
                newly_imported += 1
            except Exception as exc:
                runtime_errors.append(f"feedback_id={feedback_id}: 创建任务失败 {type(exc).__name__}: {exc}")
                break
        task_ids[feedback_id] = task_id

        prediction_status = "not_provided"
        payload = prediction_payloads.get(feedback_id)
        if payload is not None:
            try:
                task_now = api(settings, "GET", f"/api/tasks/{task_id}/")
                existing_predictions = task_now.get("predictions") or []
                if existing_predictions:
                    prediction_status = "already_present"
                else:
                    api(settings, "POST", "/api/predictions", {"task": task_id, **payload})
                    checked = api(settings, "GET", f"/api/tasks/{task_id}/")
                    if not (checked.get("predictions") or []):
                        raise RuntimeError("附加旧预测后任务仍无 predictions")
                    prediction_status = "attached"
                    predictions_attached += 1
            except Exception as exc:
                runtime_errors.append(f"feedback_id={feedback_id}: 附加旧预测失败 {type(exc).__name__}: {exc}")
                prediction_status = "failed"

        tasks_report.append({
            "feedback_id": feedback_id,
            "sample_id": sample_id,
            "prediction_id": ev["prediction_id"],
            "error_type": ev["error_type"],
            "task_id": task_id,
            "action": action,
            "old_prediction": prediction_status,
        })

    try:
        task_count_after = len(paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100"))
    except Exception:
        task_count_after = None
    report["apply"] = {
        "performed": True,
        "project_id": PROJECT_ID,
        "project_task_count_before": task_count_before,
        "project_task_count_after": task_count_after,
        "newly_imported_count": newly_imported,
        "reused_existing_count": reused,
        "predictions_attached_count": predictions_attached,
        "runtime_errors": runtime_errors,
        "tasks": tasks_report,
        "note": "复核前不得进入训练快照；本脚本不改 C 队列状态。",
    }
    return not runtime_errors


def default_report_path(batch_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", batch_id).strip("_") or "batch"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return AUDITS / f"a_fb_import_{safe}_{stamp}.json"


def main() -> None:
    global PROTOCOL_SHA256, BUNDLE_SHA256
    args = parse_args()
    PROTOCOL_SHA256 = args.protocol_sha256
    BUNDLE_SHA256 = args.bundle_sha256
    batch_id = args.batch_id or args.events.stem
    result = build_report(args, batch_id)
    report = result["report"]
    issues: Issues = result["issues"]

    if args.apply and not issues.errors:
        apply_ok = apply_batch(report, result["events"], result["prediction_payloads"])
    else:
        apply_ok = False
        if args.apply:
            report["apply"] = {"performed": False, "note": "离线校验未通过，未连接 Label Studio、未创建任何任务。"}

    report_path = args.report
    if report_path is None and args.apply:
        report_path = default_report_path(batch_id)
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        report["report_path"] = relative_display(report_path)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if issues.errors:
        raise SystemExit(1)
    if args.apply and not apply_ok:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
