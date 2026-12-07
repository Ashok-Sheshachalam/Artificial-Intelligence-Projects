import json
from pathlib import Path
import pytest
from evalops.pipeline import Pipeline, parse_answer, ABSTAIN, retrieve
from evalops.judge import Judge, exact_judge
from evalops.metrics import aggregate, gate, percentile
from evalops.run import evaluate, load_jsonl, validate
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'config/eval.json').read_text())
CASES=load_jsonl(ROOT/'data/golden.jsonl'); DOCS=load_jsonl(ROOT/'data/knowledge_base.jsonl')

def run(fault='none'):
    p=Pipeline(DOCS,'',CFG,'demo',fault);j=Judge(CFG,'demo')
    return [evaluate(c,p,j) for c in CASES]

def test_dataset():
    validate(CASES,DOCS); assert len(CASES)==120; assert len({c['category'] for c in CASES})==5

def test_clean_pipeline():
    m=aggregate(run()); assert not gate(m,CFG,'demo'); assert m['hallucination_rate']==0; assert m['faithfulness']==1; assert m['relevancy']==1

def test_hallucination_regression():
    m=aggregate(run('hallucination')); assert m['hallucination_rate']==.2; assert any('hallucination_rate' in f for f in gate(m,CFG,'demo'))

def test_latency_gate():
    m=aggregate(run()); m['p95_ms']=CFG['max_p95_ms']['demo']+1; assert any('p95_ms' in f for f in gate(m,CFG,'demo'))

def test_threshold_boundary():
    m=aggregate(run()); m['hallucination_rate']=.05; assert not gate(m,CFG,'demo'); m['hallucination_rate']=.051; assert gate(m,CFG,'demo')

def test_percentiles():
    assert percentile([1,2,3,4,5],.5)==3; assert percentile([1,2,3,4,5],.95)==pytest.approx(4.8)

@pytest.mark.parametrize('raw',['not JSON','{"answer":"x"}','{"answer":"x","citations":"y"}','{"answer":"","citations":[]}'])
def test_bad_schema(raw):
    with pytest.raises(ValueError): parse_answer(raw)

def test_citation_required():
    c=CASES[0]; result,_=exact_judge(c,{'answer':c['expected_answer'],'citations':[]},DOCS); assert result['supported_claims']==0

def test_errors_fail_closed():
    class Broken:
        def run(self,q): raise TimeoutError()
    rows=run(); rows[0]=evaluate(CASES[0],Broken(),Judge(CFG,'demo')); m=aggregate(rows); assert m['errors']==1; assert gate(m,CFG,'demo')

def test_unanswerable():
    rows=run(); assert all(r['answer']==ABSTAIN and not r['citations'] and r['relevant'] for r in rows if r['category']=='unanswerable')

def test_missing_knowledge_regression():
    p=Pipeline(DOCS[1:],'',CFG);j=Judge(CFG,'demo'); rows=[evaluate(c,p,j) for c in CASES]; assert aggregate(rows)['relevancy']<1

def test_invalid_citation():
    from evalops.pipeline import Usage
    class Fake:
        def run(self,q): return json.dumps({'answer':CASES[0]['expected_answer'],'citations':['missing']}),DOCS[:1],Usage(),1
    r=evaluate(CASES[0],Fake(),Judge(CFG,'demo')); assert r['hallucinated'] and not r['relevant']
