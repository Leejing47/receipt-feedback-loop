"""Build A's AI-assisted FB3 draft and human-confirmation pages.

- Clear OCR lines (score >= 0.90 and sanity-clean) are written directly into the
  draft plan as readable `text_line` boxes.
- Low-confidence / suspicious lines are queued as enlarged crops for A to decide
  (confirm/edit/unreadable/delete).  Whole-image overlays let A report missing or
  extra boxes.
- No annotation is written to Label Studio and no amount is decided here.
"""

from __future__ import annotations

import csv
import html
import json
import re
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from local_label_studio import ROOT
from rd2_lightbox import inject_lightbox

PLAN = ROOT / "data/handoffs/a_fb3_review_plan.json"
PRED_DIR = ROOT / "data/handoffs/a_fb3_paddleocr_predictions"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
OUT_PLAN = ROOT / "data/handoffs/a_fb3_ai_draft_plan.json"
OUT_SUMMARY = ROOT / "docs/evidence/A_fb3_ai_draft_summary_v1.json"
CROPS = ROOT / "data/audits/a_fb3_line_crops"
CONTEXT = ROOT / "data/audits/a_fb3_line_context"
OVERLAYS = ROOT / "data/audits/a_fb3_overlays"
TEXT_CSV = ROOT / "data/audits/a_fb3_text_confirm_v1.csv"
TEXT_HTML = ROOT / "data/audits/a_fb3_text_confirm_v1.html"
IMG_HTML = ROOT / "data/audits/a_fb3_image_check_v1.html"

SCORE_THRESHOLD = 0.90
STRICT_SCORE_THRESHOLD = 0.995
# 低清晰/褪色/遮挡小票：OCR 可能高分误读，使用更严格阈值，多送 A 确认。
DIFFICULT_SAMPLES = {"cord_train_0321"}
ATTENTION = {
    "cord_train_0544": "B 重点：Total Payment 原图可读为 70,000，C 修正填 70,000；pred-7 在 Total Item 列报了重复 14,000 框（pred-11 已覆盖），请对照原图判断是否保留 Total Item 下的 14,000（pred-7）还是视为重复；余额该图有既有 RD3 复核真值，仍需全图复查并独立确认金额。",
    "cord_train_0695": "B 重点：原图 TOTAL 为 225,000，C 修正填 225,000；pred-16 底边越界残缺行需删除。该图复用 RD3 先验，请全图复查是否有新增漏框/残余噪声。",
    "cord_train_0295": "B 重点：原图 TOTAL 为 62,502.25，C 文本漏掉 62,502.25；pred-2 可读，pred-4 错写了第二行 ITEM 且与 pred-2 重叠应删；该图复用 RD3 先验，请全图复查右侧总额行以及是否还有残留重复框；金额页独立核对 62,502.25。",
    "cord_train_0147": "B 重点：Total 为 47,000，pred-5 右侧金额 47,000 清楚；pred-6 Luwak White Koffie 可读；该图复用 RD3 先验，请全图复查（含 100g 行）并独立确认金额。",
    "cord_train_0321": "PaddleOCR 草稿在该点阵小票上严重切碎（168 片段），本图草稿改用 C 保存的 FB2 预测框做保守去重后的 44 行草稿，仅供定位；所有行均需 A 对照原图确认文字/可读性，并补漏框、删重复框，不得当作已确认真值。",
}
CONFUSABLE_LETTERS = set("IlOoSsBZEAG")
SUSPICIOUS_CHARS = set("?|<>[]{}~^`\ufffd")
# 高分但疑似 OCR 漏字/错字的行，改为送 A 确认而不是自动写入。
MANUAL_WATCH = {}
# OCR 漏框的可读行建议（仅提示，须 A 确认后才补）。
MISSING_HINTS = {}


def norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def suspicion_reasons(text: str, score: float, threshold: float) -> list[str]:
    reasons = []
    if score < threshold:
        kind = "strict_low_score" if threshold > SCORE_THRESHOLD else "low_score"
        reasons.append(f"{kind}:{score:.2f}")
    if len(text) < 2:
        reasons.append("short_text")
    alnum = sum(ch.isalnum() for ch in text)
    if alnum == 0 or alnum / max(1, len(text)) < 0.5:
        reasons.append("punct_heavy")
    if any(ch in SUSPICIOUS_CHARS for ch in text):
        reasons.append("suspicious_char")
    if re.search(r"(.)\1{5,}", text):
        reasons.append("repeat_run")
    if len(text) > 60:
        reasons.append("long_text")
    for tok in text.split():
        if any(ch.isdigit() for ch in tok) and any(ch.isalpha() for ch in tok):
            letters = {ch for ch in tok if ch.isalpha()}
            if letters <= CONFUSABLE_LETTERS and len(tok) <= 12:
                reasons.append(f"confusable_token:{tok}")
                break
    return reasons


def load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def main() -> None:
    if OUT_PLAN.exists():
        raise FileExistsError(f"Refusing to overwrite draft plan: {OUT_PLAN}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    tasks = plan["tasks"]
    if len(tasks) != 20:
        raise ValueError("Expected 20 FB3 tasks")
    CROPS.mkdir(parents=True, exist_ok=True)
    CONTEXT.mkdir(parents=True, exist_ok=True)
    OVERLAYS.mkdir(parents=True, exist_ok=True)

    draft = {"kind": "a_fb3_ai_draft_plan_v1", "score_threshold": SCORE_THRESHOLD,
             "note": "AI OCR draft only; A must confirm uncertain rows and image overlays; no LS writes.",
             "samples": []}
    queue = []
    rank = 0
    for item in tasks:
        sid, tid = item["sample_id"], item["task_id"]
        payload = json.loads((PRED_DIR / f"{sid}.json").read_text(encoding="utf-8"))
        reused = "raw" not in payload
        prior_snapshot = payload.get("prior_snapshot") if reused else None
        with Image.open(IMAGES / f"{sid}.png") as im:
            width, height = im.size
            img = im.convert("RGB")
        rows = []
        if reused:
            prior_ann = json.loads((ROOT / "data/snapshots" / prior_snapshot / "annotations" / f"{sid}.json").read_text(encoding="utf-8"))
            for line in prior_ann["lines"]:
                x1, y1, x2, y2 = [int(v) for v in line["bbox"]]
                rows.append({"bbox_px": [x1, y1, x2, y2], "text": norm_text(line["text"]),
                             "score": 1.0, "prior_line_id": line.get("line_id"),
                             "legible": bool(line.get("legible", True))})
        else:
            raw = payload["raw"]["res"]
            boxes, texts, scores = raw.get("rec_boxes", []), raw.get("rec_texts", []), raw.get("rec_scores", [])
            if not (len(boxes) == len(texts) == len(scores)):
                raise ValueError(f"OCR array mismatch: {sid}")
            for box, text, score in zip(boxes, texts, scores):
                x1, y1, x2, y2 = [int(round(v)) for v in box]
                x1, x2 = max(0, min(width, x1)), max(0, min(width, x2))
                y1, y2 = max(0, min(height, y1)), max(0, min(height, y2))
                text = norm_text(text)
                if not text or x2 - x1 < 3 or y2 - y1 < 3:
                    continue
                rows.append({"bbox_px": [x1, y1, x2, y2], "text": text, "score": float(score)})
        rows.sort(key=lambda r: (r["bbox_px"][1], r["bbox_px"][0]))
        sample = {"sample_id": sid, "task_id": tid, "width": width, "height": height,
                  "draft_origin": f"reused_{prior_snapshot}" if reused else "paddleocr_cpu_3.2.0",
                  "lines": []}
        threshold = STRICT_SCORE_THRESHOLD if sid in DIFFICULT_SAMPLES else SCORE_THRESHOLD
        for idx, row in enumerate(rows, 1):
            line_no = idx
            if reused:
                reasons = []
            else:
                reasons = suspicion_reasons(row["text"], row["score"], threshold)
                if sid == "cord_train_0321":
                    reasons.append("c_prediction_fallback_draft")
                for pattern in MANUAL_WATCH.get(sid, []):
                    if pattern in row["text"]:
                        reasons.append(f"manual_watch:{pattern}")
            status = "uncertain" if reasons else "auto"
            if reused:
                legible = row.get("legible", True)
                final_text = row["text"] if legible else ""
            else:
                legible = None if status == "uncertain" else True
                final_text = "" if status == "uncertain" else row["text"]
            rec = {"line_no": line_no, "line_id": f"{sid}-L{line_no:02d}",
                   "bbox_px": row["bbox_px"], "ocr_text": row["text"],
                   "ocr_score": round(row["score"], 4), "threshold_used": threshold,
                   "status": status, "draft_origin": sample["draft_origin"],
                   "flag_reason": ";".join(reasons), "final_text": final_text,
                   "legible": legible}
            if reused:
                rec["prior_snapshot"] = prior_snapshot
                rec["prior_line_id"] = row.get("prior_line_id")
            sample["lines"].append(rec)
            if status == "uncertain":
                rank += 1
                x1, y1, x2, y2 = rec["bbox_px"]
                pad_x = max(10, int((x2 - x1) * 0.15))
                pad_y = max(7, int((y2 - y1) * 0.35))
                crop = img.crop((max(0, x1 - pad_x), max(0, y1 - pad_y),
                                 min(width, x2 + pad_x), min(height, y2 + pad_y)))
                scale = max(1.0, min(6.0, 1100 / max(1, crop.width), 1400 / max(1, crop.height)))
                if scale > 1.0:
                    crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.LANCZOS)
                crop_name = f"{sid}_L{line_no:02d}.jpg"
                crop.save(CROPS / crop_name, quality=92)
                # Context crop: surrounding lines/receipt with red target box.
                bw, bh = x2 - x1, y2 - y1
                if width <= 1000:
                    cx1, cx2 = 0, width
                else:
                    pad_cx = max(int(bw * 0.8), int(width * 0.26))
                    cx1, cx2 = max(0, x1 - pad_cx), min(width, x2 + pad_cx)
                pad_cy = min(max(int(bh * 1.6), int(height * 0.045), 55), int(height * 0.20))
                cy1, cy2 = max(0, y1 - pad_cy), min(height, y2 + pad_cy)
                context = img.crop((cx1, cy1, cx2, cy2)).copy()
                cscale = max(0.25, min(2.5, 1100 / max(1, context.width), 1400 / max(1, context.height)))
                line_w = max(4, int(round(4 / max(cscale, 0.3))))
                ImageDraw.Draw(context).rectangle(
                    [x1 - cx1, y1 - cy1, x2 - cx1, y2 - cy1], outline=(225, 25, 25), width=line_w)
                if abs(cscale - 1.0) > 1e-6:
                    context = context.resize(
                        (int(context.width * cscale), int(context.height * cscale)), Image.LANCZOS)
                context.save(CONTEXT / crop_name, quality=92)
                queue.append({
                    "rank": rank, "sample_id": sid, "line_no": line_no,
                    "bbox_px": f"{x1},{y1},{x2},{y2}", "crop": f"a_fb3_line_crops/{crop_name}",
                    "ocr_text": row["text"], "ocr_score": f"{row['score']:.3f}",
                    "flag_reason": rec["flag_reason"], "suggestion": row["text"],
                    "decision": "", "final_text": "", "note": "",
                })
        draft["samples"].append(sample)

        # Whole-image overlay: blue = auto line, orange = uncertain line.
        scale = min(1.0, 2200 / max(width, height))
        canvas = img.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
        draw = ImageDraw.Draw(canvas)
        font = load_font(max(11, int(canvas.width / 65)))
        for rec in sample["lines"]:
            x1, y1, x2, y2 = [int(v * scale) for v in rec["bbox_px"]]
            color = (20, 110, 230) if rec["status"] == "auto" else (235, 120, 10)
            draw.rectangle([x1, y1, x2, y2], outline=color, width=max(2, int(canvas.width / 380)))
            label = ("?" if rec["status"] == "uncertain" else "") + str(rec["line_no"])
            ty = max(0, y1 - int(font.size * 1.15))
            draw.rectangle([x1, ty, x1 + int(font.size * 0.65 * len(label)) + 6, ty + int(font.size * 1.2)],
                           fill=(255, 255, 255))
            draw.text((x1 + 3, ty), label, fill=color, font=font)
        canvas.save(OVERLAYS / f"{sid}.jpg", quality=88)

    for sid, hint in MISSING_HINTS.items():
        with Image.open(IMAGES / f"{sid}.png") as im:
            img = im.convert("RGB")
            x1, y1, x2, y2 = hint["bbox_px"]
            pad = 60
            box = (max(0, x1 - 300), max(0, y1 - 170), min(img.width, x2 + 220), min(img.height, y2 + 130))
            crop = img.crop(box)
            crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
            crop.save(ROOT / "data/audits" / hint["crop"], quality=92)

    # Write draft plan (private handoff dir).
    OUT_PLAN.write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Text confirmation CSV + HTML.
    if TEXT_CSV.exists() or TEXT_HTML.exists() or IMG_HTML.exists():
        raise FileExistsError("Confirmation outputs already exist")
    fields = ["rank", "sample_id", "line_no", "bbox_px", "crop", "ocr_text", "ocr_score",
              "flag_reason", "suggestion", "decision", "final_text", "note"]
    with TEXT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(queue)

    buckets = []
    for row in queue:
        r = html.escape
        ctx = f"a_fb3_line_context/{row['sample_id']}_L{row['line_no']:02d}.jpg"
        ov = f"a_fb3_overlays/{row['sample_id']}.jpg"
        zoom_attrs = (f'class="lineZoom" href="{r(row["crop"])}" data-tight="{r(row["crop"])}" '
                      f'data-context="{r(ctx)}" data-overlay="{r(ov)}" '
                      f'data-title="{r(row["sample_id"])} · L{row["line_no"]}"')
        buckets.append(f"""
<tr data-rank="{row['rank']}" data-sample="{r(row['sample_id'])}" data-line="{row['line_no']}" data-bbox="{r(row['bbox_px'])}" data-ocr="{r(row['ocr_text'])}" data-score="{r(row['ocr_score'])}" data-flag="{r(row['flag_reason'])}">
  <td class="num">{row['rank']}</td>
  <td class="sid"><b>{r(row['sample_id'])}</b><br>L{row['line_no']} · 框 {r(row['bbox_px'])}</td>
  <td><a {zoom_attrs}><img class="crop" src="{r(ctx)}" alt="{r(row['sample_id'])} L{row['line_no']}" loading="lazy"></a>
      <div class="links"><a {zoom_attrs}>看上下文大图</a></div></td>
  <td class="ocr"><div class="score">OCR 置信度 {r(row['ocr_score'])} · {r(row['flag_reason'])}</div>
      <div class="cand">OCR 建议：<b>{r(row['ocr_text'])}</b></div></td>
  <td class="fill">
      <label>你的判定<br><select class="decision">
        <option value="">— 请选择 —</option>
        <option value="确认可读">确认可读（按建议/我的文字）</option>
        <option value="标记不可读">标记不可读（自然不可读，清空文字）</option>
        <option value="删除框">删除框（噪声/分隔线/马赛克块）</option>
      </select></label>
      <label>最终文字（确认/修改时必填）<br><input class="finalText" placeholder="可读行的最终文字" value="{r(row['suggestion'])}"></label>
      <label>备注<br><input class="note" placeholder="如：改为 96,000；马赛克不标" value=""></label>
  </td>
</tr>""")

    text_page = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>FB3 不确定文字确认</title>
<style>
body{font-family:"Microsoft YaHei",Arial,sans-serif;margin:0;background:#f3f5f7;color:#172026}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #dde3e8;padding:12px 20px}
h1{margin:0 0 4px;font-size:19px}.hint{color:#4a5a66;font-size:13px;line-height:1.65}
.meta{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:13px}
.meta input{padding:5px 8px;border:1px solid #b9c5cf;border-radius:6px}
.bar{margin-left:auto;font-weight:700}
button{background:#0b6bcb;color:#fff;border:0;border-radius:8px;padding:8px 13px;font-size:13px;cursor:pointer}
button:disabled{background:#9bb5cc;cursor:not-allowed}button.ghost{background:#fff;color:#0b6bcb;border:1px solid #0b6bcb}
table{border-collapse:collapse;width:100%;background:#fff;table-layout:fixed}
th,td{border-bottom:1px solid #e3e8ec;padding:9px 11px;vertical-align:top;font-size:13px}
th{background:#eef2f6;text-align:left;position:sticky;top:0}
td.num{width:38px;text-align:center;color:#5a6b78}td.sid{width:170px;font-family:Consolas,monospace;font-size:11px;word-break:break-all}
td .crop{width:100%;max-width:460px;border:1px solid #b9c5cf;border-radius:6px;display:block;cursor:zoom-in;background:#fff}
.links{margin-top:3px;font-size:12px}.ocr{width:230px}.score{color:#b04a00;font-size:12px}.cand{font-size:14px;margin-top:3px;word-break:break-word}
.badge{display:inline-block;padding:1px 7px;border-radius:10px;color:#fff;font-size:12px;background:#c2570b}
td.fill{width:270px}td.fill label{display:block;margin-bottom:7px;color:#33424e;font-size:12px}
td.fill input,td.fill select{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid #b9c5cf;border-radius:6px;font-size:13px}
tr.done{background:#f2fbf5}@media(max-width:1100px){table,thead,tbody,tr,td,th{display:block;width:auto}thead{display:none}}
</style></head><body>
<header>
  <h1>FB3 不确定文字确认（共 __N__ 条；低清晰图<0.90 或模糊/遮盖图<0.995、以及疑似异常，其余明确行已自动写好）</h1>
  <div class="hint">每行先看“上下文裁片（红框=本行）”判断它是什么、是否清楚；点图放大后可切换“单行放大/整图定位”。再选择：<b>确认可读</b>（保留/修改右侧文字）、<b>标记不可读</b>（自然不可读文字行，保框清空文字）、<b>删除框</b>（噪声/分隔线/人工马赛克块/扫描水印，整个框删掉）。
  文字尽量按原图实际写法（大小写/逗号/空格以原图为准）；若裁片是马赛克或非文字，请选“删除框”。全部选完后导出 CSV；复核成绩单一次导出即可。</div>
  <div class="meta">
    <label>复核人姓名 <input id="reviewer" placeholder="陈泳锟"></label>
    <label>复核时间 <input id="reviewedAt" size="18"></label>
    <button class="ghost" id="saveNow">保存进度</button>
    <button id="nextTodo">跳到下一条待确认</button>
    <button id="export" disabled>导出确认 CSV</button>
    <span class="bar">已确认 <span id="done">0</span>/__N__</span>
    <span id="msg" style="color:#18864b"></span>
  </div>
</header>
<table><thead><tr><th>#</th><th>样本/行</th><th>上下文裁片（红框=本行；点图可切单行/整图）</th><th>OCR 建议与标记</th><th>你的复核</th></tr></thead>
<tbody id="tb">__ROWS__</tbody></table>
<script>
const KEY='fb3_text_confirm_v1';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
function nowLocal(){const d=new Date();const p=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;}
function rows(){return $$('#tb tr');}
function updateProgress(){let n=0;rows().forEach(tr=>{const dec=tr.querySelector('.decision').value;if(dec){n++;tr.classList.add('done');}else{tr.classList.remove('done');}});$('#done').textContent=n;$('#export').disabled=n!==rows().length;return n;}
function collect(){return rows().map(tr=>({rank:tr.dataset.rank,sample_id:tr.dataset.sample,line_no:tr.dataset.line,decision:tr.querySelector('.decision').value,final_text:(tr.querySelector('.finalText').value||'').trim(),note:(tr.querySelector('.note').value||'').trim()}));}
function save(){localStorage.setItem(KEY,JSON.stringify({reviewer:$('#reviewer').value,reviewedAt:$('#reviewedAt').value,rows:collect()}));}
function restore(){try{const s=JSON.parse(localStorage.getItem(KEY)||'null');if(!s)return;$('#reviewer').value=s.reviewer||'';$('#reviewedAt').value=s.reviewedAt||'';for(const r of s.rows||[]){const tr=rows().find(x=>x.dataset.rank===r.rank);if(!tr)continue;tr.querySelector('.decision').value=r.decision||'';tr.querySelector('.finalText').value=r.final_text||'';tr.querySelector('.note').value=r.note||'';}}catch(e){}}
function validate(exporting){for(const tr of rows()){const dec=tr.querySelector('.decision').value;const txt=(tr.querySelector('.finalText').value||'').trim();if(exporting&&!dec)return `第 ${tr.dataset.rank} 条还没选择判定`;if(dec==='确认可读'&&!txt)return `第 ${tr.dataset.rank} 条选了确认可读，请填最终文字`;}return '';}
function csvCell(v){v=String(v??'');return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}
$('#tb').addEventListener('input',()=>{save();updateProgress();});
$('#tb').addEventListener('change',e=>{if(e.target.classList.contains('decision')){const tr=e.target.closest('tr');if(e.target.value==='标记不可读'||e.target.value==='删除框'){tr.querySelector('.finalText').value='';tr.querySelector('.finalText').disabled=true;}else{tr.querySelector('.finalText').disabled=false;}save();updateProgress();}});
$('#reviewer').addEventListener('input',save);$('#reviewedAt').addEventListener('input',save);
$('#saveNow').onclick=()=>{save();$('#msg').textContent='已保存到本浏览器';setTimeout(()=>$('#msg').textContent='',1500);};
$('#nextTodo').onclick=()=>{const t=rows().find(tr=>!tr.querySelector('.decision').value);if(t){t.scrollIntoView({behavior:'smooth',block:'center'});t.querySelector('.decision').focus();}else $('#msg').textContent='全部已选择';};
$('#export').onclick=()=>{const err=validate(true);if(err){alert(err);return;}const reviewer=$('#reviewer').value.trim();const reviewedAt=$('#reviewedAt').value.trim()||nowLocal();const base={};rows().forEach(tr=>base[tr.dataset.rank]=tr);const header=['rank','sample_id','line_no','bbox_px','ocr_text','ocr_score','flag_reason','decision','final_text','note','reviewer','reviewed_at'];
const srcMeta={};rows().forEach(tr=>{srcMeta[tr.dataset.rank]={bbox:tr.children[1].textContent.split('框 ').pop().trim(),ocr:tr.querySelector('.cand b').textContent,score:tr.querySelector('.score').textContent.split(' · ')[0].replace('OCR 置信度 ',''),flag:tr.querySelector('.score').textContent.split(' · ').slice(1).join(' · ')}});
const lines=[header.join(',')];for(const r of collect()){const m=srcMeta[r.rank]||{};lines.push([r.rank,r.sample_id,r.line_no,m.bbox||'',m.ocr||'',m.score||'',m.flag||'',r.decision,r.decision==='确认可读'?r.final_text:'',r.note,reviewer,reviewedAt].map(csvCell).join(','));}
const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')+'\\r\\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_fb3_text_confirm_v1_filled.csv';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);$('#msg').textContent='已导出 a_fb3_text_confirm_v1_filled.csv';};
rows().forEach(tr=>{tr.querySelector('.decision').value='';});$('#reviewedAt').value=nowLocal();restore();updateProgress();
</script></body></html>"""
    text_page = text_page.replace("__ROWS__", "\n".join(buckets)).replace("__N__", str(len(queue)))
    text_page = text_page.replace("tr.querySelector('.finalText').value=r.final_text||'';tr.querySelector('.note').value=r.note||'';",
                                  "tr.querySelector('.finalText').value=r.final_text||'';tr.querySelector('.note').value=r.note||'';const d=tr.querySelector('.decision').value;tr.querySelector('.finalText').disabled=(d==='标记不可读'||d==='删除框');")
    TEXT_HTML.write_text(inject_lightbox(text_page), encoding="utf-8")

    # Whole-image check page.
    image_rows = []
    for sample in draft["samples"]:
        sid = sample["sample_id"]
        auto_n = sum(1 for r in sample["lines"] if r["status"] == "auto")
        unc_n = len(sample["lines"]) - auto_n
        unc_nos = ", ".join("L" + str(r["line_no"]) for r in sample["lines"] if r["status"] == "uncertain") or "无"
        attention = ATTENTION.get(sid)
        if not attention and sample["draft_origin"].startswith("reused_"):
            attention = f"本图与既有 RD 分支重叠，复用 A 在 {sample['draft_origin'].replace('reused_', '')} 已复核的标注作为草稿；请对照原图复查框、文字与可读性，并独立确认本轮金额；如有修改请在整图备注写清。"
        attention_html = f'<div class="warn">重点提示：{html.escape(attention)}</div>' if attention else ""
        hint = MISSING_HINTS.get(sid)
        if hint:
            attention_html += (f'<div class="warn">补框提示（{html.escape(hint["text"])}）：<a href="{hint["crop"]}" target="_blank">'
                               f'<img src="{hint["crop"]}" style="max-width:100%;margin-top:5px;border:1px solid #d0a35a;border-radius:5px;display:block" '
                               f'alt="missing line hint"></a>{html.escape(hint["note"])}</div>')
        image_rows.append(f"""
<tr data-sample="{sid}">
  <td class="sid"><b>{sid}</b><br>task {sample['task_id']} · 自动 {auto_n} 行 / 待确认 {unc_n} 行<br><small>不确定行：{html.escape(unc_nos)}</small>{attention_html}</td>
  <td><a href="a_fb3_overlays/{sid}.jpg" target="_blank"><img class="ov" src="a_fb3_overlays/{sid}.jpg" alt="{sid} overlay" loading="lazy"></a><div class="links"><a href="a_fb3_overlays/{sid}.jpg" target="_blank">看整图大图</a> · <a href="../handoffs/a_fb3_previews/{sid}.jpg" target="_blank">原图预览</a></div></td>
  <td class="fill">
    <label>整图检查<br><select class="decision">
      <option value="">— 请选择 —</option><option value="通过">通过：未发现漏标/多余或错位框</option>
      <option value="需修正">需修正（请在备注写清楚）</option>
    </select></label>
    <label>需修正/漏标说明<br><textarea class="note" rows="3" placeholder="例如：顶部漏 2 行（写大致位置/文字）；L05 框住两行需拆；右下角马赛克不用标"></textarea></label>
  </td>
</tr>""")
    img_page = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>FB3 整图扫漏检查</title>
<style>
body{font-family:"Microsoft YaHei",Arial,sans-serif;margin:0;background:#f3f5f7;color:#172026}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #dde3e8;padding:12px 20px}
h1{margin:0 0 4px;font-size:19px}.hint{color:#4a5a66;font-size:13px;line-height:1.65}
.meta{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:13px}
.meta input{padding:5px 8px;border:1px solid #b9c5cf;border-radius:6px}.bar{margin-left:auto;font-weight:700}
button{background:#0b6bcb;color:#fff;border:0;border-radius:8px;padding:8px 13px;font-size:13px;cursor:pointer}
button:disabled{background:#9bb5cc;cursor:not-allowed}button.ghost{background:#fff;color:#0b6bcb;border:1px solid #0b6bcb}
table{border-collapse:collapse;width:100%;background:#fff;table-layout:fixed}th,td{border-bottom:1px solid #e3e8ec;padding:9px 11px;vertical-align:top;font-size:13px}
th{background:#eef2f6;text-align:left;position:sticky;top:0}td.sid{width:220px;font-family:Consolas,monospace;font-size:11px;word-break:break-word}
td .ov{width:100%;max-width:620px;border:1px solid #b9c5cf;border-radius:6px;display:block;cursor:zoom-in;background:#fff}.links{margin-top:3px;font-size:12px}
.legend{font-size:12px;color:#4a5a66;margin-top:4px}.blue{color:#146ee6;font-weight:700}.orange{color:#eb780a;font-weight:700}.warn{margin-top:6px;padding:6px 8px;background:#fff4e5;border:1px solid #f0c27b;border-radius:6px;color:#8a4700;font-size:12px;line-height:1.5}
td.fill{width:290px}td.fill label{display:block;margin-bottom:7px;color:#33424e;font-size:12px}td.fill select,td.fill textarea{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid #b9c5cf;border-radius:6px;font-size:13px}
tr.done{background:#f2fbf5}@media(max-width:1100px){table,thead,tbody,tr,td,th{display:block;width:auto}thead{display:none}}
</style></head><body>
<header>
  <h1>FB3 整图扫漏检查（20 张；蓝框=已自动写入，橙框?=待你确认）</h1>
  <div class="hint">请逐张点开大图看：有没有<b>整行漏标</b>、<b>一个框套了两行/几行</b>、<b>框明显偏/套住非文字</b>等整图级问题；不确定行已单独在“不确定文字确认”页处理，这里只需选整图是否通过。
  确实没问题选“通过”；有问题选“需修正”并在备注写清楚（如“顶部商品名漏 2 行”“L03 应拆成两框”）。全部选完导出 CSV。</div>
  <div class="meta">
    <label>复核人姓名 <input id="reviewer" placeholder="陈泳锟"></label>
    <label>复核时间 <input id="reviewedAt" size="18"></label>
    <button class="ghost" id="saveNow">保存进度</button>
    <button id="nextTodo">跳到下一条未填</button>
    <button id="export" disabled>导出整图检查 CSV</button>
    <span class="bar">已确认 <span id="done">0</span>/20</span><span id="msg" style="color:#18864b"></span>
  </div>
</header>
<table><thead><tr><th>样本/统计</th><th>整图叠加预览（点击看大图）<div class="legend"><span class="blue">蓝框=自动行</span> · <span class="orange">橙框?=待确认行</span></div></th><th>整图检查</th></tr></thead>
<tbody id="tb">__ROWS__</tbody></table>
<script>
const KEY='fb3_image_check_v1';const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
function nowLocal(){const d=new Date();const p=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;}
const rows=()=>$$('#tb tr');
function upd(){let n=0;rows().forEach(tr=>{const d=tr.querySelector('.decision').value;if(d){n++;tr.classList.add('done');}else tr.classList.remove('done');});$('#done').textContent=n;$('#export').disabled=n!==rows().length;}
function collect(){return rows().map(tr=>({sample_id:tr.dataset.sample,decision:tr.querySelector('.decision').value,note:(tr.querySelector('.note').value||'').trim()}));}
function save(){localStorage.setItem(KEY,JSON.stringify({reviewer:$('#reviewer').value,reviewedAt:$('#reviewedAt').value,rows:collect()}));}
function restore(){try{const s=JSON.parse(localStorage.getItem(KEY)||'null');if(!s)return;$('#reviewer').value=s.reviewer||'';$('#reviewedAt').value=s.reviewedAt||'';for(const r of s.rows||[]){const tr=rows().find(x=>x.dataset.sample===r.sample_id);if(!tr)continue;tr.querySelector('.decision').value=r.decision||'';tr.querySelector('.note').value=r.note||'';}}catch(e){}}
function csvCell(v){v=String(v??'');return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}
$('#tb').addEventListener('input',()=>{save();upd();});$('#tb').addEventListener('change',()=>{save();upd();});
$('#reviewer').addEventListener('input',save);$('#reviewedAt').addEventListener('input',save);$('#saveNow').onclick=()=>{save();$('#msg').textContent='已保存到本浏览器';setTimeout(()=>$('#msg').textContent='',1500);};
$('#nextTodo').onclick=()=>{const t=rows().find(tr=>!tr.querySelector('.decision').value);if(t){t.scrollIntoView({behavior:'smooth',block:'center'});t.querySelector('.decision').focus();}else $('#msg').textContent='全部已选择';};
$('#export').onclick=()=>{for(const tr of rows()){const d=tr.querySelector('.decision').value;if(!d){alert(`${tr.dataset.sample} 还没选择`);return;}if(d==='需修正'&&!(tr.querySelector('.note').value||'').trim()){alert(`${tr.dataset.sample} 选了需修正，请写备注`);return;}}
const reviewer=$('#reviewer').value.trim(),reviewedAt=$('#reviewedAt').value.trim()||nowLocal();const header=['sample_id','decision','note','reviewer','reviewed_at'];const lines=[header.join(',')];for(const r of collect()){lines.push([r.sample_id,r.decision,r.note,reviewer,reviewedAt].map(csvCell).join(','));}
const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')+'\\r\\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_fb3_image_check_v1_filled.csv';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);$('#msg').textContent='已导出 a_fb3_image_check_v1_filled.csv';};
$('#reviewedAt').value=nowLocal();restore();upd();
</script></body></html>"""
    img_page = img_page.replace("__ROWS__", "\n".join(image_rows))
    IMG_HTML.write_text(inject_lightbox(img_page), encoding="utf-8")

    total_lines = sum(len(s["lines"]) for s in draft["samples"])
    uncertain_lines = len(queue)
    summary = {
        "kind": "a_fb3_ai_draft_summary_v1",
        "project_id": plan["project_id"],
        "reused_samples": {s["sample_id"]: s["draft_origin"] for s in draft["samples"] if s["draft_origin"].startswith("reused_")},
        "score_threshold": SCORE_THRESHOLD,
        "strict_score_threshold": STRICT_SCORE_THRESHOLD,
        "strict_threshold_samples": sorted(DIFFICULT_SAMPLES),
        "manual_watch": MANUAL_WATCH,
        "missing_line_hints": MISSING_HINTS,
        "attention_notes": ATTENTION,
        "total_draft_lines": total_lines,
        "auto_readable_lines": total_lines - uncertain_lines,
        "uncertain_lines": uncertain_lines,
        "uncertain_ratio": round(uncertain_lines / total_lines, 4),
        "per_sample": {s["sample_id"]: {
            "total": len(s["lines"]),
            "auto": sum(1 for r in s["lines"] if r["status"] == "auto"),
            "uncertain": sum(1 for r in s["lines"] if r["status"] == "uncertain"),
            "auto_lines": [r["line_no"] for r in s["lines"] if r["status"] == "auto"],
            "uncertain_lines": [r["line_no"] for r in s["lines"] if r["status"] == "uncertain"],
        } for s in draft["samples"]},
        "reason_counts": dict(Counter(reason.split(":")[0] for row in queue for reason in row["flag_reason"].split(";") if reason)),
        "outputs": {
            "draft_plan": str(OUT_PLAN.relative_to(ROOT)),
            "text_confirm_csv": str(TEXT_CSV.relative_to(ROOT)),
            "text_confirm_html": str(TEXT_HTML.relative_to(ROOT)),
            "image_check_html": str(IMG_HTML.relative_to(ROOT)),
            "line_crops_dir": str(CROPS.relative_to(ROOT)),
            "line_context_dir": str(CONTEXT.relative_to(ROOT)),
            "overlays_dir": str(OVERLAYS.relative_to(ROOT)),
        },
        "note": "AI pre-draft only. 12 overlap images reuse A-reviewed ds-rd3-v1 annotations (still require A whole-image recheck in FB3); 7 new images use PaddleOCR drafts, while 0321 uses a conservative overlap-deduped FB2 saved-prediction fallback because PaddleOCR fragmented the dot-matrix print; all 0321 lines are uncertain; low-confidence/suspicious new lines require A's explicit decisions; no Label Studio write and amounts are not decided here.",
    }
    OUT_SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": total_lines, "auto": total_lines - uncertain_lines,
                      "uncertain": uncertain_lines, "reasons": summary["reason_counts"],
                      "per_sample": {k: (v["total"], v["auto"], v["uncertain"]) for k, v in summary["per_sample"].items()}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
