"""Build AI-candidate amount confirmation sheet, zoom crops and HTML page for RD1.

AI only proposes candidates from the enlarged images; A remains the reviewer and
must confirm every row against the original image before values are recorded as
visual_total_amount.
"""

from __future__ import annotations

import csv
import html
import json

from PIL import Image, ImageOps

from local_label_studio import ROOT

PLAN = ROOT / "data/handoffs/a_rd1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PREVIEWS = ROOT / "data/handoffs/a_rd1_previews"
CROPS = ROOT / "data/audits/a_rd1_amount_crops"
CSV_OUT = ROOT / "data/audits/a_rd1_amount_confirm_v1.csv"
HTML_OUT = ROOT / "data/audits/a_rd1_amount_confirm_v1.html"

# (candidate amount text, evidence line, confidence, note, crop window x1,y1,x2,y2)
CANDIDATES = {
    "cord_train_0080": ("17999", "Grand Total", "高", "Grand Total 17,999；Sub Total 16,363 + Pajak Resto 1,636。", (300, 2180, 2100, 2620)),
    "cord_train_0794": ("1220500", "Total", "高", "Total 1,220,500；Tunai 1,250,000 / Kembali 29,500。", (200, 1010, 1080, 1350)),
    "cord_train_0416": ("133000", "GRAND TOTAL", "高", "GRAND TOTAL 133,000；~CASH[133,000]，Change 0。", (350, 2660, 2150, 3100)),
    "cord_train_0070": ("178200", "TOTAL", "高", "TOTAL 178,200；SUBTTL 150,000 + Service Charge 12,000 + TAX 16,200。", (300, 2800, 2100, 3140)),
    "cord_train_0012": ("96000", "Total", "高", "Total 96,000；VAT 10% 8,728、Rounding -3、DEBIT BCA 96,000。", (0, 545, 576, 780)),
    "cord_train_0544": ("196350", "Total Amount", "需你判", "Total Amount 196,350.00；随后 Pembulatan -350.00，KARTU CREDIT 196,000.00。最终应付填 196350 还是 196000 请你定。", (40, 770, 648, 1090)),
    "cord_train_0272": ("16500", "TOTAL", "高", "TOTAL 16,500；CASH 50,000 / CHANGE 33,500。", (0, 740, 960, 1050)),
    "cord_train_0650": ("76000", "TL", "高", "TL 76,000；CASH 100,000、CG 24,000（100,000-24,000=76,000）。", (380, 1400, 1800, 1980)),
    "cord_train_0337": ("72600", "Total", "高", "Total 72,600；Subtotal 66,000 + Pajak 6,600；DEBIT Card 72,600。", (180, 930, 1060, 1270)),
    "cord_train_0540": ("31500", "Total", "高", "Total 31,500；Sub Total 28,636 + P.Rest 10% 2,864；Cash 50,000 / Kembali 18,500。", (240, 510, 864, 960)),
    "cord_train_0779": ("14999", "TOTAL", "高", "TOTAL 14,999；CASH 20,000 / CHANGE 5,001。", (220, 1630, 1660, 2330)),
    "cord_train_0661": ("100000", "Total", "高", "Total 100,000；Sub Total 90,909 + PB1 10% 9,091；Voucher Payment 100,000。", (0, 870, 864, 1200)),
    "cord_train_0156": ("27300", "TOTAL", "高", "TOTAL 27,300；CASH 50,000 / CHANGE 22,700。", (40, 420, 560, 680)),
    "cord_train_0295": ("20000", "Take Away Total", "高", "Take Away Total 20,000；Cash 20,000（字迹较淡，可放大核对）。", (90, 920, 864, 1280)),
    "cord_train_0514": ("35000", "TOTAL", "高", "TOTAL 35,000；CASH 100,000 / CHANGE 65,000。", (110, 440, 864, 810)),
    "cord_train_0147": ("17001", "1 Total", "需你判", "1 Total 17,001，随后 ++Rounding -1、FLAZZ 17,000。最终应付填 17001 还是 17000 请你定。", (70, 690, 1152, 1170)),
    "cord_train_0244": ("48000", "GRAND TOTAL", "高", "GRAND TOTAL 48,000；TOTAL 43,636 + TAX 10% 4,364；TUNAI 50,000 / KEMBALI 2,000。", (0, 840, 864, 1250)),
    "cord_train_0247": ("72000", "Total", "高", "Total 72,000；OVO 72,000 / Kembali 0。", (140, 660, 1060, 1000)),
    "cord_train_0555": ("90000", "CARD2", "需你判", "Total 行右侧被反光/笔迹遮挡（只见 on 000）；CARD2 90,000，明细 88,000+0+2,000=90,000。请确认是否 90000。", (180, 620, 1090, 900)),
    "cord_train_0535": ("14000", "TOTAL", "需你判", "TOTAL 看起来是 14,000，但整张很淡、重复打印发虚，请放大确认是否 14000（或其它）。", (100, 760, 864, 1120)),
}


def main() -> None:
    for path in (CSV_OUT, HTML_OUT):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    tasks = json.loads(PLAN.read_text(encoding="utf-8"))["tasks"]
    CROPS.mkdir(parents=True, exist_ok=True)
    rows = []
    for rank, item in enumerate(tasks, 1):
        sid = item["sample_id"]
        cand, evidence, confidence, note, win = CANDIDATES[sid]
        with Image.open(IMAGES / f"{sid}.png") as image:
            crop = ImageOps.autocontrast(image.convert("RGB").crop(win), cutoff=0.5)
            factor = max(1.0, 1300 / crop.width)
            crop = crop.resize((int(crop.width * factor), int(crop.height * factor)), Image.LANCZOS)
            crop_path = CROPS / f"{sid}.jpg"
            crop.save(crop_path, quality=92)
            width, height = image.size
        rows.append({
            "rank": rank, "sample_id": sid,
            "task_url": f"http://127.0.0.1:8080/projects/7/data?task={item['task_id']}",
            "preview": f"../handoffs/a_rd1_previews/{sid}.jpg",
            "amount_crop": f"a_rd1_amount_crops/{sid}.jpg",
            "crop_px": f"{win[0]},{win[1]},{win[2]},{win[3]} / {width}x{height}",
            "ai_candidate_amount": cand if confidence == "高" else "",
            "ai_alt_amount": cand if confidence != "高" else "",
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
<html lang="zh-CN"><head><meta charset="utf-8"><title>RD1 金额候选确认（盲表）</title>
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
td .crop{width:100%;max-width:420px;border:1px solid #b9c5cf;border-radius:6px;display:block;cursor:zoom-in;background:#fff}
.links{margin-top:4px;font-size:12px}
.ai{width:300px}.cand{font-size:15px;margin:4px 0}.note{color:#4a5a66}
.badge{display:inline-block;padding:1px 7px;border-radius:10px;color:#fff;font-size:12px}
.badge.hi{background:#18864b}.badge.need{background:#c2570b}
td.fill{width:230px}
td.fill label{display:block;margin-bottom:8px;color:#33424e;font-size:12px}
td.fill input,td.fill select{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid #b9c5cf;border-radius:6px;font-size:14px}
tr.done{background:#f2fbf5} tr.need-human .sid{color:#c2570b;font-weight:700}
td.fill input:disabled,td.fill select:disabled{background:#f1f4f7;color:#8a9aa6}
.err{color:#b42318;font-size:12px;margin-top:4px;display:none}
@media(max-width:1100px){table,thead,tbody,tr,td,th{display:block;width:auto}thead{display:none}}
</style></head><body>
<header>
  <h1>RD1 金额候选确认页（盲表：只对照原图/放大裁图）</h1>
  <div class="hint">每行请对照“总额区放大裁图/原图预览”确认最终应付总额（Total / Grand Total / Take Away Total 等，非小计、税额、实付或找零）。
  明确行 AI 候选已预填，核对无误请选“确认金额”；不对请直接改数字再选“确认”；不可靠请选“不可靠(null)”并在备注写原因（反光/遮挡/裁切/字迹不清）。
  <b>不要打开 Label Studio 标注页</b>（里面有文字标注会干扰独立复核）。最终提交前每一行都需要你的选择。</div>
  <div class="meta">
    <label>复核人姓名 <input id="reviewer" placeholder="你的姓名"></label>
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
<div style="padding:18px 22px;color:#5a6b78;font-size:12px">数据：RD1 20 张盲表；AI 仅从放大图读取候选，最终金额以你在本页的逐条确认为准；导出 CSV 交给脚本写入审核记录与快照。</div>
<script>
const KEY='rd1_amount_confirm_v1';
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
$('#export').onclick=()=>{const err=validate(true);if(err){alert(err);return;}const reviewer=$('#reviewer').value.trim();const reviewedAt=$('#reviewedAt').value.trim()||nowLocal();const header=['rank','sample_id','decision','final_amount','review_note','reviewer','reviewed_at','ai_candidate_amount','ai_confidence'];const lines=[header.join(',')];for(const r of collect()){lines.push([r.rank,r.sample_id,r.decision,r.decision==='不可靠(null)'?'':r.final_amount,r.review_note,reviewer,reviewedAt,r.ai_candidate_amount,r.ai_confidence].map(csvCell).join(','));}const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')+'\\r\\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_rd1_amount_confirm_v1_filled.csv';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);$('#msg').textContent='已导出 a_rd1_amount_confirm_v1_filled.csv';};
rows().forEach(tr=>{tr.querySelector('.decision').value='';});
$('#reviewedAt').value=nowLocal();restore();rows().forEach(tr=>{if(tr.querySelector('.decision').value==='不可靠(null)')tr.querySelector('.amount').disabled=true;});updateProgress();
</script></body></html>"""
    page = page.replace("__ROWS__", "\n".join(templates))
    HTML_OUT.write_text(page, encoding="utf-8")
    print(json.dumps({"rows": len(rows), "csv": str(CSV_OUT), "html": str(HTML_OUT),
                      "crops": len(list(CROPS.glob("*.jpg"))),
                      "ai_high": sum(r["ai_confidence"] == "高" for r in rows),
                      "need_human": [r["sample_id"] for r in rows if r["ai_confidence"] != "高"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
