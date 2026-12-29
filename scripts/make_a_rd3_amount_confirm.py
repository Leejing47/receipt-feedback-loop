"""Build AI-candidate amount confirmation sheet, zoom crops and HTML page for RD3.

AI only proposes candidates from enlarged crops; A remains the reviewer and must
confirm every row against the original image before values are recorded as
visual_total_amount.  The blank blind table generated earlier is not modified.
"""

from __future__ import annotations

import csv
import html
import json

from PIL import Image, ImageOps

from local_label_studio import ROOT
from rd2_lightbox import inject_lightbox

PLAN = ROOT / "data/handoffs/a_rd3_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PREVIEWS = ROOT / "data/handoffs/a_rd3_previews"
CROPS = ROOT / "data/audits/a_rd3_amount_confirm_crops"
CSV_OUT = ROOT / "data/audits/a_rd3_amount_confirm_v1.csv"
HTML_OUT = ROOT / "data/audits/a_rd3_amount_confirm_v1.html"

# sample_id: (candidate amount, evidence line, confidence, note, crop window x1,y1,x2,y2)
CANDIDATES = {
    "cord_train_0603": ("81000", "Total..", "高", "Total 81,000；ITEMS 4 合计 73,638 + VAT 10% 7,364 = 81,002，Rounding -2，KREDIT BCA 81,000。", (0, 1100, 1080, 1420)),
    "cord_train_0579": ("20000", "TOTAL", "需你判", "小票较淡/模糊：可见 Popcorn Salt (S) 20,000，另见 20,000、50,000、30,000 几行；若按 TOTAL 20,000、CASH 50,000、CHANGED 30,000 推算则自洽。请放大确认 TOTAL 到底是 20000 还是其他；无法确认选 null。", (0, 330, 576, 610)),
    "cord_train_0241": ("49500", "Total", "高", "明细 17,272 + 11,818 + 15,000 + 909 = 44,999；Sub Total 44,999；P.Rest 10% 4,500 后 Total 49,500；Kupon 50,000 / Sisa Bayar 500。", (0, 390, 576, 710)),
    "cord_train_0783": ("50000", "TOTAL", "高", "1 Caramel Medium 50,000；TOTAL 50,000；CASH 50,000；CHANGED 0。", (0, 450, 576, 720)),
    "cord_train_0509": ("53999", "TOTAL/TL", "需你判", "上方 HAI CMP SPC 49,090 + TX1 4,909 = 53,999；放大图在 CASH 前似见 53,999（小票 TOTAL 行 OCR 不稳）。请确认最终应付是 53999、54000 或其他；无法确认选 null。", (0, 480, 576, 720)),
    "cord_train_0660": ("115500", "Grand Total", "高", "3 件原价 70,000 各 -31,500 后与 Total Discount 94,500 对应；Grand Total 115,500；Card payment Debit 115,500。", (0, 830, 960, 1080)),
    "cord_train_0671": ("20000", "Total", "需你判", "1 Lychee Tea 20,000；放大可见多处 20,000、CASH 50,000、Kembalian 30,000，推测 TOTAL 20,000；小票小且 OCR 对行名不稳，请对照原图确认；无法确认选 null。", (0, 250, 432, 470)),
    "cord_train_0191": ("33500", "TOTAL", "高", "HARGA JUAL 33,500；TOTAL 33,500；TUNAI 50,000；KEMBALI 16,500。", (300, 580, 960, 850)),
    "cord_train_0400": ("110000", "Total...", "高", "ITEMS 5 小计 100,003 + VAT 10% 10,000 = 110,003；Before Rounding 110,003，Rounding -3，Total 110,000；BCA ECR 110,000。", (0, 470, 576, 690)),
    "cord_train_0450": ("21000", "TOTAL", "高", "明细 9,000 + 12,000 = 21,000；TOTAL 21,000；CASH 21,000。", (500, 1580, 2304, 2180)),
    "cord_train_0725": ("72500", "TOTAL", "高", "明细 24,000 + 13,000 + 16,500 + 19,000 = 72,500；TOTAL 72,500；CASH 72,500；CHANGE 0。", (500, 1400, 2304, 2300)),
    "cord_train_0506": ("20000", "TOTAL", "需你判", "小票局部较模糊；可见 -20,000、TOTAL 旁 20,000、CASH 50,000、CHANGE 30,000（50,000-30,000=20,000 自洽）。请放大确认 TOTAL 是否为 20000；无法确认选 null。", (0, 700, 864, 1000)),
    "cord_train_0574": ("57900", "GRAND TOTAL", "高", "TOTAL 52,636；TAX 10% 5,264；GRAND TOTAL 57,900；TUNAI 60,000；KEMBALI 2,100。", (0, 1740, 1836, 2340)),
    "cord_train_0503": ("40000", "CASH/合计", "需你判", "明细 22,727 + 3x4,545(13,635) = 36,362；TAX1 ST 36,362 + PB 1 Rp3,636 + DIFFER Rp2 = 40,000，CASH 旁似为 40,000。请放大确认最终应付是否 40000；无法确认选 null。", (0, 200, 576, 680)),
    "cord_train_0795": ("48000", "GRAND TOTAL", "高", "TOTAL 43,636；TAX 10% 约 4,364；GRAND TOTAL 48,000；TUNAI 50,000；KEMBALI 2,000。金额区略糊，请以原图复核；无法确认选 null。", (350, 2300, 2304, 3100)),
    "cord_train_0304": ("35000", "GRANDTOTAL", "高", "明细 25,000 + 0 + 5,000 + 0 + 5,000 = 35,000；SUB TOTAL / GRANDTOTAL 35,000；CASH(IDR) 50,000；CHANGE DUE 15,000。", (0, 740, 864, 1060)),
    "cord_train_0324": ("39200", "TOTAL", "高", "Subtotal 35,636.36 + Tax 10% 3,563.64 = 39,200.00；TOTAL 39,200.00；Paid 39,200.00。", (0, 760, 864, 1080)),
    "cord_train_0454": ("45000", "TOTAL", "高", "明细 12,500 + 12,500 + 20,000 = 45,000；TOTAL 45,000；CASH 50,000；CHANGE 5,000。", (500, 1620, 2304, 2420)),
    "cord_train_0037": ("13500", "Total / T-CASH", "需你判", "复用 FB1 已复核标注与金额：SUBTOTAL 12,273 + TAX 10% 1,227 = 13,500；请对照原图复查（B 也点名 0037 与 FB1 重叠需复查）；如有不同请直接改金额。", (120, 620, 864, 1020)),
    "cord_train_0630": ("574255", "TOTAL", "高", "SUBTOTAL 492,500 + SC 6% 29,550 + PB1 10% 52,205 = 574,255；TOTAL 574,255；Master 574,255。", (0, 620, 864, 960)),
}


def main() -> None:
    for path in (CSV_OUT, HTML_OUT):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    tasks = json.loads(PLAN.read_text(encoding="utf-8"))["tasks"]
    if len(tasks) != 20:
        raise ValueError("Expected 20 RD3 tasks")
    CROPS.mkdir(parents=True, exist_ok=True)
    rows = []
    for rank, item in enumerate(tasks, 1):
        sid = item["sample_id"]
        cand, evidence, confidence, note, win = CANDIDATES[sid]
        with Image.open(IMAGES / f"{sid}.png") as image:
            crop = ImageOps.autocontrast(image.convert("RGB").crop(win), cutoff=0.5)
            factor = max(1.0, 1300 / crop.width)
            crop = crop.resize((int(crop.width * factor), int(crop.height * factor)), Image.LANCZOS)
            crop.save(CROPS / f"{sid}.jpg", quality=92)
            width, height = image.size
        rows.append({
            "rank": rank, "sample_id": sid,
            "task_url": f"http://127.0.0.1:8080/projects/9/data?task={item['task_id']}",
            "preview": f"../handoffs/a_rd3_previews/{sid}.jpg",
            "amount_crop": f"a_rd3_amount_confirm_crops/{sid}.jpg",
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
<html lang="zh-CN"><head><meta charset="utf-8"><title>RD3 金额候选确认（对照原图独立确认）</title>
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
  <h1>RD3 金额候选确认页（AI 只给候选，A 必须逐张对照原图/放大裁图确认）</h1>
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
<div style="padding:18px 22px;color:#5a6b78;font-size:12px">数据：RD3 20 张；AI 只从放大图读取候选，最终金额以你在本页的逐条确认为准；导出 CSV 交给脚本写入审核记录与快照。</div>
<script>
const KEY='rd3_amount_confirm_v1';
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
$('#export').onclick=()=>{const err=validate(true);if(err){alert(err);return;}const reviewer=$('#reviewer').value.trim();const reviewedAt=$('#reviewedAt').value.trim()||nowLocal();const header=['rank','sample_id','decision','final_amount','review_note','reviewer','reviewed_at','ai_candidate_amount','ai_confidence'];const lines=[header.join(',')];for(const r of collect()){lines.push([r.rank,r.sample_id,r.decision,r.decision==='不可靠(null)'?'':r.final_amount,r.review_note,reviewer,reviewedAt,r.ai_candidate_amount,r.ai_confidence].map(csvCell).join(','));}const blob=new Blob(['\\ufeff'+lines.join('\\r\\n')+'\\r\\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='a_rd3_amount_confirm_v1_filled.csv';document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);$('#msg').textContent='已导出 a_rd3_amount_confirm_v1_filled.csv';};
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
