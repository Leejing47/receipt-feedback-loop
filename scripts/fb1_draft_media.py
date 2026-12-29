"""FB1 复核草稿的图像/OCR 辅助：行裁剪、上下文、叠加图、金额裁图。"""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

IMAGES = Path("datasets/a_v0/candidate_images_v001/images")
OCR_DIR = Path("data/handoffs/a_fb1_paddleocr_predictions")
DRAFT = Path("data/audits/a_fb1_review_draft_v1")
LINE_CROPS = DRAFT / "line_crops"
LINE_CONTEXT = DRAFT / "line_context"
OVERLAYS = DRAFT / "overlays"
AMOUNT_CROPS = DRAFT / "amount_crops"
HINT_CROPS = DRAFT / "missing_hint_crops"

COLORS = {
    "auto": (31, 111, 235),
    "uncertain": (217, 119, 6),
    "reused": (5, 150, 105),
    "reused_target": (192, 38, 211),
}


def _font(size: int):
    for name in ("arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
        except OSError:
            continue
    return ImageFont.load_default()


def load_ocr_lines(sample_id: str) -> list[dict]:
    payload = json.loads((OCR_DIR / f"{sample_id}.json").read_text(encoding="utf-8"))
    res = payload["raw"]["res"]
    rows = []
    for box, text, score in zip(res["rec_boxes"], res["rec_texts"], res["rec_scores"]):
        x1, y1, x2, y2 = (float(v) for v in box)
        if x2 <= x1 or y2 <= y1 or not str(text).strip():
            # 与 preannotate_paddleocr.make_prediction 相同的退化框/空串过滤
            continue
        rows.append({"bbox": [int(round(v)) for v in box], "text": str(text), "score": float(score)})
    rows.sort(key=lambda r: (r["bbox"][1], r["bbox"][0]))
    return rows


def save_crop(image: Image.Image, box: tuple[int, int, int, int], path: Path, target_width: int | None = None,
              min_height: int | None = None) -> dict:
    x1, y1, x2, y2 = box
    crop = image.crop((x1, y1, x2, y2))
    if min_height and crop.height < min_height:
        factor = min_height / max(1, crop.height)
        crop = crop.resize((max(1, round(crop.width * factor)), min_height), Image.LANCZOS)
    if target_width and crop.width > target_width:
        factor = target_width / crop.width
        crop = crop.resize((target_width, max(1, round(crop.height * factor))), Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    crop.convert("RGB").save(path, quality=92)
    return {"width": crop.width, "height": crop.height}


def make_crops(sample_id: str, line_no: int, bbox: list[int], width: int, height: int) -> tuple[str, str]:
    with Image.open(IMAGES / f"{sample_id}.png") as image:
        img = image.convert("RGB")
        x1, y1, x2, y2 = bbox
        pad = max(2, (y2 - y1) // 12)
        line_box = (max(0, x1 - pad), max(0, y1 - pad), min(width, x2 + pad), min(height, y2 + pad))
        name = f"{sample_id}_L{line_no:02d}.jpg"
        save_crop(img, line_box, LINE_CROPS / name, min_height=56)
        margin_x = max(80, int(width * 0.35))
        margin_y = max(60, int((y2 - y1) * 1.8))
        ctx_box = (max(0, x1 - margin_x), max(0, y1 - margin_y), min(width, x2 + margin_x), min(height, y2 + margin_y))
        save_crop(img, ctx_box, LINE_CONTEXT / name, target_width=1000)
    return f"a_fb1_review_draft_v1/line_crops/{name}", f"a_fb1_review_draft_v1/line_context/{name}"


def make_overlay(sample_id: str, lines: list[dict], width: int, height: int) -> str:
    with Image.open(IMAGES / f"{sample_id}.png") as image:
        img = image.convert("RGB")
    draw = ImageDraw.Draw(img)
    font_size = max(18, width // 55)
    font = _font(font_size)
    stroke = max(2, width // 420)
    for line in lines:
        state = line["state"]
        color = COLORS[state]
        x1, y1, x2, y2 = line["bbox"]
        thick = stroke + (2 if state == "reused_target" else 0)
        draw.rectangle([x1, y1, x2, y2], outline=color, width=thick)
        label = str(line["line_no"])
        tb = draw.textbbox((0, 0), label, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pad = max(2, font_size // 8)
        ly = y1 - th - 2 * pad
        if ly < 0:
            ly = y1 + thick + 1
        lx = min(max(0, x1), max(0, width - tw - 2 * pad))
        draw.rectangle([lx, ly, lx + tw + 2 * pad, ly + th + 2 * pad], fill=color)
        draw.text((lx + pad, ly + pad - tb[1]), label, font=font, fill=(255, 255, 255))
    if img.width > 1600:
        factor = 1600 / img.width
        img = img.resize((1600, round(img.height * factor)), Image.LANCZOS)
    OVERLAYS.mkdir(parents=True, exist_ok=True)
    target = OVERLAYS / f"{sample_id}.jpg"
    img.save(target, quality=90)
    return f"a_fb1_review_draft_v1/overlays/{sample_id}.jpg"


def make_amount_crop(sample_id: str, crop_box: tuple[int, int, int, int] | None,
                     prior_lines: list[dict], total: str | int, width: int, height: int) -> tuple[str, str]:
    if crop_box is None:
        digits = re.sub(r"[^0-9]", "", str(total))
        hits = []
        for line in prior_lines:
            text = line["text"]
            normalized = re.sub(r"[^0-9]", "", text)
            lower = text.lower()
            if (normalized and normalized == digits) or "total" in lower:
                hits.append(line["bbox"])
        if not hits:
            hits = [[0, int(height * 0.55), width, int(height * 0.85)]]
        y1 = max(0, min(b[1] for b in hits) - max(40, height // 30))
        y2 = min(height, max(b[3] for b in hits) + max(70, height // 16))
        crop_box = (0, y1, width, y2)
    with Image.open(IMAGES / f"{sample_id}.png") as image:
        img = image.convert("RGB")
        x1, y1, x2, y2 = crop_box
        target = AMOUNT_CROPS / f"{sample_id}.jpg"
        save_crop(img, (max(0, x1), max(0, y1), min(width, x2), min(height, y2)), target, target_width=1100)
    return f"a_fb1_review_draft_v1/amount_crops/{sample_id}.jpg", ",".join(map(str, crop_box))


def make_hint_crop(sample_id: str, key: str, crop_box: list[int], width: int, height: int) -> str:
    with Image.open(IMAGES / f"{sample_id}.png") as image:
        img = image.convert("RGB")
        x1, y1, x2, y2 = crop_box
        name = f"{sample_id}_{key}.jpg"
        save_crop(img, (max(0, x1), max(0, y1), min(width, x2), min(height, y2)),
                  HINT_CROPS / name, target_width=1000)
    return f"a_fb1_review_draft_v1/missing_hint_crops/{name}"
