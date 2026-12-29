import ctypes,json,time,sys
from ctypes import wintypes
from pathlib import Path
from datetime import datetime,timezone
import psutil
status=Path(sys.argv[1]);out=Path(sys.argv[2]);start=time.monotonic();seen={};handles={}
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
k.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)];k.CloseHandle.argtypes=[wintypes.HANDLE]
try:
 while time.monotonic()-start<86400:
  s=json.loads(status.read_text(encoding='utf-8'));pid=s['pid']
  try:
   p=psutil.Process(pid);processes=[p]+p.children(recursive=True)
  except psutil.Error:processes=[]
  for p in processes:
   if p.pid in seen:continue
   try:
    args=p.cmdline();role='ocr_train' if any('tools/train.py' in a.replace('\\','/') for a in args) else ('worker' if p.pid==pid else 'child')
    handle=k.OpenProcess(0x1000|0x100000,False,p.pid)
    seen[p.pid]={'pid':p.pid,'parent_pid':p.ppid(),'role':role,'seen_at':datetime.now(timezone.utc).isoformat(),'handle_opened':bool(handle)}
    if handle:handles[p.pid]=handle
   except psutil.Error:continue
  for child,h in list(handles.items()):
   code=wintypes.DWORD()
   if k.GetExitCodeProcess(h,ctypes.byref(code)) and code.value!=259:
    seen[child].update(exit_code_unsigned=code.value,exit_code_hex=f'0x{code.value:08X}',exit_observed_at=datetime.now(timezone.utc).isoformat());k.CloseHandle(h);handles.pop(child)
  data={'observed_at':datetime.now(timezone.utc).isoformat(),'training_status':s['status'],'processes':list(seen.values()),'scope':'read-only OS process exit diagnostics; no training changes'}
  tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');tmp.replace(out)
  if s['status'] in ['failed','completed','postprocess_failed','interrupted_for_gpu_migration'] and not handles:break
  time.sleep(2)
finally:
 for h in handles.values():k.CloseHandle(h)
