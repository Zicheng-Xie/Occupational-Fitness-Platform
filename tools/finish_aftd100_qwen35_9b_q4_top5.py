"""Supervise this new Top5 run; scoring is a separate process after inference."""
import fcntl
import subprocess
import sys
from pathlib import Path
from tools.run_aftd100_qwen35_9b_q4_top5 import ROOT,OUT,save

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'supervisor.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with (OUT/'run.log').open('a') as log:
        result=subprocess.run([sys.executable,'-m','tools.run_aftd100_qwen35_9b_q4_top5'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        if result.returncode!=0 or not (OUT/'inference_complete.json').exists():
            save(OUT/'completion_status.json',{'status':'inference_stopped','returncode':result.returncode});return
        scored=subprocess.run([sys.executable,'-m','tools.run_aftd100_qwen35_9b_q4_top5','--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    save(OUT/'completion_status.json',{'status':'finished' if scored.returncode==0 else 'scoring_failed','returncode':scored.returncode})

if __name__=='__main__':main()
