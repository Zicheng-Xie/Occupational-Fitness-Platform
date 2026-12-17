"""Same frozen requests; group remaining stages to improve prefix cache reuse."""
from datetime import datetime,timezone
from pathlib import Path
import fcntl
from tools import run_small_models_top10 as run
from occupational_fitness_rag.provenance import digest


def main():
    lock=(run.OUT/'owner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    manifest=run.core.read(run.OUT/'manifest.json')
    assert manifest['source_sha256']==digest(Path(run.__file__).read_text())
    tags=run.core.local_get('http://127.0.0.1:11434','/api/tags');installed={m['name']:m for m in tags['models']}
    for m in run.MODELS:assert manifest['models'][m]['digest']==installed[m]['digest']
    ds=run.core.dataset(run.core.REPORTS['refinement'])
    run.core.save(run.OUT/'execution_schedule.json',{'at':datetime.now(timezone.utc).isoformat(),'driver_sha256':digest(Path(__file__).read_text()),'change':'Group remaining selections then assessments within each model. All request builders, input evidence, decoding parameters, reference labels and model order unchanged. Render full page every 10 stage completions; active.json saved per stage.','model_order':list(run.MODELS)})
    for model in run.MODELS:
        if model==run.MODELS[1] and (run.OUT/"hold_q8.json").exists():
            run.refresh(manifest,{"model":model,"stage":"held_by_user"});run.core.save(run.OUT/"active.json",{"model":model,"stage":"held_by_user"});return
        run.core.MODEL=model
        for stage in ('selection','assessment'):
            changed=0
            active={'model':model,'stage':stage,'schedule':'phased'}
            run.refresh(manifest,active)
            for j in manifest['jobs']:
                root=run.folder_for(model)/'records'/j['query_id']
                path=root/('selection.json' if stage=='selection' else 'assessment.json')
                if path.exists():
                    cached=run.core.read(path)
                    if cached.get('selections') is not None or cached.get('result') or cached.get('status')=='failed':continue
                selection_path=root/'selection.json'
                if stage=='assessment' and (not selection_path.exists() or run.core.read(selection_path).get('selections') is None):continue
                active={'model':model,'stage':stage,'case_id':j['case_id'],'module':j['module'],'schedule':'phased'}
                run.core.save(run.OUT/'active.json',active)
                payload=run.core.read(run.core.OUT/'records'/j['query_id']/'input.json')
                run.core.save(root/'input.json',payload)
                try:
                    if stage=='selection':run.select(payload,model,path,manifest)
                    else:
                        selection=run.core.read(selection_path)
                        filtered=run.core.filtered_payload(payload,selection['selections'],ds['units'])
                        run.core.assess(filtered,36864,path,'http://127.0.0.1:11434',{'model_digest':manifest['models'][model]['digest']})
                except Exception as e:run.core.save(root/'error.json',{'error':f'{type(e).__name__}: {e}'})
                changed+=1
                if changed%10==0:run.refresh(manifest,active)
            run.refresh(manifest,active)
        run.core.save(run.folder_for(model)/'finished.json',{'at':datetime.now(timezone.utc).isoformat(),'all_280_attempted':True})
    run.refresh(manifest,{'stage':'finished','all_models_attempted':True});run.core.save(run.OUT/'active.json',{'stage':'finished'})


if __name__=='__main__':main()
