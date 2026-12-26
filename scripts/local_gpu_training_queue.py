from pathlib import Path
import subprocess,json,sys,os,time
from datetime import datetime,timezone
base=Path('D:/receipt-feedback-loop-runtime/formal-gpu-v1');source=base/'source'
python=Path('D:/receipt-feedback-loop-runtime/gpu-ocr-pilot/venv/Scripts/python.exe')
protocol=base/'artifacts/protocol.json';record=base/'queue-status.json'
flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
if record.exists():
    raise FileExistsError('Queue status already exists; preserve the active or completed run and use a new runtime version.')
queue={'started_at':datetime.now(timezone.utc).isoformat(),'runtime_id':'local-gpu-v1','status':'running','jobs':[],'protocol_sha256':json.loads(protocol.read_text(encoding='utf-8'))['protocol_sha256']}
def save():
    queue['updated_at']=datetime.now(timezone.utc).isoformat();tmp=record.with_suffix('.tmp');tmp.write_text(json.dumps(queue,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(record)
env=dict(os.environ,FLAGS_allocator_strategy='auto_growth',PYTHONFAULTHANDLER='1',PYTHONDONTWRITEBYTECODE='1')
env['PATH']=os.environ['RECEIPT_GPU_TORCH_DLL_DIR']+os.pathsep+'D:/receipt-feedback-loop-runtime/gpu-ocr-pilot/cudnn-8.9.6.50'+os.pathsep+env['PATH']
save()
for version,branch,number,snapshot in [('R0','R0',0,'ds-r0-v1'),('RD1','RD',1,'ds-rd1-v1-dotfix1')]:
    status=source/f'outputs/training/{version}/status.json';folder=base/'jobs'/version;folder.mkdir(parents=True,exist_ok=False)
    args=[str(python),str(source/'scripts/run_training_worker.py'),'--project-root',str(source),'--snapshot',str(source/f'data/snapshots/{snapshot}/snapshot.json'),'--protocol',str(protocol),'--out',str(source/f'runs/{version}'),'--status-file',str(status),'--branch',branch,'--round',str(number),'--bundle-out',str(source/f'models/{version}'),'--validation-out',str(source/f'outputs/{version}/preliminary-validation'),'--with-onnx']
    if number:args+=['--selections',str(base/'artifacts/selections/RD1.json')]
    job={'model_version':version,'started_at':datetime.now(timezone.utc).isoformat(),'status':'starting','status_file':str(status),'stdout':str(folder/'worker.stdout.log'),'stderr':str(folder/'worker.stderr.log'),'command':args};queue['jobs'].append(job);save()
    with (folder/'worker.stdout.log').open('w',encoding='utf-8') as out,(folder/'worker.stderr.log').open('w',encoding='utf-8') as err:
        p=subprocess.Popen(args,cwd=source,env=env,stdout=out,stderr=err,creationflags=flags)
        job['launcher_pid']=p.pid;save();monitor=None
        while p.poll() is None:
            if monitor is None and status.is_file():
                with (folder/'monitor.stdout.log').open('w',encoding='utf-8') as mo,(folder/'monitor.stderr.log').open('w',encoding='utf-8') as me:
                    monitor=subprocess.Popen([str(python),str(base/'monitor_process_exits.py'),str(status),str(folder/'process-exits.json')],cwd=source,env=env,stdout=mo,stderr=me,creationflags=flags)
                job['monitor_pid']=monitor.pid;save()
            if status.is_file():
                try:
                    observed=json.loads(status.read_text(encoding='utf-8'));job.update(status=observed['status'],stage=observed.get('stage'),worker_pid=observed.get('pid'),detector_epochs_completed=observed.get('detector_epochs_completed'),ocr_epoch_current=observed.get('ocr_epoch_current'),ocr_global_step=observed.get('ocr_global_step'));save()
                except (ValueError,OSError):pass
            time.sleep(3)
        job['launcher_exit_code']=p.returncode;job['finished_at']=datetime.now(timezone.utc).isoformat()
        if status.exists():
            observed=json.loads(status.read_text(encoding='utf-8'));job.update(status=observed['status'],stage=observed.get('stage'),worker_pid=observed.get('pid'))
        else:job['status']='worker_exited_without_status'
        save()
        if p.returncode!=0 or job['status']!='completed':
            queue['status']='stopped_after_failure';save();sys.exit(1)
queue['status']='completed';queue['finished_at']=datetime.now(timezone.utc).isoformat();save()
