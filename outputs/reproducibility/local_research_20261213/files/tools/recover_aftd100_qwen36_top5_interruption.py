"""Finish an interrupted legacy assessment retry without reading any references."""
import fcntl
from datetime import datetime,timezone
from time import perf_counter
from pathlib import Path
from tools import run_aftd100_qwen36_27b_q8_top5 as e

def main():
    e.protect()
    lock=(e.OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    m=e.read(e.OUT/'manifest.json');receipt=e.read(e.OUT/'pause_receipt.json');jobs={j['case_id']:j for j in m['jobs']}
    tags=e.parent.core.local_get(e.parent.paired.ENDPOINT,'/api/tags')['models']
    assert next(t for t in tags if t['name']==e.MODEL)['digest']==m['model_digest']
    for name in receipt.get('inflight',{}):
        p=Path(name)
        if not p.is_absolute():p=e.ROOT/p
        assert p.resolve().is_relative_to(e.OUT/'records')
        r=e.read(p)
        if r.get('result') is not None or len(r.get('attempts',[]))>=2:continue
        j=jobs[p.parent.name];f=p.parent/'input.json';assert e.pin(f)==j['input_sha256']
        payload=e.read(f);assert e.parent.digest(payload)==j['payload_sha256']
        archive=p.parent/'failed_attempts'/'assessment_before_resume_20261205.json';archive.parent.mkdir(exist_ok=True)
        if not archive.exists():archive.write_bytes(p.read_bytes())
        feedback=None
        if r.get('attempts'):
            last=r['attempts'][-1]
            try:e.parent.core.judge.parse_review(last['raw_response'],payload,last['request'])
            except e.parent.core.judge.ReviewOutputError as ex:feedback=ex.feedback()
            except Exception:pass
        while len(r['attempts'])<2 and r.get('result') is None:
            if (e.OUT/'pause.request').exists():return
            request=e.parent.core.judge.build_request(payload,e.MODEL,m['context'],repair_feedback=feedback)
            r['status']='running';e.save(p,r);e.status('judgment',case_id=j['case_id'],recovery='interrupted legacy retry',total_cases=100)
            attempt={'request':request,'started_at':datetime.now(timezone.utc).isoformat(),'resume_reason':'paused during legacy retry'};start=perf_counter()
            try:
                raw=e.parent.core.judge.call_review(e.parent.paired.ENDPOINT,request);attempt['raw_response']=raw
                result=e.parent.core.judge.parse_review(raw,payload,request)
                r.update(result=result,status='requires_review' if result['validation_warnings'] else 'completed')
            except Exception as ex:
                attempt['error']=f'{type(ex).__name__}: {ex}';r['status']='failed'
                if isinstance(ex,e.parent.core.judge.ReviewOutputError):feedback=ex.feedback()
            finally:attempt['seconds']=perf_counter()-start;r['attempts'].append(attempt);e.save(p,r)
if __name__=='__main__':main()
