"""Build AI-candidate amount confirmation sheet, zoom crops and HTML page for FB3.

AI only proposes candidates from enlarged crops; A remains the reviewer and must
confirm every row against the original image before values are recorded as
visual_total_amount.  The blank blind table generated earlier is not modified.
"""

from __future__ import annotations

import csv
import html
import json
import re
from decimal import Decimal

from PIL import Image, ImageOps

from local_label_studio import ROOT
from rd2_lightbox import inject_lightbox

PLAN = ROOT / "data/handoffs/a_fb3_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PREVIEWS = ROOT / "data/handoffs/a_fb3_previews"
CROPS = ROOT / "data/audits/a_fb3_amount_confirm_crops"
CSV_OUT = ROOT / "data/audits/a_fb3_amount_confirm_v1.csv"
HTML_OUT = ROOT / "data/audits/a_fb3_amount_confirm_v1.html"

B_AMOUNT_REVIEW = ROOT / "data/handoffs/received_from_B/FB3_20261228/package/B_FB3_review.json"
PRED_DIR = ROOT / "data/handoffs/a_fb3_paddleocr_predictions"

SPECIAL = {
    "cord_train_0544": {
        "alt": "196000", "evidence": "TotalAmount 196,350（舍入前）/ 刷卡支付 196,000",
        "note": "B 重点：TotalAmount 196,350 before Pembulatan，card payment 196,000；RD3 先验金额为 196000。请对照原图独立决定最终应付取 196000、196350 还是不可靠(null)，不要盲抄 C 修正，并写明理由。",
    },
    "cord_train_0695": {
        "alt": "20000", "evidence": "ICED TT 20,000 / CASH 20,000（无明确最终总额行）",
        "note": "B 重点：仅见 ICED TT 20,000 与 CASH 20,000，无明确最终总额行；请独立判断能否确认 20000，或选不可靠(null)并写明原因（不要把 CASH 直接当总额）。",
    },
    "cord_train_0147": {
        "alt": "17000", "evidence": "TOTAL 17,000（四舍五入后）/ 印刷舍入前 17,001",
        "note": "B 重点：文字 pred-2 应为 1 CHOCO ALMOND；金额需独立复核四舍五入后 17,000 与印刷舍入前 17,001，RD3 先验为 17000；请对照原图决定并写依据。",
    },
    "cord_train_0733": {
        "alt": "", "evidence": "B 仅核对文字，未给金额候选",
        "note": "B 重点：文字应为 4001-Plastic Bag Small（保留前导 4001）；B 未给金额候选，请对照原图放大区确认最终总额或选不可靠(null)。",
    },
    "cord_train_0321": {
        "alt": "", "evidence": "B 仅核对文字，未给金额候选；草稿底部可见 TOTAL 等行",
        "note": "B 重点：文字错误为 1 Creamed Spinach；B 未给金额候选，请对照原图放大区确认最终应付或选不可靠(null)（勿抄小计/服务费/税）。",
    },
    "cord_train_0295": {
        "alt": "62502.25", "evidence": "B 说明原图 TOTAL 为 62,502.25",
        "note": "B 重点：原图 TOTAL 为 62,502.25，C 文本漏掉该总额；RD3 先验金额为 20000，需你重新确认是否取 62502.25 或不可靠(null)，并写明依据。",
    },
}


def norm_amount(value) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace(",", "")
    if not text:
        return ""
    d = Decimal(text)
    if d == d.to_integral():
        return str(int(d))
    return format(d.normalize(), "f")


def amount_window(item: dict, width: int, height: int) -> tuple[int, int, int, int]:
    sid = item["sample_id"]
    entries = []
    if item.get("origin") == "reused" and item.get("prior_annotation"):
        snap = item["prior_annotation"]["snapshot"]
        ann = json.loads((ROOT / "data/snapshots" / snap / "annotations" / f"{sid}.json").read_text(encoding="utf-8"))
        for line in ann["lines"]:
            if line.get("legible") and line.get("text"):
                entries.append((line["bbox"], line["text"]))
    else:
        payload = json.loads((PRED_DIR / f"{sid}.json").read_text(encoding="utf-8"))
        raw = payload["raw"]["res"]
        for box, text in zip(raw.get("rec_boxes", []), raw.get("rec_texts", [])):
            entries.append(([int(round(v)) for v in box], text or ""))
    pattern = re.compile(r"(grand\s*total|total|jumlah|due|bayar|tagihan)", re.I)
    matches = [bbox for bbox, text in entries if pattern.search(text or "")]
    if matches:
        y1 = min(int(b[1]) for b in matches)
        y2 = max(int(b[3]) for b in matches)
        top = max(0, y1 - 220)
        bottom = min(height, y2 + 500)
        if bottom - top < 280:
            bottom = min(height, top + 460)
        return (0, top, width, bottom)
    return (0, int(height * 0.35), width, height)


def main() -> None:
    for path in (CSV_OUT, HTML_OUT):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    tasks = plan["tasks"]
    if len(tasks) != 20:
        raise ValueError("Expected 20 FB3 tasks")
    CROPS.mkdir(parents=True, exist_ok=True)
    review = {row["sample_id"]: row for row in json.loads(B_AMOUNT_REVIEW.read_text(encoding="utf-8"))["rows"]}
    rows = []
    for rank, item in enumerate(tasks, 1):
        sid = item["sample_id"]
        review_row = review[sid]
        with Image.open(IMAGES / f"{sid}.png") as image:
            width, height = image.size
            win = amount_window(item, width, height)
            crop = ImageOps.autocontrast(image.convert("RGB").crop(win), cutoff=0.5)
            factor = max(1.0, 1300 / crop.width)
            crop = crop.resize((int(crop.width * factor), int(crop.height * factor)), Image.LANCZOS)
            crop.save(CROPS / f"{sid}.jpg", quality=92)
        prior_total = (item.get("prior_annotation") or {}).get("total_amount")
        if sid in SPECIAL:
            spec = SPECIAL[sid]
            cand, evidence, confidence, note = "", spec["evidence"], "需你判", spec["note"]
            alt = spec["alt"]
        elif review_row.get("review_status") == "visible_total_matches" and review_row.get("B_AI_assisted_proposal"):
            cand = norm_amount(review_row["B_AI_assisted_proposal"])
            alt = ""
            evidence = "B 逐图核对意见"
            confidence = "高"
            note = f"{review_row.get('visible_evidence_note', '')}；最终金额仍须 A 对照原图独立确认。"
        elif prior_total is not None:
            cand = ""
            alt = norm_amount(prior_total)
            evidence = "既有 RD3 标注金额（复用先验，非 B 金额确认）"
            confidence = "复用先验"
            note = f"{review_row.get('visible_evidence_note', '')}；B 未给金额候选，先验金额仅供对照，请 A 对照原图确认或选 null。"
        else:
            cand = ""
            alt = ""
            evidence = "无明确候选，需 A 判断"
            confidence = "需你判"
            note = f"{review_row.get('visible_evidence_note', '')}；B 未给可用候选，请对照原图确认或选 null。"
        rows.append({
            "rank": rank, "sample_id": sid,
            "task_url": f"http://127.0.0.1:8080/projects/{plan['project_id']}/data?task={item['task_id']}",
            "preview": f"../handoffs/a_fb3_previews/{sid}.jpg",
            "amount_crop": f"a_fb3_amount_confirm_crops/{sid}.jpg",
            "crop_px": f"{win[0]},{win[1]},{win[2]},{win[3]} / {width}x{height}",
            "ai_candidate_amount": cand,
            "ai_alt_amount": alt,
            "ai_evidence_line": evidence, "ai_confidence": confidence, "ai_note": note,
            "final_amount": cand if confidence == "高" else "",
            "decision": "", "review_note": "",
        })
    with CSV_OUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    templates = []
    for row in rows:
        r = html.escape
        badge_cls = "hi" if row["ai_confidence"] == "高" else "need"
        candidate_text = "（AI 候选：" + r(row["ai_alt_amount"]) + "）" if row["ai_confidence"] != "高" else r(row["ai_candidate_amount"])
        templates.append(f"""
<tr data-rank="{row['rank']}" data-sample="{r(row['sample_id'])}" data-candidate="{r(row['ai_candidate_amount'] or row['ai_alt_amount'])}" data-confidence="{r(row['ai_confidence'])}">
  <td class="num">{row['rank']}</td>
  <td class="sid">{r(row['sample_id'])}</td>
  <td><a href="{r(row['amount_crop'])}" target="_blank"><img class="crop" src="{r(row['amount_crop'])}" alt="{r(row['sample_id'])} 总额区放大" loading="lazy"></a>
      <div class="links"><a href="{r(row['amount_crop'])}" target="_blank">看大图</a> · <a href="{r(row['preview'])}" target="_blank">原图预览</a></div></td>
  <td class="ai">
      <div><span class="badge {badge_cls}">{r(row['ai_confidence'])}</span> 依据行：<b>{r(row['ai_evidence_line'])}</b></div>
      <div class="cand">AI 候选：<b>{candidate_text}</b></div>
      <div class="note">{r(row['ai_note'])}</div>
  </td>
  <td class="fill">
      <label>最终金额<br><input class="amount" inputmode="decimal" placeholder="纯数字，如 31500 或 9500.50" value="{r(row['final_amount'])}"></label>
      <label>你的决定<br><select class="decision">
        <option value="">— 请选择 —</option>
        <option value="确认">确认金额</option>
        <option value="不可靠(null)">不可靠(null)</option>
      </select></label>
      <label>备注<br><input class="rnote" placeholder="如：读了 TOTAL 行 / 反光无法确认" value=""></label>
  </td>
</tr>""")

    page = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>FB3 金额候选确认（对照原图独立确认）</title>
<style>
body{font-family:"Microsoft YaHei",Arial,sans-serif;margin:0;background:#f3f5f7;color:#172026}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #dde3e8;padding:14px 22px}
h1{margin:0 0 6px;font-size:20px} .hint{color:#4a5a66;font-size:13px;line-height:1.7}
.meta{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:13px}
.meta input{padding:5px 8px;border:1px solid #b9c5cf;border-radius:6px}
.bar{margin-left:auto;font-weight:700}
button{background:#0b6bcb;color:#fff;border:0;border-radius:8px;padding:9px 14px;font-size:14px;cursor:pointer}
button:disabled{background:#9bb5cc;cursor:not-allowed}
button.ghost{background:#fff;color:#0b6bcb;border:1px solid #0b6bcb}
table{border-collapse:collapse;width:100%;background:#fff;table-layout:fixed}
th,td{border-bottom:1px solid #e3e8ec;padding:10px 12px;vertical-align:top;font-size:13px}
th{background:#eef2f6;text-align:left;position:sticky;top:0}
td.num{width:38px;text-align:center;color:#5a6b78}
td.sid{width:150px;font-family:Consolas,monospace;font-size:12px;word-break:break-all}
td .crop{width:100%;max-width:460px;border:1px solid #b9c5cf;border-radius:6px;display:block;cursor:zoom-in;background:#fff}
.links{margin-top:4px;font-size:12px}
.ai{width:300px}.cand{font-size:15px;margin:4px 0}.note{color:#4a5a66}
.badge{display:inline-block;padding:1px 7px;border-radius:10px;color:#fff;font-size:12px}
.badge.hi{background:#18864b}.badge.need{background:#c2570b}
td.fill{width:230px}
td.fill label{display:block;margin-bottom:8px;color:#33424e;font-size:12px}
td.fill input,td.fill select{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid #b9c5cf;border-radius:6px;font-size:14px}
tr.done{background:#f2fbf5}
td.fill input:disabled,td.fill select:disabled{background:#f1f4f7;color:#8a9aa6}
@media(max-width:1100px){table,thead,tbody,tr,td,th{display:block;width:auto}thead{display:none}}
</style></head><body>
<header>
  <h1>FB3 金额候选确认页（AI 只给候选，A 必须逐张对照原图/放大裁图确认）</h1>
  <div class="hint">每行请对照“总额区放大裁图/原图预览”确认最终应付总额（Total / Grand Total / 合计 等，非小计、税额、实付或找零）。
  明确行 AI 候选已预填，核对无误请选“确认金额”；不对请直接改数字再选“确认”；不可靠请选“不可靠(null)”并在备注写原因（反光/模糊/遮挡/裁切/字迹不清）。
  <b>请先独立看原图/裁图，再参考 AI 候选</b>；最终提交前每一行都需要你的选择。</div>
  <div class="meta">
    <label>复核人姓名 <input id="reviewer" placeholder="陈泳锟"></label>
    <label>复核时间 <input id="reviewedAt" size="18"></label>
    <button class="ghost" id="saveNow">保存进度</button>
    <button id="nextTodo">跳到下一条待确认</button>
    <button id="export" disabled>导出确认 CSV</button>
    <span class="bar">已确认 <span id="done">0</span>/20</span>
    <span id="msg" style="color:#18864b"></span>
  </div>
</header>
<table><thead><tr><th>#</th><th>样本</th><th>总额区放大裁图（点击可看大图）</th><th>AI 候选与依据（仅参考）</th><th>你的复核</th></tr></thead>
<tbody id="tb">
__ROWS__
</tbody></table>
<div style="padding:18px 22px;color:#5a6b78;font-size:12px">数据：FB3 20 张；AI 只从放大图读取候选，最终金额以你在本页的逐条确认为准；导出 CSV 交给脚本写入审核记录与快照。</div>
<script>
const KEY='fb3_amount_confirm_v1';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
function nowLocal(){const d=new Date();const p=n=>String(n).padStart(2,'0');return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;}
function rows(){return $$('#tb tr');}
function updateProgress(){let n=0;rows().forEach(tr=>{const dec=tr.querySelector('.decision').value;if(dec){n++;tr.classList.add('done');}else{tr.classList.remove('done');}});$('#done').textContent=n;$('#export').disabled=n!==rows().length;return n;}
function collect(){return rows().map(tr=>({rank:tr.dataset.rank,sample_id:tr.dataset.sample,decision:tr.querySelector('.decision').value,final_amount:(tr.querySelector('.amount').value||'').trim(),review_note:(tr.querySelector('.rnote').value||'').trim(),ai_candidate_amount:tr.dataset.candidate,ai_confidence:tr.dataset.confidence}));}
function save(){localStorage.setItem(KEY,JSON.stringify({reviewer:$('#reviewer').value,reviewedAt:$('#reviewedAt').value,rows:collect()}));}
function restore(){try{const s=JSON.parse(localStorage.getItem(KEY)||'null');if(!s)return;$('#reviewer').value=s.reviewer||'';$('#reviewedAt').value=s.reviewedAt||'';for(const r of s.rows||[]){const tr=rows().find(x=>x.dataset.sample===r.sample_id);if(!tr)continue;tr.querySelector('.decision').value=r.decision||'';tr.querySelector('.amount').value=r.final_amount||'';tr.querySelector('.rnote').value=r.review_note||'';}}catch(e){}}
function validate(exporting){for(const tr of rows()){const dec=tr.querySelector('.decision').value;const amt=(tr.querySelector('.amount').value||'').trim();const note=(tr.querySelector('.rnote').value||'').trim();if(exporting&&!dec)return `第 ${tr.dataset.rank} 行还没选择决定`;if(dec==='确认'){if(!/^\\d+(\\.\\d{1,2})?$/.test(amt))return `第 ${tr.dataset.rank} 行最终金额需为纯数字（最多两位小数，不带货币符号/千分位）`;}if(dec==='不可靠(null)'&&!note)return `第 ${tr.dataset.rank} 行选了不可靠，请在备注写原因`;}return '';}
function csvCell(v){v=String(v??'');return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}
$('#tb').addEventListener('input',()=>{save();updateProgress();});
$('#tb').addEventListener('change',e=>{if(e.target.classList.contains('decision')){const tr=e.target.closest('tr');if(e.target.value==='不可靠(null)'){tr.querySelector('.amount').disabled=true;}else{tr.querySelector('.amount').disabled=false;}save();updateProgress();}});
$('#reviewer').addEventListener('input',save);$('#reviewedAt').addEventListener('input',save);
$('#saveNow').onclick=()=>{save();$('#msg').textContent='已保存到本浏览器';setTimeout(()=>$('#msg').textContent='',1500);};
$('#nextTodo').onclick=()=>{const t=rows().find(tr=>!tr.querySelector('.decision').value);if(t){t.scrollIntoView({behavior:'smooth',block:'center'});t.querySelector('.decision').focus();}else $('#msg').textContent='全部已选择';};
$('#export').onclick=()=>{const err=validate(true);if(err){alert(err);return;}const reviewer=$('#reviewer').value.trim();const reviewedAt=$('#reviewedAt').value.trim()||nowLocal();const header=['rank','sample_id','decision','final_amount','review_note','reviewer','reviewed_at','ai_candidate_amount','ai_confidence'];const lines=[header.join(',')];for(const r of collect()){lines.push([r.rank,r.sample_id,r.decision,r.decision==='不可靠(null)'?'':r.final_amount,r.review_note,reviewer,reviewedAt,r.ai_candidate_amount,r.ai_confidence].map(csvCell).join(','));}const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')+'\\r\\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_fb3_amount_confirm_v1_filled.csv';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);$('#msg').textContent='已导出 a_fb3_amount_confirm_v1_filled.csv';};
rows().forEach(tr=>{tr.querySelector('.decision').value='';});
$('#reviewedAt').value=nowLocal();restore();rows().forEach(tr=>{if(tr.querySelector('.decision').value==='不可靠(null)')tr.querySelector('.amount').disabled=true;});updateProgress();
</script></body></html>"""
    page = page.replace("__ROWS__", "\n".join(templates))
    HTML_OUT.write_text(inject_lightbox(page), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "csv": str(CSV_OUT), "html": str(HTML_OUT),
                      "crops": len(list(CROPS.glob("*.jpg"))),
                      "ai_high": sum(r["ai_confidence"] == "高" for r in rows),
                      "need_human": [r["sample_id"] for r in rows if r["ai_confidence"] != "高"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
