"""Watch this local inference process and score only after it releases its lock."""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/experiments/aftd100_qwen38_top10_paired_20261202'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pid',type=int,required=True);args=parser.parse_args()
    lock=(OUT/'completion.owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while True:
        try:os.kill(args.pid,0)
        except ProcessLookupError:break
        time.sleep(10)
    if not (OUT/'inference_complete.json').exists():
        (OUT/'completion_status.json').write_text(json.dumps({'status':'inference_stopped_before_completion','log':'.runtime/aftd100-paired-20261202.log'}))
        return
    with (OUT/'scoring.log').open('w') as log:
        result=subprocess.run([sys.executable,'-m','tools.run_aftd100_paired','--score-only'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    (OUT/'completion_status.json').write_text(json.dumps({'status':'finished' if result.returncode==0 else 'scoring_failed','returncode':result.returncode}))

if __name__=='__main__':main()
