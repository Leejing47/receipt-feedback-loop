"""Build the 12-image timing-experiment line-review queue: marked crops, full
previews, a confirmation CSV and an offline HTML review page.

Queue rows are only the automatic differences between each submitted timing
annotation (projects 5/6) and the frozen cold-start reference annotation, plus
one whole-image check row per image.  AI hints are suggestions only; A must
confirm every row against the original image before any final audit numbers
are written.
"""

from __future__ import annotations

import csv
import html
import json
import re
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "data/handoffs/a_annotation_timing_v1_plan.json").read_text(encoding="utf-8"))
EXPORTS = {
    "manual": ROOT / "data/handoffs/a_annotation_timing_v1_manual_export.json",
    "prelabel": ROOT / "data/handoffs/a_annotation_timing_v1_prelabel_export.json",
}
REF_DIR = ROOT / "data/snapshots/ds-r0-v1/annotations"
IMG_DIR = ROOT / "data/snapshots/ds-r0-v1/images"
OUT_DIR = ROOT / "data/audits/a_timing12_crops"
OUT_CSV = ROOT / "data/audits/a_timing12_confirm_v1.csv"
OUT_HTML = ROOT / "data/audits/a_timing12_confirm_v1.html"
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"

DECISIONS = [
    "",
    "无问题（提交正确）",
    "口径差异（标点/空格/拆分等，不算错）",
    "提交错字/漏字（在正确文字填原图实际）",
    "提交漏标（原图该行未框）",
    "提交多余/误框（噪声或非文字）",
    "框位偏移但覆盖该行（不算错）",
    "旧参考有误（提交正确）",
    "整图未见漏行",
    "整图发现疑似漏行（备注写位置）",
    "其他（备注说明）",
]

HINTS = {
    ("cord_train_0073", "text_diff", 0, 0): "参考 J0HN / 提交 JOH：字符不同，需看原图确认是否漏字或 0/O 误读",
    ("cord_train_0073", "text_diff", 6, 7): "行尾标点：参考 '.' / 提交 ':'，需看原图确认",
    ("cord_train_0486", "text_diff", 2, 4): "提交把 'x' 拆为单独框（见同图“提交多出框 x”项），本框只剩金额；请确认是否属于合理拆框",
    ("cord_train_0486", "text_diff", 9, 9): "仅空格差异：参考 CASHIDR / 提交 CASH IDR",
    ("cord_train_0255", "text_diff", 0, 1): "参考含数量 1；提交把数量 1 拆成单独框（见同图提交多出框“1”），名称文字一致；请确认是否合理拆框",
    ("cord_train_0255", "text_diff", 2, 4): "参考含数量 1；提交把数量 1 拆成单独框（见同图提交多出框“1”），名称文字一致；请确认是否合理拆框",
    ("cord_train_0255", "text_diff", 4, 7): "参考含数量 1；提交把数量 1 拆成单独框，且末字母不同：参考 HOUR / 提交 HOOR，需看原图确认是否错字",
    ("cord_train_0255", "text_diff", 6, 10): "参考含数量 1；提交把数量 1 拆成单独框（见同图提交多出框“1”），名称文字一致；请确认是否合理拆框",
    ("cord_train_0255", "text_diff", 7, 12): "参考含数量 1；提交把数量 1 拆成单独框（见同图提交多出框“1”），名称文字一致；请确认是否合理拆框",
    ("cord_train_0426", "text_diff", 6, 6): "行首符号：参考 '-ABURA' / 提交 ':-ABURA'，需看原图前面是否真有冒号",
    ("cord_train_0426", "text_diff", 20, 20): "提交的逗号是全角 '，'（U+FF0C），参考是半角 ','；疑似输入法全角错误，请对照原图确认",
    ("cord_train_0426", "text_diff", 21, 21): "仅空格差异：参考 'KITSUNE UDON (KIDS)' / 提交 'KITSUNE UDON(KIDS)'",
    ("cord_train_0100", "text_diff", 0, 1): "参考 '2 SAMDA SOO MINERAL WATER'，提交拆成 '2'（见拆框项）+ 'SAM DA SOO MINERAL WATER'；且 SAMDA→SAM DA 多空格，需看原图",
    ("cord_train_0789", "text_diff", 0, 1): "参考「1 SmokeBeef + NuTea」/ 提交「1 SmokeBeef 4 NuTea」：'+' 被写成 '4'，需看原图确认",
    ("cord_train_0094", "text_diff", 14, 14): "行尾冒号：参考 'Changet:' / 提交 'Changet'，需看原图是否漏标点",
    ("cord_train_0486", "ref_only", 0, -1): "旧参考位于票面顶部（AuntieAnne's）；此前已记录该区域为人为模糊/打码，按 text_line-v1 不作可读目标 → 建议不判漏标，请确认裁图",
    ("cord_train_0789", "obs_only", -1, 0): "与任何参考框都不对应，位于票面顶端；疑似噪声/误框，请对照裁图确认（若确为原图文字行则选无问题）",
}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).casefold()


def iou(a: list[float], b: list[float]) -> float:
    x1, y1, x2, y2 = a
    a1, b1, a2, b2 = b
    area = max(0.0, min(x2, a2) - max(x1, a1)) * max(0.0, min(y2, b2) - max(y1, b1))
    union = (x2 - x1) * (y2 - y1) + (a2 - a1) * (b2 - b1) - area
    return area / union if union > 0 else 0.0


def regions(results: list[dict]) -> list[dict]:
    found: dict[str, dict] = {}
    for r in results:
        rid = r.get("id")
        if not rid:
            continue
        item = found.setdefault(rid, {})
        value = r.get("value") or {}
        if r.get("from_name") == "label" and r.get("type") == "rectanglelabels":
            w, h = r["original_width"], r["original_height"]
            x, y = value["x"] * w / 100, value["y"] * h / 100
            item["bbox"] = [x, y, x + value["width"] * w / 100, y + value["height"] * h / 100]
        elif r.get("from_name") == "transcription" and r.get("type") == "textarea":
            item["text"] = (value.get("text") or [""])[0]
        elif r.get("from_name") == "legibility" and r.get("type") == "choices":
            item["legible"] = (value.get("choices") or [""])[0] != "不可读"
    out = []
    for item in found.values():
        if "bbox" in item:
            item.setdefault("text", "")
            item.setdefault("legible", True)
            out.append(item)
    return out


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def union(boxes: list[list[float]]) -> tuple[float, float, float, float]:
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def make_crop(rgb: Image.Image, ref_bbox: list[float] | None, obs_bbox: list[float] | None) -> Image.Image:
    boxes = [b for b in (ref_bbox, obs_bbox) if b]
    x1, y1, x2, y2 = union(boxes)
    bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
    pad_x, pad_right, pad_y = max(26, int(bw * 0.45)), max(120, int(bw * 0.85)), max(14, int(bh * 0.8))
    cx1, cy1 = max(0, int(x1 - pad_x)), max(0, int(y1 - pad_y))
    cx2, cy2 = min(rgb.width, int(x2 + pad_right)), min(rgb.height, int(y2 + pad_y))
    crop = rgb.crop((cx1, cy1, cx2, cy2))
    crop = ImageOps.autocontrast(crop, cutoff=0.5)
    scale = max(1, min(6, 1400 // max(1, crop.width)))
    if scale > 1:
        crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    draw = ImageDraw.Draw(crop)

    def rect(b: list[float], color: tuple[int, int, int], width: int) -> None:
        box = (max(0, int((b[0] - cx1) * scale)), max(0, int((b[1] - cy1) * scale)),
               min(crop.width - 1, int((b[2] - cx1) * scale)), min(crop.height - 1, int((b[3] - cy1) * scale)))
        draw.rectangle(box, outline=color, width=width)

    if ref_bbox:
        rect(ref_bbox, (0, 80, 220), 5)
    if obs_bbox:
        rect(obs_bbox, (225, 0, 0), 2)
    return crop


def labeled(crop: Image.Image, title: str) -> Image.Image:
    font = load_font(22)
    bar = 34
    canvas = Image.new("RGB", (max(crop.width, 520), crop.height + bar), "white")
    canvas.paste(crop, (0, bar))
    ImageDraw.Draw(canvas).text((6, 5), title, fill=(150, 0, 0), font=font)
    return canvas


def analyze_sample(sid: str, task: dict) -> tuple[list[dict], dict]:
    ref = json.loads((REF_DIR / f"{sid}.json").read_text(encoding="utf-8"))["lines"]
    anns = [a for a in task["annotations"] if not a.get("was_cancelled")]
    if len(anns) != 1:
        raise ValueError(f"{sid}: expected one submitted annotation")
    obs = regions(anns[0]["result"])
    cand = sorted(((iou(r["bbox"], o["bbox"]), i, j)
                   for i, r in enumerate(ref) for j, o in enumerate(obs)), reverse=True)
    matched: list[tuple[int, int, float]] = []
    mref, mobs = set(), set()
    for v, i, j in cand:
        if v < 0.5:
            break
        if i in mref or j in mobs:
            continue
        mref.add(i)
        mobs.add(j)
        matched.append((i, j, v))
    items: list[dict] = []
    for i, j, v in sorted(matched):
        if norm(ref[i]["text"]) != norm(obs[j]["text"]):
            items.append({"kind": "text_diff", "ref_idx": i, "obs_idx": j, "iou": round(v, 3),
                          "ref_text": ref[i]["text"], "obs_text": obs[j].get("text", ""),
                          "ref_bbox": ref[i]["bbox"], "obs_bbox": obs[j]["bbox"]})
    unref = [i for i in range(len(ref)) if i not in mref]
    unob = [j for j in range(len(obs)) if j not in mobs]
    best_ref = {i: max(((iou(ref[i]["bbox"], obs[j]["bbox"]), j) for j in unob), default=(0.0, -1)) for i in unref}
    best_obs = {j: max(((iou(obs[j]["bbox"], ref[i]["bbox"]), i) for i in unref), default=(0.0, -1)) for j in unob}
    paired_ref, paired_obs = set(), set()
    for i in unref:
        v, j = best_ref[i]
        if j >= 0 and v >= 0.10 and best_obs[j][1] == i:
            kind = "geom_same" if norm(ref[i]["text"]) == norm(obs[j].get("text", "")) else "geom_diff"
            items.append({"kind": kind, "ref_idx": i, "obs_idx": j, "iou": round(v, 3),
                          "ref_text": ref[i]["text"], "obs_text": obs[j].get("text", ""),
                          "ref_bbox": ref[i]["bbox"], "obs_bbox": obs[j]["bbox"]})
            paired_ref.add(i)
            paired_obs.add(j)
    for i in unref:
        if i not in paired_ref:
            items.append({"kind": "ref_only", "ref_idx": i, "obs_idx": -1, "iou": 0.0,
                          "ref_text": ref[i]["text"], "obs_text": "",
                          "ref_bbox": ref[i]["bbox"], "obs_bbox": None})
    for j in unob:
        if j not in paired_obs:
            items.append({"kind": "obs_only", "ref_idx": -1, "obs_idx": j, "iou": 0.0,
                          "ref_text": "", "obs_text": obs[j].get("text", ""),
                          "ref_bbox": None, "obs_bbox": obs[j]["bbox"], "obs_legible": obs[j].get("legible", True)})
    meta = {"ref_count": len(ref), "obs_count": len(obs), "matched": len(matched),
            "wrong_text_among_matched": sum(1 for it in items if it["kind"] == "text_diff")}
    return items, meta


KIND_LABEL = {
    "text_diff": "文字差异",
    "geom_same": "框位偏移(文字一致)",
    "geom_diff": "框位偏移(文字不同)",
    "ref_only": "参考有/提交无",
    "obs_only": "提交多出框",
}


def hint_for(sid: str, item: dict) -> str:
    key = (sid, item["kind"], item["ref_idx"], item["obs_idx"])
    if key in HINTS:
        return HINTS[key]
    kind, rt, ot = item["kind"], item["ref_text"], item["obs_text"]
    if kind == "text_diff":
        if re.sub(r"[^0-9a-z]", "", norm(rt)) == re.sub(r"[^0-9a-z]", "", norm(ot)):
            return "仅标点/空格等排版差异（字母数字一致），请对照原图确认标点与空格"
        return f"字符不同：参考「{rt}」/ 提交「{ot}」，请对照原图确认是否错字、漏字或拆框"
    if kind == "geom_same":
        return f"框位偏移（IoU={item['iou']:.2f}），文字一致「{ot}」；对照裁图确认是否仍完整覆盖该行（不算漏标/错字）"
    if kind == "geom_diff":
        return f"框位偏移（IoU={item['iou']:.2f}）且文字不同：参考「{rt}」/ 提交「{ot}」；请对照原图确认文字及覆盖"
    if kind == "ref_only":
        return f"参考有框「{rt}」但提交无对应框；若原图该行可读/为真实文字行而提交未框→提交漏标；若为打码/噪声→不判漏标"
    if kind == "obs_only":
        return f"提交多出框「{ot}」，与参考无对应；请确认是合理拆框（口径差异）、噪声误框，还是原图文字行"
    return ""


def draw_preview(rgb: Image.Image, ref: list[dict], obs: list[dict]) -> Image.Image:
    canvas = rgb.copy()
    draw = ImageDraw.Draw(canvas)
    for item in ref:
        x1, y1, x2, y2 = (int(round(v)) for v in item["bbox"])
        draw.rectangle((x1, y1, x2, y2), outline=(0, 90, 220), width=3)
    for item in obs:
        x1, y1, x2, y2 = (int(round(v)) for v in item["bbox"])
        draw.rectangle((x1, y1, x2, y2), outline=(225, 0, 0), width=2)
    max_w = 1100
    if canvas.width > max_w:
        canvas = canvas.resize((max_w, int(canvas.height * max_w / canvas.width)), Image.LANCZOS)
    return canvas


FIELDS = ["rank", "sample_id", "mode", "task_id", "item_type", "ref_index", "obs_index", "iou",
          "submitted_text", "reference_text", "ai_hint", "crop", "preview",
          "decision", "correct_text", "note"]


def main() -> None:
    tasks: dict[int, dict] = {}
    for path in EXPORTS.values():
        for task in json.loads(path.read_text(encoding="utf-8")):
            tasks[task["id"]] = task
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*"):
        if old.is_file():
            old.unlink()
    rows: list[dict] = []
    meta_by_sample: dict[str, dict] = {}
    rank = 0
    for mode, arm in PLAN["arms"].items():
        for sample in arm["samples"]:
            sid, tid = sample["sample_id"], sample["task_id"]
            items, meta = analyze_sample(sid, tasks[tid])
            ref = json.loads((REF_DIR / f"{sid}.json").read_text(encoding="utf-8"))["lines"]
            anns = [a for a in tasks[tid]["annotations"] if not a.get("was_cancelled")]
            obs = regions(anns[0]["result"])
            items.sort(key=lambda it: (min(b[1] for b in (it["ref_bbox"], it["obs_bbox"]) if b),
                                       it["obs_idx"] if it["obs_idx"] >= 0 else 9999))
            img_path = next(IMG_DIR.glob(f"{sid}.*"))
            with Image.open(img_path) as image:
                rgb = image.convert("RGB")
                preview = draw_preview(rgb, ref, obs)
            preview_name = f"preview_{sid}.jpg"
            preview.save(OUT_DIR / preview_name, quality=88)
            rank += 1
            rows.append({
                "rank": rank, "sample_id": sid, "mode": mode, "task_id": tid,
                "item_type": "整图漏行检查", "ref_index": "", "obs_index": "", "iou": "",
                "submitted_text": "", "reference_text": "",
                "ai_hint": "看整图预览（红=提交框，蓝=参考框）：确认原图中是否有两版都没框到的文字行；有则选“整图发现疑似漏行”并在备注写位置",
                "crop": f"a_timing12_crops/{preview_name}", "preview": f"a_timing12_crops/{preview_name}",
                "decision": "", "correct_text": "", "note": "",
            })
            for it in items:
                rank += 1
                with Image.open(img_path) as image:
                    crop = make_crop(image.convert("RGB"), it["ref_bbox"], it["obs_bbox"])
                title = (f"#{rank} {sid} {KIND_LABEL[it['kind']]} | 提交:{it['obs_text'] or '-'} | "
                         f"参考:{it['ref_text'] or '-'} | IoU={it['iou']:.2f}")
                labeled(crop, title[:100]).save(OUT_DIR / f"{rank:02d}_{sid}_{it['kind']}.png")
                rows.append({
                    "rank": rank, "sample_id": sid, "mode": mode, "task_id": tid,
                    "item_type": KIND_LABEL[it["kind"]],
                    "ref_index": it["ref_idx"] if it["ref_idx"] >= 0 else "",
                    "obs_index": it["obs_idx"] if it["obs_idx"] >= 0 else "",
                    "iou": f"{it['iou']:.2f}" if it["iou"] else "",
                    "submitted_text": it["obs_text"] if it["obs_idx"] >= 0 else "",
                    "reference_text": it["ref_text"] if it["ref_idx"] >= 0 else "",
                    "ai_hint": hint_for(sid, it),
                    "crop": f"a_timing12_crops/{rank:02d}_{sid}_{it['kind']}.png",
                    "preview": f"a_timing12_crops/{preview_name}",
                    "decision": "", "correct_text": "", "note": "",
                })
            meta_by_sample[sid] = {"mode": mode, "task_id": tid, **meta,
                                   "queue_rows": [r["rank"] for r in rows if r["sample_id"] == sid]}
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    build_html(rows, meta_by_sample)
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        counts[r["item_type"]] += 1
    print(f"queue_rows={len(rows)} images={len(meta_by_sample)}")
    for key, value in counts.items():
        print(f"  {key}: {value}")
    for sid, meta in meta_by_sample.items():
        print(sid, meta["mode"], "queue", len(meta["queue_rows"]), "ref/obs", meta["ref_count"], meta["obs_count"],
              "matched", meta["matched"])


def build_html(rows: list[dict], meta_by_sample: dict[str, dict]) -> None:
    parts = ["""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>计时对照 12 张：逐行质量复核确认表</title>
<style>
body{font-family:"Microsoft YaHei",Arial,sans-serif;margin:16px;background:#f4f6f8;color:#1d2730}
h1{font-size:20px;margin:0 0 8px}
h2{font-size:16px;margin:0 0 6px}
.tip{background:#fff8e6;border:1px solid #ffd591;padding:10px 14px;border-radius:6px;font-size:13px;line-height:1.75;margin-bottom:12px}
.sec{background:#fff;border:1px solid #dfe5ea;border-radius:8px;padding:12px 14px;margin:14px 0}
.sec .meta{color:#5c6b77;font-size:12px;margin:2px 0 8px}
.preview{max-width:520px;max-height:380px;border:1px solid #c9d3db;border-radius:4px;cursor:zoom-in;display:block;margin:6px 0}
table{border-collapse:collapse;width:100%;background:#fff}
th,td{border:1px solid #dfe5ea;padding:6px 8px;vertical-align:top;font-size:13px}
th{background:#f3f6f8;position:sticky;top:0;z-index:2}
img.crop{max-width:560px;border:1px solid #e3e8ec;cursor:zoom-in;background:#fff}
.meta{color:#66737d;font-size:12px;margin-top:3px}
input[type=text]{width:250px;padding:4px 6px;font-size:13px;margin-top:4px}
select{padding:4px;font-size:13px;max-width:270px}
code{background:#f2f4f6;padding:1px 4px;border-radius:3px;word-break:break-all}
button{padding:7px 14px;font-size:14px;margin:8px 8px 8px 0;cursor:pointer}
#bar{position:sticky;bottom:0;background:#fff;border-top:2px solid #99a6b1;padding:7px 12px;display:flex;gap:12px;align-items:center;z-index:3}
.legend{font-size:12px;color:#444}
.red{color:#c00;font-weight:700}.blue{color:#0050dc;font-weight:700}
</style></head><body>
<h1>计时对照 12 张：逐行质量复核确认表（纯人工 6 张 + PaddleOCR 预标注 6 张）</h1>
<div class="tip">
<b>这是什么：</b>对计时实验 12 张已提交标注（项目 5 纯人工 / 项目 6 预标注），和冻结冷启动旧参考逐框比对后，把所有自动差异行列出来，请你对照原图逐条做最终判断——目的是确定<b>最终漏标行数、错字行数</b>，而不是把自动差异数直接当漏标率。<br>
<b>颜色：</b><span class="blue">蓝框=旧参考框</span>（外圈较粗），<span class="red">红框=提交框</span>（内圈较细）；两框重合时蓝在外红在内。旧参考仅供参考，也可能有错，<b>一律以原图为准</b>。<br>
<b>每张图第一行是“整图漏行检查”：</b>先看整图预览（红=全部提交框，蓝=参考框），扫一眼原图上有没有两版都没框到的文字行；有就选“整图发现疑似漏行”，在备注写大致位置（如“中部偏左，甜点名下方”）。<br>
<b>判定选项：</b>① 提交正确→“无问题”；② 纯标点/空格/拆框/写法差异不算错→“口径差异”；③ 提交文字与原图不符→“提交错字/漏字”，并在“正确文字”里填原图实际文字（忠于印刷原样）；④ 原图该行提交没框到→“提交漏标”；
⑤ 提交把噪声/非文字框了→“提交多余/误框”；⑥ 框位偏移但仍盖住该行→“框位偏移但覆盖该行”；⑦ 旧参考不对、提交才对→“旧参考有误”。<br>
<b>怎么提交：</b>在 Edge/Chrome 打开本页，点裁图可看大图；进度自动保存在本浏览器。全部看完点底部“导出确认 CSV”，把下载的 <code>a_timing12_confirm_v1_filled.csv</code> 发回给我。
</div>
"""]
    for sid, meta in meta_by_sample.items():
        srows = [r for r in rows if r["sample_id"] == sid]
        mode_cn = "纯人工" if meta["mode"] == "manual" else "PaddleOCR 预标注"
        preview = srows[0]["preview"]
        parts.append(f"""<div class="sec" id="sec_{sid}">
<h2>{sid} <span class="legend">（{mode_cn}，task {meta['task_id']}；参考框 {meta['ref_count']}、提交框 {meta['obs_count']}、自动匹配 {meta['matched']}；本图待确认 {len(srows)} 行）</span></h2>
<div class="legend">整图预览：<span class="red">红=提交框</span> / <span class="blue">蓝=参考框</span>（点击看原尺寸大图）</div>
<a href="{preview}" target="_blank"><img class="preview" src="{preview}"></a>
<table><thead><tr><th style="width:70px">#</th><th style="width:120px">样本 / 类型</th><th>放大裁图（点击看大图）</th><th style="width:250px">文字对照</th><th>参考/提示（需你核实）</th><th style="width:300px">你的判断</th></tr></thead><tbody>
""")
        for r in srows:
            is_img = r["item_type"] == "整图漏行检查"
            if is_img:
                crop_cell = f'<span class="meta">见上方整图预览</span><br><a href="{r["crop"]}" target="_blank">打开整图大图</a>'
                text_cell = '<span class="meta">整图检查（无单行文字对照）</span>'
            else:
                crop_cell = f'<a href="{r["crop"]}" target="_blank"><img class="crop" src="{r["crop"]}"></a>'
                sub = html.escape(r["submitted_text"]) or "-"
                ref = html.escape(r["reference_text"]) or "-"
                text_cell = (f'<div><span class="red">提交</span>：<code>{sub}</code></div>'
                             f'<div><span class="blue">参考</span>：<code>{ref}</code></div>'
                             f'<div class="meta">IoU={r["iou"] or "-"} · ref#{r["ref_index"] if r["ref_index"] != "" else "-"} / obs#{r["obs_index"] if r["obs_index"] != "" else "-"}</div>')
            parts.append(f"""<tr data-rank="{r['rank']}" data-sid="{sid}" data-mode="{r['mode']}" data-task="{r['task_id']}" data-type="{html.escape(r['item_type'], quote=True)}" data-ref="{r['ref_index']}" data-obs="{r['obs_index']}" data-iou="{r['iou']}" data-sub="{html.escape(r['submitted_text'], quote=True)}" data-reftext="{html.escape(r['reference_text'], quote=True)}" data-hint="{html.escape(r['ai_hint'], quote=True)}" data-crop="{r['crop']}" data-preview="{r['preview']}">
<td><b>#{r['rank']}</b></td>
<td><span class="meta">{html.escape(r['item_type'])}</span><br><span class="meta">task {r['task_id']}</span></td>
<td>{crop_cell}</td>
<td>{text_cell}</td>
<td>{html.escape(r['ai_hint'])}</td>
<td><select data-role="decision"><option value="">— 待确认 —</option></select><br>
<input type="text" data-role="correct" placeholder="原图实际文字（提交错字/漏字时填）"><br>
<input type="text" data-role="note" placeholder="备注（可选；整图漏行写位置）"></td></tr>
""")
        parts.append("</tbody></table></div>\n")
    # inject decision options: replace the placeholder select contents per row via the constant below
    parts.append("""<div id="bar"><button onclick="exportCsv()">导出确认 CSV</button><button onclick="clearProgress()">清空进度</button><span id="stat"></span></div>
<script>
const KEY='timing12_confirm_v1';
const OPTS=__OPTS__;
function rows(){return Array.from(document.querySelectorAll('tbody tr'))}
function optHtml(){return OPTS.map(o=>`<option value="${o.replace(/"/g,'&quot;')}">${o}</option>`).join('')}
function initSelects(){rows().forEach(tr=>{const s=tr.querySelector('[data-role=decision]'); if(s.options.length<=1){s.insertAdjacentHTML('beforeend',optHtml())}})}
function restore(){let d={};try{d=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
 rows().forEach(tr=>{let s=d[tr.dataset.rank];if(!s)return;tr.querySelector('[data-role=decision]').value=s.decision||'';tr.querySelector('[data-role=correct]').value=s.correct||'';tr.querySelector('[data-role=note]').value=s.note||''});updateStat()}
function collect(){let out={};rows().forEach(tr=>{out[tr.dataset.rank]={decision:tr.querySelector('[data-role=decision]').value,correct:tr.querySelector('[data-role=correct]').value,note:tr.querySelector('[data-role=note]').value}});return out}
function save(){localStorage.setItem(KEY,JSON.stringify(collect()));updateStat()}
function updateStat(){let c=collect();let done=rows().filter(tr=>c[tr.dataset.rank].decision).length;document.getElementById('stat').textContent='已决策 '+done+' / '+rows().length}
document.addEventListener('input',save);document.addEventListener('change',save);
function clearProgress(){if(confirm('确定清空所有决策？')){localStorage.removeItem(KEY);location.reload()}}
function exportCsv(){let c=collect();let pending=rows().filter(tr=>!c[tr.dataset.rank].decision).length;if(pending&&!confirm('还有 '+pending+' 条未决策，仍要导出吗？'))return;
 let head=['rank','sample_id','mode','task_id','item_type','ref_index','obs_index','iou','submitted_text','reference_text','ai_hint','crop','preview','decision','correct_text','note'];
 let lines=[head.join(',')];
 rows().forEach(tr=>{let d=tr.dataset;let s=c[tr.dataset.rank];
  let vals=[d.rank,d.sid,d.mode,d.task,d.type,d.ref,d.obs,d.iou,d.sub,d.reftext,d.hint,d.crop,d.preview,s.decision,s.correct,s.note].map(v=>'"'+String(v??'').replace(/"/g,'""')+'"');
  lines.push(vals.join(','))});
 let blob=new Blob(['\\ufeff'+lines.join('\\r\\n')],{type:'text/csv;charset=utf-8'});
 let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_timing12_confirm_v1_filled.csv';a.click()}
initSelects();restore();
</script></body></html>""")
    parts[-1] = parts[-1].replace("__OPTS__", json.dumps([d for d in DECISIONS if d], ensure_ascii=False))
    OUT_HTML.write_text("".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main()
