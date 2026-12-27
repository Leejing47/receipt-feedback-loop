import json,hashlib,uuid,zipfile,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
art=ROOT/'artifacts/fb2-local-gpu-v1'; art.mkdir(parents=True,exist_ok=True)
preds=[json.loads(x) for x in (art/'predictions.jsonl').read_text(encoding='utf-8').splitlines()]
correct={
'cord_train_0087':'24000.00','cord_train_0102':'79000.00','cord_train_0158':'39000.00','cord_train_0286':'14000.00','cord_train_0308':'140000.00','cord_train_0310':'770000.00',
'cord_train_0338':'22000.00','cord_train_0373':'43500.00','cord_train_0381':'16000.00','cord_train_0400':'110000.00','cord_train_0457':'15000.00','cord_train_0461':'53000.00',
'cord_train_0483':'25000.00','cord_train_0493':'41000.00','cord_train_0506':'20000.00','cord_train_0536':'41000.00','cord_train_0541':'30000.00','cord_train_0554':'20000.00','cord_train_0579':'20000.00','cord_train_0595':'211365.00'}
now=datetime.datetime.now(datetime.timezone.utc).isoformat(); deployment='dep-fb1-local-gpu-v1-20261227'; protocol='35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff'; bundle='4946de60599f309d1888d6e0e590135c5ff75592a3af91faee5d8e0cf0dc6313'
# official predictions include deployment identity
op=[]
for p in preds:
 q=dict(p); q['deployment_id']=deployment; q['prediction_source']='FB1_actual_local_gpu'; op.append(q)
(art/'FB1_official_predictions.jsonl').write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in op)+'\n',encoding='utf-8')
# digest map from pool manifest
manifest=[json.loads(x) for x in (ROOT/'artifacts/fb2-pool100-local-gpu-v1/FB2_image_manifest.jsonl').read_text(encoding='utf-8').splitlines()]
(art/'FB1_image_digest_map.jsonl').write_text('\n'.join(json.dumps({'sample_id':m['sample_id'],'image_sha256':m['image_sha256'],'relative_path':m['image_path']},ensure_ascii=False) for m in manifest)+'\n',encoding='utf-8')
by={p['sample_id']:p for p in op}; events=[]
for sid,txt in correct.items():
 p=by[sid]; fid='feedback-'+uuid.uuid4().hex
 events.append({'feedback_id':fid,'queue_feedback_id':fid,'prediction_id':p['prediction_id'],'idempotency_key':f'c-fb2-{sid}-total-20261227','sample_id':sid,'model_version':'FB1','image_sha256':p['image_sha256'],'protocol_sha256':protocol,'deployment_id':deployment,'bundle_sha256':bundle,'backend':'torch','confidence_threshold':0.25,'error_type':'total_amount','corrected_text':txt,'created_at':now,'correct':False,'retry_count':0,'queue_report_count':1,'queue_duplicate_count':0,'review_status':'manual_confirmed','label_studio_task_id':None,'manual_review_note':'人工查看原图确认总额，FB1预测未给出或与原图不一致'})
(art/'FB1_official_events.jsonl').write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in events)+'\n',encoding='utf-8')
identity={'model_version':'FB1','bundle_sha256':bundle,'protocol_sha256':protocol,'backend':'torch','device':'cpu','confidence_threshold':0.25,'deployment_id':deployment,'artifact_purpose':'formal_experiment','admission_status':'requires_separate_validation','source':'FB1-local-gpu-v1-handoff','runtime':'Python 3.11.9','prediction_count':len(preds),'manual_confirmed_feedback_count':len(events),'created_at':now}
(art/'FB1_runtime_identity.json').write_text(json.dumps(identity,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
summary={'batch_id':'FB2-C-20261227','candidate_images':len(preds),'prediction_count':len(preds),'manual_confirmed_feedback_count':len(events),'distinct_sample_count':len(correct),'error_type_counts':{'total_amount':len(events)},'model_version':'FB1','deployment_id':deployment,'protocol_sha256':protocol,'bundle_sha256':bundle,'backend':'torch','confidence_threshold':0.25,'fb1_ap50':0.6682498579,'production_eligible':False,'next_owner':'B','next_action':'B校验事件与原图，冻结FB2 eligible列表后交A复核标注'}
(art/'batch_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
# hashes for delivery files
files=['FB1_official_events.jsonl','FB1_official_predictions.jsonl','FB1_image_digest_map.jsonl','FB1_runtime_identity.json','batch_summary.json']
lines=[f'{hashlib.sha256((art/f).read_bytes()).hexdigest()}  {f}' for f in files]
(art/'SHA256SUMS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
zip_path=art/'FB2_C_delivery_20261227.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
 for f in files+['SHA256SUMS.txt']: z.write(art/f,f)
print(json.dumps(summary,ensure_ascii=False,indent=2)); print(zip_path,zip_path.stat().st_size)

