"""Run the paired27B batch, then launch an isolated offline scoring process."""
import fcntl
import subprocess
import sys
from tools.run_aftd100_qwen36_27b_q8 import ROOT,OUT,save

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with (OUT/'run.log').open('a') as log:
        result=subprocess.run([sys.executable,'-m','tools.run_aftd100_qwen36_27b_q8'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode or not (OUT/'inference_complete.json').exists():
            save(OUT/'completion_status.json',{'status':'inference_stopped','returncode':result.returncode});sys.exit(result.returncode or 1)
        scored=subprocess.run([sys.executable,'-m','tools.run_aftd100_qwen36_27b_q8','--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    save(OUT/'completion_status.json',{'status':'finished' if scored.returncode==0 else 'scoring_failed','returncode':scored.returncode})
