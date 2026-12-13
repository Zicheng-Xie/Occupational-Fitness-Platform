"""One-shot supervisor:100 direct judgments, then100 screened judgments."""
import fcntl
import signal
import subprocess
import sys
from tools.run_aftd100_qwen35_9b_q4_top10 import ROOT,OUT,save
from tools.run_aftd100_serial_queue import OUT as SERIAL,unload
child=None

def stop(sig,frame):
    (OUT/'pause.request').write_text('Explicit pause; hold both stages until user resumes\n')
    if child is not None and child.poll() is None:child.terminate()

def sequence(status,current=None):
    steps=[]
    for arm in ['full_top10','screened']:
        done=(OUT/(arm+'_inference_complete.json')).exists() and (OUT/('full_top10/results.json' if arm=='full_top10' else 'results.json')).exists()
        steps.append({'arm':arm,'name':'Qwen3.5 9B Q4 · '+('Top10直接研判' if arm=='full_top10' else 'Top10筛选后研判'),'status':'completed' if done else status if current==arm else 'queued'})
    save(OUT/'sequence.json',{'status':status,'current':current,'steps':steps})

def main():
    global child
    lock=(OUT/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    shared=(SERIAL/'owner.lock').open('a');fcntl.flock(shared,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    if (OUT/'pause.request').exists():sequence('paused');return
    unload()
    with (OUT/'run.log').open('a') as log:
        for arm in ['full_top10','screened']:
            if (OUT/'pause.request').exists():sequence('paused',arm);unload();return
            resultfile=OUT/('full_top10/results.json' if arm=='full_top10' else 'results.json')
            if (OUT/(arm+'_inference_complete.json')).exists() and resultfile.exists():continue
            sequence('running',arm)
            child=subprocess.Popen([sys.executable,'-m','tools.run_aftd100_qwen35_9b_q4_serial_stage','--arm',arm],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            code=child.wait();child=None
            if code or not (OUT/(arm+'_inference_complete.json')).exists():sequence('paused' if (OUT/'pause.request').exists() else 'stopped',arm);unload();return
            if (OUT/'pause.request').exists():sequence('paused',arm);unload();return
            sequence('scoring',arm)
            child=subprocess.Popen([sys.executable,'-m','tools.run_aftd100_qwen35_9b_q4_serial_stage','--arm',arm,'--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            code=child.wait();child=None
            if code:sequence('scoring_failed',arm);unload();return
    unload();sequence('completed');save(OUT/'completion_status.json',{'status':'finished','returncode':0})
if __name__=='__main__':main()
