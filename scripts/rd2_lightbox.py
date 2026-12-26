"""Shared in-page lightbox for RD2 local confirmation HTML pages.

Opening local file:// image links in a new browser tab can be blocked or fail
depending on the browser; this renders clicks as an in-page zoom overlay.
No new-window links are used (local file:// new tabs are unreliable).
"""

from __future__ import annotations

LIGHTBOX_CSS = r"""
/* lightbox viewer */
.lightbox{position:fixed;inset:0;z-index:9999;background:rgba(8,14,20,.9);display:flex;flex-direction:column;align-items:center;justify-content:center;box-sizing:border-box;padding:18px;overflow:hidden}
.lightbox[hidden]{display:none !important}
.lightbox .lb-stage{max-width:96vw;max-height:84vh;overflow:auto;display:flex;align-items:center;justify-content:center;border-radius:8px}
#lbImage{max-width:94vw;max-height:82vh;width:auto;height:auto;border-radius:6px;background:#fff;cursor:zoom-in;box-shadow:0 8px 30px rgba(0,0,0,.5);display:block}
#lbImage.zoomed{max-width:none;max-height:none;transform:scale(1.5);transform-origin:center center;cursor:zoom-out}
#lbClose{position:fixed;top:12px;right:16px;z-index:10000;background:#fff;color:#172026;border:0;border-radius:8px;padding:3px 12px;font-size:22px;line-height:1.3;cursor:pointer}
.lb-bar{margin-top:10px;display:flex;gap:14px;align-items:center;color:#e4edf5;font-size:13px;flex-wrap:wrap;justify-content:center}
.lb-bar button{background:#fff;color:#172026;border:0;border-radius:7px;padding:6px 12px;font-size:13px;cursor:pointer}
"""

LIGHTBOX_HTML = r"""
<div id="lightbox" class="lightbox" hidden>
  <button id="lbClose" type="button" title="关闭">×</button>
  <div class="lb-stage" id="lbStage"><img id="lbImage" alt="放大预览"></div>
  <div class="lb-bar"><span>点图片可再放大/还原；点空白处或按 Esc 关闭</span><button id="lbClose2" type="button">关闭</button></div>
</div>
<script>
(function(){
  var lb=document.getElementById('lightbox');
  if(!lb) return;
  var img=document.getElementById('lbImage'), stage=document.getElementById('lbStage');
  function show(href,title){
    img.classList.remove('zoomed');
    img.src=href; img.alt=title||'放大预览';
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
    show(href, a.getAttribute('title')||'');
  },true);
  document.getElementById('lbClose').addEventListener('click',hide);
  document.getElementById('lbClose2').addEventListener('click',hide);
  lb.addEventListener('click',function(e){ if(e.target===lb) hide(); });
  stage.addEventListener('click',function(e){ if(e.target===stage) hide(); });
  img.addEventListener('click',function(e){ e.stopPropagation(); img.classList.toggle('zoomed'); });
  document.addEventListener('keydown',function(e){ if(e.key==='Escape' && !lb.hidden) hide(); });
})();
</script>
"""


def inject_lightbox(page: str) -> str:
    if 'id="lightbox"' in page:
        return page
    if "</style>" not in page or "</body>" not in page:
        raise ValueError("Page must contain </style> and </body>")
    page = page.replace("</style>", LIGHTBOX_CSS + "\n</style>", 1)
    return page.replace("</body>", LIGHTBOX_HTML + "\n</body>", 1)
