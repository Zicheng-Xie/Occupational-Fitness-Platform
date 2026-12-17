"""Single-owner queue: one inference subprocess and one active model at a time."""
import fcntl
import json
import os
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from tools.run_aftd100_paired import ROOT,save,read

OUT=ROOT/'outputs/experiments/aftd100_serial_queue_20261203'
EXPS=ROOT/'outputs/experiments'
STEPS=[
 {'id':'q9_top5','name':'Qwen3.5 9B Q8 · Top5 直接研判','model':'qwen3.5:9b-q8_0','folder':'aftd100_qwen35_9b_q8_top5_direct_20261202','module':'tools.run_aftd100_qwen35_9b_q8_top5','args':[],'marker':'inference_complete.json','results':'results.json'},
 {'id':'q4_top5','name':'Qwen3.5 9B Q4 · Top5 直接研判','model':'qwen3.5:9b-q4_K_M','folder':'aftd100_qwen35_9b_q4_top5_direct_20261202','module':'tools.run_aftd100_qwen35_9b_q4_top5','args':[],'marker':'inference_complete.json','results':'results.json'},
 {'id':'q36_full_top10','name':'Qwen3.6 27B Q8 · Top10 直接研判','model':'qwen3.6:27b-q8_0','folder':'aftd100_qwen36_27b_q8_top10_paired_20261202','module':'tools.run_aftd100_qwen36_serial_stage','args':['--arm','full_top10'],'marker':'full_top10_inference_complete.json','results':'full_top10/results.json'},
 {'id':'q36_screened','name':'Qwen3.6 27B Q8 · Top10 筛选后研判','model':'qwen3.6:27b-q8_0','folder':'aftd100_qwen36_27b_q8_top10_paired_20261202','module':'tools.run_aftd100_qwen36_serial_stage','args':['--arm','screened'],'marker':'screened_inference_complete.json','results':'results.json'}
]
child=None

def api(path,body=None):
    r=Request('http://127.0.0.1:11434'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with urlopen(r,timeout=60) as response:return json.load(response)

def unload():
    for m in api('/api/ps')['models']:api('/api/generate',{'model':m['name'],'keep_alive':0})
    assert not api('/api/ps')['models'],'Previous model is still loaded'

def state(status,steps,current=None,**extra):
    save(OUT/'progress.json',{'status':status,'current':current,'steps':steps,'pid':os.getpid(),'updated_at':datetime.now(timezone.utc).isoformat(),**extra})

def stop(sig,frame):
    (OUT/'pause.request').write_text('User/supervisor stopped serial queue\n')
    if child is not None and child.poll() is None:child.terminate()


def run(s,score=False):
    global child
    cmd=[sys.executable,'-m',s['module'],*s['args']]+(['--score-only'] if score else [])
    with (EXPS/s['folder']/'run.log').open('a') as log:
        child=subprocess.Popen(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        code=child.wait();child=None;return code


def main():
    OUT.mkdir(exist_ok=True);lock=(OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    steps=[{**s,'status':'queued'} for s in STEPS]
    save(OUT/'manifest.json',{'policy':'strict sequential; one inference child, unload previous model before the next task','order':[s['id'] for s in STEPS],'prior_completed_records':'reuse unchanged','scoring':'separate process after each full experiment; scores never enter inference','timing':'prior concurrent timings retained; serial execution begins at schedule transition; interrupted calls archived separately'})
    for i,s in enumerate(steps):
        folder=EXPS/s['folder']
        if (OUT/'pause.request').exists():state('paused',steps);return
        if (folder/s['marker']).exists() and (folder/s['results']).exists():s['status']='completed';continue
        s['status']='running';state('running',steps,s['id'])
        unload()
        marker=folder/'pause.request'
        if marker.exists():marker.unlink()
        if not (folder/s['marker']).exists():
            code=run(s)
            if code or not (folder/s['marker']).exists():
                s['status']='paused' if (OUT/'pause.request').exists() or marker.exists() else 'failed';state(s['status'],steps,s['id'],returncode=code);return
        if (OUT/'pause.request').exists():s['status']='paused';state('paused',steps,s['id']);return
        s['status']='scoring';state('running',steps,s['id'])
        code=run(s,score=True)
        if code or not (folder/s['results']).exists():s['status']='failed';state('failed',steps,s['id'],returncode=code);return
        s['status']='completed';state('running',steps,None)
    unload();state('completed',steps)

if __name__=='__main__':main()
