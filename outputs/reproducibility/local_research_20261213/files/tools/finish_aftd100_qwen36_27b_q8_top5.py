"""One-shot Top5 supervisor; one inference process and isolated offline score."""
import fcntl
import signal
import subprocess
import sys
from tools.run_aftd100_qwen36_27b_q8_top5 import ROOT,OUT,save
from tools.run_aftd100_serial_queue import OUT as SERIAL,unload
child=None

def stop(sig,frame):
    (OUT/'pause.request').write_text('Explicit pause; do not resume automatically\n')
    if child is not None and child.poll() is None:child.terminate()

def main():
    global child
    OUT.mkdir(exist_ok=True)
    lock=(OUT/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    shared=(SERIAL/'owner.lock').open('a');fcntl.flock(shared,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    if (OUT/'pause.request').exists():return
    if (OUT/'inference_complete.json').exists() and (OUT/'results.json').exists():return
    unload()
    with (OUT/'run.log').open('a') as log:
        if (OUT/'pause_receipt.json').exists():
            child=subprocess.Popen([sys.executable,'-m','tools.recover_aftd100_qwen36_top5_interruption'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            code=child.wait();child=None
            if code or (OUT/'pause.request').exists():
                save(OUT/'completion_status.json',{'status':'paused' if (OUT/'pause.request').exists() else 'recovery_stopped','returncode':code});unload();return
        child=subprocess.Popen([sys.executable,'-m','tools.run_aftd100_qwen36_27b_q8_top5'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        code=child.wait();child=None
        if code or not (OUT/'inference_complete.json').exists():
            save(OUT/'completion_status.json',{'status':'paused' if (OUT/'pause.request').exists() else 'inference_stopped','returncode':code});unload();return
        if (OUT/'pause.request').exists():unload();return
        child=subprocess.Popen([sys.executable,'-m','tools.run_aftd100_qwen36_27b_q8_top5','--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        code=child.wait();child=None
    unload();save(OUT/'completion_status.json',{'status':'finished' if code==0 else 'scoring_failed','returncode':code})
if __name__=='__main__':main()
