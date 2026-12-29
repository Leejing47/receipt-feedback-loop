"""Build marked crops, per-image sheets, a confirmation CSV and an offline HTML
review page for the RD1 text-review queue.

The crops draw a thin red frame around the exact annotated box so the target
line is unambiguous.  Candidate readings are only AI suggestions; every row
must be confirmed visually by a human before anything is written back.
"""

from __future__ import annotations

import ast
import base64
import csv
import html
import json
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "data" / "audits" / "a_rd1_text_review_queue_v1.csv"
SUGGESTIONS = ROOT / "data" / "audits" / "a_rd1_text_suggestions_v1.json"
OUT_DIR = ROOT / "data" / "audits" / "a_rd1_confirm_crops"
OUT_CSV = ROOT / "data" / "audits" / "a_rd1_text_confirm_v1.csv"
OUT_HTML = ROOT / "data" / "audits" / "a_rd1_text_confirm_v1.html"
IMAGES = ROOT / "datasets" / "a_v0" / "candidate_images_v001" / "images"
FONT_PATH = r"C:\Windows\Fonts\arial.ttf"


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def make_marked_crop(rgb: Image.Image, bbox: list[int]) -> Image.Image:
    width, height = rgb.size
    x1, y1, x2, y2 = bbox
    bw, bh = max(1, x2 - x1), max(1, y2 - y1)
    pad_x = max(24, int(bw * 0.35))
    pad_right = max(120, int(bw * 1.2))
    pad_y = max(10, int(bh * 0.9))
    cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    cx2, cy2 = min(width, x2 + pad_right), min(height, y2 + pad_y)
    crop = rgb.crop((cx1, cy1, cx2, cy2))
    scale = max(2, min(5, 1100 // max(1, crop.width)))
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    draw = ImageDraw.Draw(crop)
    t = 4
    rect = ((x1 - cx1) * scale - t, (y1 - cy1) * scale - t, (x2 - cx1) * scale + t, (y2 - cy1) * scale + t)
    draw.rectangle(rect, outline=(220, 0, 0), width=4)
    return crop


def labeled(crop: Image.Image, title: str) -> Image.Image:
    font = load_font(22)
    bar = 32
    canvas = Image.new("RGB", (max(crop.width, 420), crop.height + bar), "white")
    canvas.paste(crop, (0, bar))
    ImageDraw.Draw(canvas).text((6, 4), title, fill=(160, 0, 0), font=font)
    return canvas


def main() -> None:
    rows = list(csv.DictReader(QUEUE.open(encoding="utf-8-sig", newline="")))
    suggestions: dict[str, dict] = {}
    if SUGGESTIONS.exists():
        suggestions = json.loads(SUGGESTIONS.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    by_sample: dict[str, list[tuple[dict, Image.Image]]] = defaultdict(list)
    by_rank: dict[str, dict] = {}
    for row in rows:
        rank = row["rank"]
        bbox = ast.literal_eval(row["bbox"])
        with Image.open(IMAGES / f"{row['sample_id']}.png") as image:
            crop = make_marked_crop(image.convert("RGB"), bbox)
        path = OUT_DIR / f"{int(rank):02d}_{row['sample_id']}_L{int(row['line_no']):02d}.png"
        crop.save(path)
        by_rank[rank] = {**row, "crop_file": path.name}
        title = f"#{rank} {row['sample_id']} L{row['line_no']} conf={row['ocr_conf'] or '-'} cur={row['current_text'] or '(empty)'}"
        by_sample[row["sample_id"]].append((row, labeled(crop, title[:70])))
    for sid, items in by_sample.items():
        chunk = 8
        for part in range(0, len(items), chunk):
            subset = items[part:part + chunk]
            w = max(img.width for _, img in subset)
            h = sum(img.height for _, img in subset) + 10 * (len(subset) - 1)
            sheet = Image.new("RGB", (w, h), (235, 235, 235))
            y = 0
            for _, img in subset:
                sheet.paste(img, (0, y))
                y += img.height + 10
            suffix = f"_p{part // chunk + 1}" if len(items) > chunk else ""
            sheet.save(OUT_DIR / f"sheet_{sid}{suffix}.png")
    if not suggestions:
        print(f"crops={len(rows)} sheets={len(list(OUT_DIR.glob('sheet_*.png')))}; suggestions file missing, stop before CSV/HTML")
        return
    confirm_rows = []
    for rank in sorted(by_rank, key=int):
        row = by_rank[rank]
        sug = suggestions.get(rank) or suggestions.get(rank.zfill(2), {})
        confirm_rows.append({
            "rank": rank, "sample_id": row["sample_id"], "task_id": row["task_id"],
            "line_no": row["line_no"], "status": row["status"], "ocr_conf": row["ocr_conf"],
            "current_text": row["current_text"], "candidate_text": sug.get("text", ""),
            "candidate_confidence": sug.get("confidence", ""), "candidate_note": sug.get("note", ""),
            "crop": f"a_rd1_confirm_crops/{row['crop_file']}",
            "task_url": f"http://127.0.0.1:8080/projects/7/data?task={row['task_id']}",
            "user_decision": "", "final_text": "", "user_note": "",
        })
    fields = list(confirm_rows[0].keys())
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(confirm_rows)
    build_html(confirm_rows)
    print(f"confirm_rows={len(confirm_rows)} csv={OUT_CSV.name} html={OUT_HTML.name}")


def build_html(rows: list[dict]) -> None:
    parts = ["""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>RD1 文字复核确认表</title>
<style>
body{font-family:"Microsoft YaHei",Arial,sans-serif;margin:18px;background:#f5f6f8;color:#222}
h1{font-size:20px;margin:0 0 8px}
.tip{background:#fff7e6;border:1px solid #ffd591;padding:10px 14px;border-radius:6px;font-size:13px;line-height:1.7;margin-bottom:12px}
table{border-collapse:collapse;width:100%;background:#fff}
th,td{border:1px solid #d9d9d9;padding:6px 8px;vertical-align:top;font-size:13px}
th{background:#fafafa;position:sticky;top:0;z-index:2}
img.crop{max-width:620px;border:1px solid #eee;cursor:zoom-in}
.badge{display:inline-block;padding:1px 7px;border-radius:9px;font-size:12px;color:#fff}
.high{background:#389e0d}.medium{background:#d48806}.low{background:#cf1322}
input[type=text]{width:230px;padding:4px 6px;font-size:13px}
select{padding:4px;font-size:13px}
.meta{color:#666;font-size:12px;margin-top:4px}
button{padding:7px 14px;font-size:14px;margin:8px 8px 8px 0;cursor:pointer}
button.mini{padding:1px 6px;font-size:12px;margin:3px 0 0 4px}
#bar{position:sticky;bottom:0;background:#fff;border-top:2px solid #999;padding:6px 10px;display:flex;gap:12px;align-items:center;z-index:3}
</style></head><body>
<h1>RD1 文字复核确认表（48 条：45 条低置信未改 + 3 条不可读）</h1>
<div class="tip">
<b>怎么用：</b>每行是原图上红框标出的那一条文字。先看左侧放大裁图（点击可看大图），再核对右边“最终文字”：<br>
① 候选正确 → 决策选 <b>确认可读</b>；② 候选不对 → 直接把输入框改成原图上的逐字内容，决策选 <b>确认可读</b>；
③ 原图确实自然不可读（模糊/褪色/遮挡）→ 决策选 <b>标记不可读</b>（文字留空）；④ 污点/噪声/印刷碎片而不是文字行 → 决策选 <b>删除框</b>。<br>
注意：<b>忠于印刷原样</b>，保留大小写、空格和标点；原图印错/缩写也照抄（如 Suo Total、~CASH[133,000]）。改完点页面底部“导出确认 CSV”，把下载的 CSV 发我即可；进度会自动保存在本浏览器。<br>
<b>打开标注页：</b>请用 Edge/Chrome 直接打开本 HTML；点“打开标注页”会在当前标签页跳转到 Label Studio（按浏览器“后退”回来，进度还在）。如果是在预览窗口里点不动，就点“复制链接”粘贴到浏览器地址栏。
</div>
<table><thead><tr><th>#</th><th>图 / 行 / 任务</th><th>红框裁图（点击放大）</th><th>当前文字 / OCR 置信</th><th>AI 候选（需你确认）</th><th>你的决策与最终文字</th></tr></thead><tbody>
"""]
    for r in rows:
        rank = r["rank"]
        conf = r["ocr_conf"]
        sug_conf = r["candidate_confidence"]
        badge_cls = {"high": "high", "medium": "medium", "low": "low"}.get(sug_conf, "medium")
        img_src = r["crop"]
        cur = html.escape(r["current_text"]) or "(empty)"
        cand = html.escape(r["candidate_text"])
        parts.append(f"""<tr data-rank="{rank}">
<td><b>#{rank}</b><br><span class="meta">{html.escape(r['status'])}</span></td>
<td>{r['sample_id']}<br>L{r['line_no']} / task {r['task_id']}<br><a href="{html.escape(r['task_url'])}" target="_self">打开标注页</a>
<button type="button" class="mini" data-url="{html.escape(r['task_url'])}" onclick="copyLink(this)">复制链接</button>
<div class="meta"><a href="{html.escape(r['task_url'])}" target="ls">LS 新窗口</a></div></td>
<td><a href="{img_src}" target="_blank"><img class="crop" src="{img_src}"></a></td>
<td><code>{cur}</code><div class="meta">OCR 置信：{conf or '-'}</div></td>
<td><span class="badge {badge_cls}">{html.escape(sug_conf or 'n/a')}</span> <code>{cand or '(空)'}</code>
<div class="meta">{html.escape(r['candidate_note'])}</div></td>
<td><select data-role="decision">
<option value="">— 待确认 —</option>
<option value="确认可读">确认可读</option>
<option value="标记不可读">标记不可读</option>
<option value="删除框">删除框</option>
</select><br>
<input type="text" data-role="final" value="{cand}" placeholder="最终文字">
<br><input type="text" data-role="note" placeholder="备注（可选）" style="width:230px;margin-top:4px">
</td></tr>
""")
    parts.append("""</tbody></table>
<div id="bar"><button onclick="exportCsv()">导出确认 CSV</button><button onclick="clearProgress()">清空进度</button><span id="stat"></span></div>
<script>
const KEY='rd1_text_confirm_v1';
function rows(){return Array.from(document.querySelectorAll('tbody tr'))}
function restore(){let d={};try{d=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
 rows().forEach(tr=>{let s=d[tr.dataset.rank];if(!s)return;tr.querySelector('[data-role=decision]').value=s.decision||'';tr.querySelector('[data-role=final]').value=s.final||'';tr.querySelector('[data-role=note]').value=s.note||''});updateStat()}
function collect(){let out={};rows().forEach(tr=>{out[tr.dataset.rank]={decision:tr.querySelector('[data-role=decision]').value,final:tr.querySelector('[data-role=final]').value,note:tr.querySelector('[data-role=note]').value}});return out}
function save(){localStorage.setItem(KEY,JSON.stringify(collect()));updateStat()}
function updateStat(){let c=collect();let done=rows().filter(tr=>c[tr.dataset.rank].decision).length;document.getElementById('stat').textContent='已决策 '+done+' / '+rows().length}
document.addEventListener('input',save);document.addEventListener('change',e=>{if(e.target.dataset.role==='decision'&&e.target.value==='标记不可读'){const f=e.target.closest('td').querySelector('[data-role=final]');f.value='';save()}});
function clearProgress(){if(confirm('确定清空所有决策？')){localStorage.removeItem(KEY);location.reload()}}
function copyLink(btn){const u=btn.dataset.url;const done=()=>{btn.textContent='已复制';setTimeout(()=>btn.textContent='复制链接',1500)};const fallback=()=>{const ta=document.createElement('textarea');ta.value=u;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');done()}catch(e){prompt('请手动复制：',u)}document.body.removeChild(ta)};if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(u).then(done).catch(fallback)}else{fallback()}}
function exportCsv(){let c=collect();let pending=rows().filter(tr=>!c[tr.dataset.rank].decision).length;if(pending&&!confirm('还有 '+pending+' 条未决策，仍要导出吗？'))return;
 let head=['rank','sample_id','task_id','line_no','decision','final_text','note'];let lines=[head.join(',')];
 rows().forEach(tr=>{let s=c[tr.dataset.rank];let f=s.final;if(s.decision==='标记不可读'||s.decision==='删除框')f='';let vals=[tr.dataset.rank,tr.children[1].innerText.split('\\n')[0],tr.children[1].innerText.match(/task (\\d+)/)?.[1]||'',tr.children[1].innerText.match(/L(\\d+)/)?.[1]||'',s.decision,f,s.note].map(v=>'"'+String(v).replace(/"/g,'""')+'"');lines.push(vals.join(','))});
 let blob=new Blob(['\\ufeff'+lines.join('\\r\\n')],{type:'text/csv;charset=utf-8'});let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_rd1_text_confirm_v1_filled.csv';a.click()}
restore();
</script></body></html>""")
    OUT_HTML.write_text("".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main()
