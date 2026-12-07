import argparse, hashlib, json, os, subprocess, time
from pathlib import Path
from datetime import datetime,timezone
from .pipeline import Pipeline, parse_answer
from .judge import Judge
from .metrics import aggregate, gate

ROOT=Path(__file__).resolve().parents[1]
def load_jsonl(path): return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def commit():
    try: return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,stderr=subprocess.DEVNULL,text=True).strip()
    except (OSError,subprocess.CalledProcessError): return 'local-unversioned'

def validate(cases,docs):
    for rows in (cases,docs):
        if not rows or len({r['id'] for r in rows})!=len(rows): raise ValueError('Empty dataset or duplicate IDs')
    if len({r['question'] for r in cases})!=len(cases): raise ValueError('Duplicate questions')
    if not any(r['answerable'] for r in cases) or not any(not r['answerable'] for r in cases): raise ValueError('Need both answerable and unanswerable cases')
    # Golden source IDs are intentionally NOT checked against current KB: deletion should be evaluated as a regression.
    for r in cases:
        if bool(r['expected_source_ids'])!=r['answerable']: raise ValueError('Inconsistent golden labels')

def evaluate(case,pipeline,judge):
    row={'id':case['id'],'category':case['category'],'question':case['question'],'expected':case['expected_answer'],'answer':None,'citations':[],'retrieved_ids':[],'latency_ms':None,'cost_usd':0.,'judge_cost_usd':0.,'error':None,'relevant':False,'hallucinated':False,'total_claims':0,'supported_claims':0,'retrieval_recall':None}
    start=time.perf_counter()
    try:
        raw,sources,usage,latency=pipeline.run(case['question'])
        row.update(latency_ms=latency,cost_usd=usage.cost,retrieved_ids=[d['id'] for d in sources],input_tokens=usage.input_tokens,output_tokens=usage.output_tokens)
        expected=set(case['expected_source_ids']); retrieved=set(row['retrieved_ids'])
        row['retrieval_recall']=len(expected & retrieved)/len(expected) if expected else None
        answer=parse_answer(raw); row.update(answer=answer['answer'],citations=answer['citations'])
        score,j_usage=judge.score(case,answer,sources); row['judge_cost_usd']=j_usage.cost
        invalid_citations=bool(set(answer['citations'])-retrieved) or (score['abstains'] and bool(answer['citations'])) or (not score['abstains'] and not answer['citations'])
        row.update(relevant=score['relevant'] and not invalid_citations and score['abstains']!=case['answerable'],hallucinated=invalid_citations or score['supported_claims']<score['total_claims'],total_claims=score['total_claims'],supported_claims=score['supported_claims'] if not invalid_citations else 0)
    except Exception as exc:
        if row['latency_ms'] is None: row['latency_ms']=(time.perf_counter()-start)*1000
        # Do not put raw provider response or credentials into artifacts.
        row['error']=type(exc).__name__
    return row

def main():
    p=argparse.ArgumentParser(); p.add_argument('--mode',choices=['demo','live'],default='demo'); p.add_argument('--fault',choices=['none','hallucination','latency'],default='none'); p.add_argument('--config',type=Path,default=ROOT/'config/eval.json'); p.add_argument('--output',type=Path,default=ROOT/'artifacts/report.json'); a=p.parse_args()
    if a.mode=='live' and a.fault!='none': p.error('Fault injection is demo only')
    cfg=json.loads(a.config.read_text()); gp=ROOT/'data/golden.jsonl'; kp=ROOT/'data/knowledge_base.jsonl'; pp=ROOT/'prompts/system.txt'
    cases,docs=load_jsonl(gp),load_jsonl(kp); validate(cases,docs)
    pipeline=Pipeline(docs,pp.read_text(),cfg,a.mode,a.fault); judge=Judge(cfg,a.mode)
    rows=[evaluate(c,pipeline,judge) for c in cases]; metrics=aggregate(rows); failures=gate(metrics,cfg,a.mode)
    report={'timestamp':datetime.now(timezone.utc).isoformat(),'commit':commit(),'run_id':os.getenv('GITHUB_RUN_ID','local'),'run_attempt':os.getenv('GITHUB_RUN_ATTEMPT','1'),'mode':a.mode,'fault':a.fault,'model':cfg['model'] if a.mode=='live' else 'extractive-demo','judge':cfg['judge_model'] if a.mode=='live' else 'exact-match-demo','fingerprints':{'golden':digest(gp),'knowledge_base':digest(kp),'prompt':digest(pp),'config':digest(a.config)},'passed':not failures,'failures':failures,'metrics':metrics,'thresholds':cfg,'cases':rows}
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(metrics,indent=2)); print('QUALITY GATE:', 'PASS' if not failures else 'FAIL: '+'; '.join(failures))
    return int(bool(failures))
if __name__=='__main__': raise SystemExit(main())
