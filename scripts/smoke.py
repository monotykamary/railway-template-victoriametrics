#!/usr/bin/env python3
"""Repeatable product checks; credentials remain process-local and never printed."""
import os,json,time,uuid,hashlib,tempfile,base64,urllib.request,urllib.error,urllib.parse
from pathlib import Path
base=os.environ['BASE_URL'].rstrip('/')
phase=os.environ.get('SMOKE_PHASE','boot')
state=Path(tempfile.gettempdir())/('railway-smoke-'+hashlib.sha256(base.encode()).hexdigest()[:16]+'.json')
def req(path,method='GET',data=None,auth=None,headers=None):
 h=dict(headers or {})
 if auth:
  h['Authorization']='Basic '+base64.b64encode((':'.join(auth)).encode()).decode() if isinstance(auth,tuple) else 'Bearer '+auth
 if isinstance(data,dict):h['Content-Type']='application/json';data=json.dumps(data).encode()
 if isinstance(data,str):data=data.encode()
 r=urllib.request.Request(base+path,data=data,headers=h,method=method)
 try:
  with urllib.request.urlopen(r,timeout=45) as x:return x.status,x.read().decode()
 except urllib.error.HTTPError as e:return e.code,e.read().decode()
def good(result,codes=(200,)):
 assert result[0] in codes, 'unexpected HTTP status '+str(result[0])
 return result[1]
def asjson(result,codes=(200,)):return json.loads(good(result,codes))

auth=(os.environ['VM_USERNAME'],os.environ['VM_PASSWORD'])
good(req('/health'))
assert req('/api/v1/query?query=1')[0]==401
assert req('/api/v1/query?query=1',auth=(auth[0],'incorrect-password'))[0]==401
if phase=='boot':
 marker=uuid.uuid4().hex
 state.write_text(json.dumps({'marker':marker}))
 good(req('/api/v1/import/prometheus',method='POST',data='railway_template_probe{run="'+marker+'"} 62 '+str(int(time.time()*1000))+'\n',auth=auth),(204,200))
marker=json.loads(state.read_text())['marker']
query='last_over_time(railway_template_probe{run="'+marker+'"}[30d])'
for attempt in range(30):
 response=asjson(req('/api/v1/query?'+urllib.parse.urlencode({'query':query,'nocache':'1'}),auth=auth))
 result=response.get('data',{}).get('result',[])
 if result:break
 time.sleep(2)
if not result:
 exported=good(req('/api/v1/export?'+urllib.parse.urlencode({'match[]':'railway_template_probe{run="'+marker+'"}'}),auth=auth))
 print(json.dumps({'phase':phase,'query_status':response.get('status'),'export_present':bool(exported.strip())}))
assert response['status']=='success' and result and float(result[0]['value'][1])==62, 'persisted metric missing'
selfmetrics=asjson(req('/api/v1/query?query=vm_app_version',auth=auth))
assert selfmetrics['status']=='success'
print(json.dumps({'phase':phase,'product':'victoriametrics','auth':True,'metric_ingestion_query_persistence':True}))
