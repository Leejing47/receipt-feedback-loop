"""生成 FB1 三张本地确认页（文字 / 整图 / 金额）与待填 CSV。"""

from __future__ import annotations

import csv
import json
from pathlib import Path

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:"Microsoft YaHei",Arial,sans-serif;background:#f4f6f9;color:#1f2937;font-size:14px}
header{position:sticky;top:0;z-index:9;background:#111827;color:#fff;padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header b{font-size:16px}header button{padding:6px 14px;border:0;border-radius:6px;background:#2563eb;color:#fff;cursor:pointer;font-weight:700}
header button.alt{background:#059669}header .prog{margin-left:auto;font-weight:700}
main{max-width:1180px;margin:0 auto;padding:14px}
.note{background:#fffbeb;border:1px solid #f59e0b;border-radius:8px;padding:10px 14px;margin-bottom:14px;line-height:1.6}
.card{background:#fff;border:1px solid #d1d5db;border-radius:10px;padding:12px 14px;margin-bottom:14px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
.card.done{border-color:#10b981;background:#f0fdf4}
.h{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:8px}
.h .id{font-weight:800;font-size:15px}.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:#e5e7eb}
.tag.new{background:#dbeafe;color:#1d4ed8}.tag.reused{background:#d1fae5;color:#047857}.tag.warn{background:#ffedd5;color:#c2410c}
.media{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start;margin:8px 0}
.media img{max-width:100%;border:1px solid #cbd5e1;border-radius:6px;background:#fff}
.crop{max-width:420px;max-height:240px}.ctx{max-width:520px;max-height:300px}.overlay{width:100%;max-width:980px}
.kv{line-height:1.75}.kv code,.cand{background:#111827;color:#f9fafb;padding:1px 6px;border-radius:4px;font-family:Consolas,monospace;word-break:break-all}
.cand{display:inline-block;padding:3px 8px;font-size:15px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px}@media(max-width:760px){.grid2{grid-template-columns:1fr}}
label.f{display:block;font-weight:700;margin-bottom:4px}select,input[type=text],textarea{width:100%;padding:7px 9px;border:1px solid #9ca3af;border-radius:6px;font-size:14px;font-family:inherit}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.btns button{padding:5px 11px;border:1px solid #9ca3af;border-radius:6px;background:#f9fafb;cursor:pointer}
.btns button:hover{background:#e5e7eb}.hint{margin-top:10px;border:1px dashed #f59e0b;border-radius:8px;padding:10px;background:#fff7ed}
details{margin-top:8px}summary{cursor:pointer;font-weight:700;color:#374151}table.lines{border-collapse:collapse;width:100%;margin-top:6px;font-size:12.5px}
table.lines td,table.lines th{border:1px solid #e5e7eb;padding:3px 6px;text-align:left}table.lines td.b{white-space:nowrap;color:#6b7280}
"""

COMMON_JS = r"""
function csvCell(v){v=String(v??'');return /[",\r\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}
function download(name, rows){const lines=rows.map(r=>r.map(csvCell).join(','));const blob=new Blob(['\ufeff'+lines.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.appendChild(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);}
function loadState(key){try{return JSON.parse(localStorage.getItem(key)||'{}');}catch(e){return {};}}
function saveState(key,s){try{localStorage.setItem(key,JSON.stringify(s));}catch(e){}}
"""


def _json_script(rows: list[dict]) -> str:
    payload = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/json" id="rows">{payload}</script>'


def write_text_page(rows: list[dict], csv_path: Path, html_path: Path) -> None:
    header = ["rank", "sample_id", "line_no", "source", "bbox_px", "crop", "ocr_text",
              "ocr_score", "flag_reason", "suggestion", "decision", "final_text", "note"]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for r in rows:
            writer.writerow([r["rank"], r["sample_id"], r["line_no"], r["source"], r["bbox_px"],
                             r["crop"], r["ocr_text"], r["ocr_score"], r["flag_reason"],
                             r["suggestion"], "", "", ""])
    js_rows = [{**r, "header": header} for r in rows]
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>FB1 文字确认 v1</title><style>{CSS}</style></head><body>
<header><b>FB1 文字确认（local-gpu-v1，A 复核）</b><span>逐行对照裁图确认文字/删除框/不可读</span>
<button id="export">导出 a_fb1_text_confirm_v1_filled.csv</button><span class="prog" id="prog"></span></header>
<main>
<div class="note"><b>操作说明：</b>每行先看左侧行裁图与右侧上下文裁图，再决定：<b>确认可读</b>（必要时在“最终文字”里改成原图准确文字）、<b>标记不可读</b>（自然不可读行保框、文字留空）、<b>删除框</b>（人工打码块噪声、分隔线、标志图形等非目标）。来源为 <b>reused</b> 的行是既有 RD1 标注的反馈位置核对，既有文字与 B 反馈候选不同：请对照原图定稿，若既有文字正确则选“保留原标注”。所有选择即时保存在浏览器本地；逐行完成且必须全部有决定后才能导出。</div>
<div id="list"></div>
</main>{_json_script(js_rows)}
<script>{COMMON_JS}
const KEY='a_fb1_text_confirm_v1';const ROWS=JSON.parse(document.getElementById('rows').textContent);let st=loadState(KEY);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const list=document.getElementById('list');
ROWS.forEach(r=>{{
  const card=document.createElement('div');card.className='card';card.id='c_'+r.rank;
  const reused=r.source==='reused';
  const opts=reused?['确认可读','保留原标注','标记不可读','删除框']:['确认可读','标记不可读','删除框'];
  const cand = reused ? `<div class="kv">既有 RD1 标注：<span class="cand">${{esc(r.ocr_text)}}</span>　B 反馈候选：<span class="cand">${{esc(r.suggestion)}}</span></div>` : `<div class="kv">OCR 建议：<span class="cand">${{esc(r.ocr_text)}}</span>　置信度 ${{esc(r.ocr_score)}}</div>`;
  card.innerHTML=`<div class="h"><span class="id">#${{r.rank}} ${{esc(r.sample_id)}} L${{r.line_no}}</span>
    <span class="tag ${{reused?'reused':'new'}}">${{reused?'复用既有标注·反馈位置复核':'OCR 草稿待确认'}}</span>
    <span class="tag warn">${{esc(r.flag_reason)}}</span><span>bbox [${{esc(r.bbox_px)}}]</span></div>
    ${{cand}}
    <div class="media"><a href="${{esc(r.crop)}}" target="_blank"><img class="crop" loading="lazy" src="${{esc(r.crop)}}"></a>
      <a href="${{esc(r.context_crop)}}" target="_blank"><img class="ctx" loading="lazy" src="${{esc(r.context_crop)}}"></a></div>
    <div class="btns">${{opts.map(o=>`<button data-act="${{o}}">${{o}}</button>`).join('')}}</div>
    <div class="grid2"><div><label class="f">决定（必填）</label><select data-k="decision"><option value="">--请选择--</option>${{opts.map(o=>`<option>${{o}}</option>`).join('')}}</select></div>
    <div><label class="f">最终文字（确认可读时必填；不可读/删除留空）</label><input type="text" data-k="final_text" value="${{esc((st[r.rank]&&st[r.rank].final_text)??r.suggestion)}}"></div></div>
    <div style="margin-top:8px"><label class="f">备注（可选）</label><input type="text" data-k="note" value="${{esc((st[r.rank]&&st[r.rank].note)??'')}}"></div>`;
  list.appendChild(card);
  const get=k=>card.querySelector(`[data-k="${{k}}"]`);
  const refresh=()=>{{
    const cur=st[r.rank]||{{}};cur.decision=get('decision').value;cur.final_text=get('final_text').value;cur.note=get('note').value;st[r.rank]=cur;saveState(KEY,st);
    card.classList.toggle('done',!!cur.decision);
    if(cur.decision==='标记不可读'||cur.decision==='删除框') cur.final_text='';
    prog();
  }};
  card.querySelectorAll('.btns button').forEach(btn=>btn.addEventListener('click',()=>{{
    const act=btn.dataset.act;get('decision').value=act;
    if(act==='确认可读') get('final_text').value=r.suggestion||r.ocr_text||'';
    if(act==='保留原标注') get('final_text').value=r.ocr_text||'';
    if(act==='标记不可读'||act==='删除框') get('final_text').value='';
    refresh();
  }}));
  ['decision','final_text','note'].forEach(k=>get(k).addEventListener('input',refresh));
  if(st[r.rank]&&st[r.rank].decision) get('decision').value=st[r.rank].decision;
  refresh();
}});
function prog(){{const done=ROWS.filter(r=>st[r.rank]&&st[r.rank].decision).length;document.getElementById('prog').textContent=`进度 ${{done}}/${{ROWS.length}}`;}}
prog();
document.getElementById('export').addEventListener('click',()=>{{
  const missing=[];ROWS.forEach(r=>{{const c=st[r.rank]||{{}};if(!c.decision) return missing.push(r.rank);
    if(c.decision==='确认可读'&&!(c.final_text||'').trim()) return missing.push(r.rank+'(空文字)');}});
  if(missing.length) return alert('还有未完成/不合法的行：'+missing.join('、'));
  const rows=[ROWS[0].header];ROWS.forEach(r=>{{const c=st[r.rank];let finalText=c.final_text||'';if(c.decision==='标记不可读'||c.decision==='删除框') finalText='';
    rows.push([r.rank,r.sample_id,r.line_no,r.source,r.bbox_px,r.crop,r.ocr_text,r.ocr_score,r.flag_reason,r.suggestion,c.decision,finalText,c.note||'']);}});
  download('a_fb1_text_confirm_v1_filled.csv',rows);document.getElementById('prog').textContent='已导出';
}});
</script></body></html>"""
    html_path.write_text(page, encoding="utf-8")


def write_image_page(rows: list[dict], csv_path: Path, html_path: Path) -> None:
    header = ["rank", "sample_id", "origin", "decision", "note"]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for r in rows:
            writer.writerow([r["rank"], r["sample_id"], r["origin"], "", ""])
    js_rows = [{**r, "header": header} for r in rows]
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>FB1 整图检查 v1</title><style>{CSS}</style></head><body>
<header><b>FB1 整图检查（A 复核）· 20 图</b><span>12 张新图整图核对 + 8 张复用标注反馈位置核对</span>
<button id="export">导出 a_fb1_image_check_v1_filled.csv</button><span class="prog" id="prog"></span></header>
<main>
<div class="note"><b>操作说明：</b>逐图展开大图与逐行文本。新图选择“通过”或“需修正”；复用图（RD1/RD2 既有最终标注）请核对反馈位置与叠加框，选择“复用通过”或“需修正”。如发现漏框/错框/误标，请在备注中写清样本、行号、期望文字/坐标或参照补漏候选，A 之后在回填脚本中按你的备注落实（补漏候选仅在你同意时加入）。完成后点击右上角导出。</div>
<div id="list"></div>
</main>{_json_script(js_rows)}
<script>{COMMON_JS}
const KEY='a_fb1_image_check_v1';const ROWS=JSON.parse(document.getElementById('rows').textContent);let st=loadState(KEY);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const list=document.getElementById('list');
ROWS.forEach(r=>{{
  const card=document.createElement('div');card.className='card';card.id='c_'+r.rank;const reused=r.origin==='reused';
  const opts=reused?['复用通过','需修正']:['通过','需修正'];
  const lineRows=r.lines.map(l=>`<tr><td>${{l.line_no}}</td><td class="b">[${{esc(l.bbox_px)}}]</td><td>${{l.legible?'可读':'不可读'}}</td><td>${{esc(l.text)}}</td><td>${{esc(l.note||'')}}</td></tr>`).join('');
  const hints=(r.missing_hints||[]).map(h=>`<div class="hint"><b>补漏候选：${{esc(h.title)}}</b>
    <div class="kv">建议框 [${{esc(h.bbox_px)}}]　建议文字：<span class="cand">${{esc(h.suggested_text||'（空）')}}</span>　类型：${{esc(h.kind)}}</div>
    <div class="kv">${{esc(h.description)}}</div><a href="${{esc(h.crop)}}" target="_blank"><img class="ctx" loading="lazy" src="${{esc(h.crop)}}"></a></div>`).join('');
  card.innerHTML=`<div class="h"><span class="id">#${{r.rank}} ${{esc(r.sample_id)}}</span>
    <span class="tag ${{reused?'reused':'new'}}">${{reused?'复用 '+esc(r.prior_snapshot)+' 标注':'新图 OCR 草稿'}}</span>
    <span class="tag warn">反馈 ${{esc(r.error_type)}}：${{esc(r.corrected_text)}}</span>
    <span>任务 ${{r.task_id}} · ${{r.width}}x${{r.height}} · ${{r.lines.length}} 框</span></div>
    <div class="note" style="margin:6px 0"><b>复核提示：</b>${{esc(r.review_note)}}</div>
    <a href="${{esc(r.overlay)}}" target="_blank"><img class="overlay" loading="lazy" src="${{esc(r.overlay)}}"></a>
    ${{hints}}
    <details><summary>逐行文本（${{r.lines.length}} 行）</summary><table class="lines"><tr><th>L</th><th>bbox</th><th>可读性</th><th>文字</th><th>状态</th></tr>${{lineRows}}</table></details>
    <div class="grid2"><div><label class="f">决定（必填）</label><select data-k="decision"><option value="">--请选择--</option>${{opts.map(o=>`<option>${{o}}</option>`).join('')}}</select></div>
    <div><label class="f">备注（需修正时请写清具体修改）</label><input type="text" data-k="note" value="${{esc((st[r.rank]&&st[r.rank].note)??'')}}"></div></div>`;
  list.appendChild(card);
  const get=k=>card.querySelector(`[data-k="${{k}}"]`);const refresh=()=>{{
    const cur=st[r.rank]||{{}};cur.decision=get('decision').value;cur.note=get('note').value;st[r.rank]=cur;saveState(KEY,st);
    card.classList.toggle('done',!!cur.decision);prog();}};
  ['decision','note'].forEach(k=>get(k).addEventListener('input',refresh));
  if(st[r.rank]&&st[r.rank].decision) get('decision').value=st[r.rank].decision;refresh();
}});
function prog(){{const done=ROWS.filter(r=>st[r.rank]&&st[r.rank].decision).length;document.getElementById('prog').textContent=`进度 ${{done}}/${{ROWS.length}}`;}}prog();
document.getElementById('export').addEventListener('click',()=>{{
  const missing=ROWS.filter(r=>!(st[r.rank]&&st[r.rank].decision)).map(r=>r.rank);if(missing.length) return alert('未决定的图：'+missing.join('、'));
  const rows=[ROWS[0].header];ROWS.forEach(r=>{{const c=st[r.rank];rows.push([r.rank,r.sample_id,r.origin,c.decision,c.note||'']);}});
  download('a_fb1_image_check_v1_filled.csv',rows);document.getElementById('prog').textContent='已导出';}});
</script></body></html>"""
    html_path.write_text(page, encoding="utf-8")


def write_amount_page(rows: list[dict], csv_path: Path, html_path: Path) -> None:
    header = ["rank", "sample_id", "task_url", "preview", "amount_crop", "crop_px", "candidate_amount",
              "alt_candidate", "evidence_line", "confidence", "ai_note", "final_amount", "decision", "review_note"]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for r in rows:
            writer.writerow([r["rank"], r["sample_id"], r["task_url"], r["preview"], r["amount_crop"],
                             r["crop_px"], r["candidate_amount"], r["alt_candidate"], r["evidence_line"],
                             r["confidence"], r["ai_note"], "", "", ""])
    js_rows = [{**r, "header": header} for r in rows]
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>FB1 金额独立确认 v1</title><style>{CSS}</style></head><body>
<header><b>FB1 总额独立确认（A 复核）· 20 图</b><span>对照放大裁图逐张确认最终应付总额</span>
<button id="export">导出 a_fb1_amount_confirm_v1_filled.csv</button><span class="prog" id="prog"></span></header>
<main>
<div class="note"><b>操作说明：</b>候选金额来自既有已确认标注（重叠 8 图）或 AI 对照原图初读（新图 12 张），<b>不是你的确认</b>。请逐张看放大裁图与整图：若确认最终应付/合计金额，点“采用候选”或手动输入后选“确认金额”；若认为无法可靠核对，选“金额不可靠(null)”并写原因（快照将保留 null，不用小计/付款替代）。只核对纯数值金额（如 35000），不要带货币符号/千分位。全部完成后导出。</div>
<div id="list"></div>
</main>{_json_script(js_rows)}
<script>{COMMON_JS}
const KEY='a_fb1_amount_confirm_v1';const ROWS=JSON.parse(document.getElementById('rows').textContent);let st=loadState(KEY);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
const AMT=/^(0|[1-9][0-9]*)(\\.[0-9]{{1,2}})?$/;const list=document.getElementById('list');
ROWS.forEach(r=>{{
  const card=document.createElement('div');card.className='card';card.id='c_'+r.rank;
  card.innerHTML=`<div class="h"><span class="id">#${{r.rank}} ${{esc(r.sample_id)}}</span>
    <span class="tag">候选 ${{esc(r.candidate_amount)}}</span><span class="tag">证据 ${{esc(r.evidence_line)}}</span>
    <span class="tag">置信 ${{esc(r.confidence)}}</span><a href="${{esc(r.task_url)}}" target="_blank">Label Studio 任务 ${{esc(r.task_id)}}</a></div>
    <div class="media"><a href="${{esc(r.preview)}}" target="_blank"><img class="crop" loading="lazy" src="${{esc(r.preview)}}"></a>
      <a href="${{esc(r.amount_crop)}}" target="_blank"><img class="ctx" loading="lazy" src="${{esc(r.amount_crop)}}"></a></div>
    <div class="kv">裁图区域 [${{esc(r.crop_px)}}]（整图 ${{r.width}}x${{r.height}}）</div>
    <div class="kv">${{esc(r.ai_note)}}</div>
    <div class="btns"><button data-act="cand">采用候选 ${{esc(r.candidate_amount)}}</button><button data-act="null">金额不可靠(null)</button></div>
    <div class="grid2"><div><label class="f">最终金额（确认时必填纯数值）</label><input type="text" data-k="final_amount" value="${{esc((st[r.rank]&&st[r.rank].final_amount)??'')}}"></div>
    <div><label class="f">决定（必填）</label><select data-k="decision"><option value="">--请选择--</option><option>确认金额</option><option>金额不可靠(null)</option></select></div></div>
    <div style="margin-top:8px"><label class="f">复核备注（如与原图依据）</label><input type="text" data-k="review_note" value="${{esc((st[r.rank]&&st[r.rank].review_note)??'')}}"></div>`;
  list.appendChild(card);
  const get=k=>card.querySelector(`[data-k="${{k}}"]`);const refresh=()=>{{
    const cur=st[r.rank]||{{}};const d=get('decision').value;if(d==='金额不可靠(null)') get('final_amount').value='';
    cur.final_amount=get('final_amount').value;cur.decision=d;cur.review_note=get('review_note').value;st[r.rank]=cur;saveState(KEY,st);
    card.classList.toggle('done',!!d);prog();}};
  card.querySelectorAll('.btns button').forEach(btn=>btn.addEventListener('click',()=>{{
    if(btn.dataset.act==='cand'){{get('decision').value='确认金额';get('final_amount').value=r.candidate_amount;}}
    else{{get('decision').value='金额不可靠(null)';get('final_amount').value='';}}
    refresh();}}));
  ['final_amount','decision','review_note'].forEach(k=>get(k).addEventListener('input',refresh));
  const s=st[r.rank]||{{}};if(s.decision) get('decision').value=s.decision;if(s.final_amount) get('final_amount').value=s.final_amount;refresh();
}});
function prog(){{const done=ROWS.filter(r=>st[r.rank]&&st[r.rank].decision).length;document.getElementById('prog').textContent=`进度 ${{done}}/${{ROWS.length}}`;}}prog();
document.getElementById('export').addEventListener('click',()=>{{
  const bad=[];ROWS.forEach(r=>{{const c=st[r.rank]||{{}};if(!c.decision) return bad.push(r.rank+'未决定');
    if(c.decision==='确认金额'&&!AMT.test(c.final_amount||'')) return bad.push(r.rank+'金额格式');}});
  if(bad.length) return alert('未完成或不合法：'+bad.join('、'));
  const rows=[ROWS[0].header];ROWS.forEach(r=>{{const c=st[r.rank];rows.push([r.rank,r.sample_id,r.task_url,r.preview,r.amount_crop,r.crop_px,r.candidate_amount,r.alt_candidate,r.evidence_line,r.confidence,r.ai_note,c.final_amount,c.decision,c.review_note||'']);}});
  download('a_fb1_amount_confirm_v1_filled.csv',rows);document.getElementById('prog').textContent='已导出';}});
</script></body></html>"""
    html_path.write_text(page, encoding="utf-8")
