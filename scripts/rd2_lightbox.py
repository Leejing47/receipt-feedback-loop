"""Shared in-page lightbox for RD2 local confirmation HTML pages.

Opening local file:// image links in a new browser tab can be blocked or fail
depending on the browser; this renders clicks as an in-page zoom overlay.
Line-crop links can also carry data-context / data-overlay so the overlay shows
the surrounding receipt (red target box), the single-line crop, and the full
receipt with all line numbers.
"""

from __future__ import annotations

import re

LIGHTBOX_CSS = r"""
/* lightbox viewer */
.lightbox{position:fixed;inset:0;z-index:9999;background:rgba(8,14,20,.92);display:flex;flex-direction:column;align-items:center;justify-content:center;box-sizing:border-box;padding:16px;overflow:hidden}
.lightbox[hidden]{display:none !important}
#lbClose{position:fixed;top:12px;right:16px;z-index:10000;background:#fff;color:#172026;border:0;border-radius:8px;padding:3px 12px;font-size:22px;line-height:1.3;cursor:pointer}
.lb-tools{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-bottom:8px;z-index:10000}
.lb-tools[hidden]{display:none !important}
.lb-tools button{background:#2a3642;color:#e8f0f7;border:1px solid #5a6b7c;border-radius:7px;padding:5px 11px;font-size:13px;cursor:pointer}
.lb-tools button.active{background:#0b6bcb;border-color:#0b6bcb;color:#fff;font-weight:700}
.lb-title{color:#fff;font-size:14px;margin-bottom:7px;font-family:Consolas,"Microsoft YaHei",monospace;text-align:center}
.lb-title[hidden]{display:none !important}
.lightbox .lb-stage{max-width:96vw;max-height:78vh;overflow:auto;display:flex;align-items:center;justify-content:center;border-radius:8px}
#lbImage{max-width:94vw;max-height:76vh;width:auto;height:auto;border-radius:6px;background:#fff;cursor:zoom-in;box-shadow:0 8px 30px rgba(0,0,0,.5);display:block}
#lbImage.zoomed{max-width:none;max-height:none;transform:scale(1.5);transform-origin:center center;cursor:zoom-out}
.lb-bar{margin-top:9px;display:flex;gap:14px;align-items:center;color:#e4edf5;font-size:13px;flex-wrap:wrap;justify-content:center}
.lb-bar button{background:#fff;color:#172026;border:0;border-radius:7px;padding:6px 12px;font-size:13px;cursor:pointer}
"""

LIGHTBOX_HTML = r"""
<div id="lightbox" class="lightbox" hidden>
  <button id="lbClose" type="button" title="关闭">×</button>
  <div class="lb-tools" id="lbTools" hidden>
    <button id="lbModeContext" type="button">上下文（红框=本行）</button>
    <button id="lbModeTight" type="button">单行放大</button>
    <button id="lbModeOverlay" type="button">整图定位</button>
  </div>
  <div class="lb-title" id="lbTitle" hidden></div>
  <div class="lb-stage" id="lbStage"><img id="lbImage" alt="放大预览"></div>
  <div class="lb-bar"><span>点图片可再放大/还原；切换上方按钮看上下文/单行/整图；点空白处或按 Esc 关闭</span><button id="lbClose2" type="button">关闭</button></div>
</div>
<script>
(function(){
  var lb=document.getElementById('lightbox');
  if(!lb) return;
  var img=document.getElementById('lbImage'), stage=document.getElementById('lbStage');
  var tools=document.getElementById('lbTools'), titleEl=document.getElementById('lbTitle');
  var btnC=document.getElementById('lbModeContext'), btnT=document.getElementById('lbModeTight'), btnO=document.getElementById('lbModeOverlay');
  var sources={context:'',tight:'',overlay:''};
  function setActive(mode){
    btnC.classList.toggle('active', mode==='context');
    btnT.classList.toggle('active', mode==='tight');
    btnO.classList.toggle('active', mode==='overlay');
  }
  function setMode(mode){
    var href=sources[mode]||sources.tight;
    if(!href) return;
    img.classList.remove('zoomed');
    img.src=href;
    setActive(mode);
  }
  function show(href, title, opts){
    sources={context:'',tight:'',overlay:''};
    opts=opts||{};
    if(opts.context){
      sources.context=opts.context;
      sources.tight=opts.tight||href;
      sources.overlay=opts.overlay||'';
      tools.hidden=false;
      btnO.style.display=sources.overlay?'':'none';
      setMode('context');
    }else{
      sources.tight=href;
      tools.hidden=true;
      setMode('tight');
    }
    titleEl.textContent=title||'';
    titleEl.hidden=!title;
    lb.hidden=false;
    document.body.style.overflow='hidden';
  }
  function hide(){
    lb.hidden=true; img.classList.remove('zoomed');
    img.removeAttribute('src'); img.alt='';
    document.body.style.overflow='';
  }
  document.addEventListener('click',function(e){
    var a=e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if(!a) return;
    var href=a.getAttribute('href')||'';
    if(!/\.(jpe?g|png)(\?.*)?$/i.test(href)) return;
    if(/^https?:/i.test(href)) return;
    e.preventDefault(); e.stopPropagation();
    show(href, a.getAttribute('data-title')||a.getAttribute('title')||'', {
      context:a.getAttribute('data-context')||'',
      tight:a.getAttribute('data-tight')||href,
      overlay:a.getAttribute('data-overlay')||''
    });
  },true);
  btnC.addEventListener('click',function(e){ e.stopPropagation(); setMode('context'); });
  btnT.addEventListener('click',function(e){ e.stopPropagation(); setMode('tight'); });
  btnO.addEventListener('click',function(e){ e.stopPropagation(); setMode('overlay'); });
  document.getElementById('lbClose').addEventListener('click',hide);
  document.getElementById('lbClose2').addEventListener('click',hide);
  lb.addEventListener('click',function(e){ if(e.target===lb) hide(); });
  stage.addEventListener('click',function(e){ if(e.target===stage) hide(); });
  img.addEventListener('click',function(e){ e.stopPropagation(); img.classList.toggle('zoomed'); });
  document.addEventListener('keydown',function(e){ if(e.key==='Escape' && !lb.hidden) hide(); });
})();
</script>
"""


def inject_lightbox(page: str, replace: bool = False) -> str:
    if 'id="lightbox"' in page:
        if not replace:
            return page
        page = re.sub(r"\n/\* lightbox viewer \*/.*?\n</style>", "\n" + LIGHTBOX_CSS + "\n</style>",
                      page, count=1, flags=re.S)
        page = re.sub(r'\n<div id="lightbox".*?</script>\n', "\n" + LIGHTBOX_HTML + "\n",
                      page, count=1, flags=re.S)
        return page
    if "</style>" not in page or "</body>" not in page:
        raise ValueError("Page must contain </style> and </body>")
    page = page.replace("</style>", LIGHTBOX_CSS + "\n</style>", 1)
    return page.replace("</body>", LIGHTBOX_HTML + "\n</body>", 1)
