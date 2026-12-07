import math, statistics

def percentile(values, p):
    if not values: raise ValueError('No latency samples')
    v=sorted(values); pos=(len(v)-1)*p; lo=math.floor(pos); hi=math.ceil(pos)
    return v[lo]+(v[hi]-v[lo])*(pos-lo)

def aggregate(rows):
    n=len(rows)
    if not n: raise ValueError('Empty evaluation')
    good=[r for r in rows if not r['error']]
    claims=sum(r['total_claims'] for r in good)
    supported=sum(r['supported_claims'] for r in good)
    latency=[r['latency_ms'] for r in rows if r['latency_ms'] is not None]
    return {'cases':n,'errors':n-len(good),'hallucination_rate':sum(r['hallucinated'] for r in good)/n,'relevancy':sum(r['relevant'] for r in good)/n,'faithfulness':supported/claims if claims else None,'claims':claims,'p50_ms':percentile(latency,.5) if latency else None,'p95_ms':percentile(latency,.95) if latency else None,'cost_per_query_usd':sum(r['cost_usd'] for r in rows)/n,'judge_cost_usd':sum(r['judge_cost_usd'] for r in rows),'retrieval_recall':statistics.mean([r['retrieval_recall'] for r in good if r['retrieval_recall'] is not None]) if any(r['retrieval_recall'] is not None for r in good) else None}

def gate(m,cfg,mode):
    failures=[]
    if m['cases']<cfg['minimum_cases']: failures.append('Insufficient golden cases')
    if m['errors']: failures.append(f"{m['errors']} evaluation errors (fail closed)")
    checks=[('hallucination_rate','max',cfg['max_hallucination_rate']),('relevancy','min',cfg['min_relevancy']),('faithfulness','min',cfg['min_faithfulness']),('p95_ms','max',cfg['max_p95_ms'][mode]),('cost_per_query_usd','max',cfg['max_cost_per_query_usd'])]
    for k,direction,limit in checks:
        v=m[k]
        if v is None or (v>limit if direction=='max' else v<limit): failures.append(f'{k}: {v} violates {direction} {limit}')
    return failures
