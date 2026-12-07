"""Generate an offline, self-contained report dashboard (no server required)."""
import argparse, html, json
from pathlib import Path

def esc(s): return html.escape(str(s),quote=True)
def fmt(v, kind):
    if v is None: return 'N/A'
    return f'{v:.1%}' if kind=='percent' else f'${v:.6f}' if kind=='cost' else f'{v:.2f} ms'
FIELDS=[('hallucination_rate','Hallucination rate','percent'),('relevancy','Answer relevancy','percent'),('faithfulness','Source faithfulness','percent'),('p50_ms','Latency p50','ms'),('p95_ms','Latency p95','ms'),('cost_per_query_usd','Cost per query','cost')]
def chart(runs,key,label,kind):
    values=[r['metrics'][key] for r in runs]; present=[v for v in values if v is not None]; high=1 if kind=='percent' else max(present+[.000001])*1.15
    xs=[48+i* (440/max(1,len(runs)-1)) for i in range(len(runs))]; pts=[(x,135-100*v/high,i,v) for i,(x,v) in enumerate(zip(xs,values)) if v is not None]
    lines=''.join(f'<line x1="48" y1="{y}" x2="488" y2="{y}" stroke="#dce4eb"/>' for y in (35,85,135))
    path=' '.join(f'{x:.2f},{y:.2f}' for x,y,_,_ in pts)
    dots=''.join(f'<circle cx="{x}" cy="{y}" r="4" fill="{"#147d68" if runs[i]["passed"] else "#c64545"}"><title>{esc(runs[i]["timestamp"])} — {fmt(v,kind)}</title></circle>' for x,y,i,v in pts)
    return f'<article><h3>{label}</h3><strong>{fmt(values[-1],kind)}</strong><svg viewBox="0 0 510 160" role="img" aria-label="{label} over time">{lines}<text x="2" y="39">{esc(fmt(high,kind))}</text><text x="2" y="139">0</text><polyline points="{path}" fill="none" stroke="#416d9b" stroke-width="2.5"/>{dots}<text x="48" y="153">oldest</text><text x="488" y="153" text-anchor="end">latest</text></svg></article>'
def section(mode,runs):
    latest=runs[-1]; m=latest['metrics']; status='PASS' if latest['passed'] else 'FAIL'; fail='; '.join(latest['failures']) or 'All configured gates passed.'
    history=''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in [r['timestamp'][:19],r['commit'][:12],r['model'],r['fault'],'PASS' if r['passed'] else 'FAIL',fmt(r['metrics']['hallucination_rate'],'percent'),fmt(r['metrics']['p95_ms'],'ms'),fmt(r['metrics']['cost_per_query_usd'],'cost')])+'</tr>' for r in reversed(runs))
    bad=[r for r in latest['cases'] if r['error'] or not r['relevant'] or r['hallucinated']]
    details=''.join('<tr>'+''.join(f'<td>{esc(x)}</td>' for x in [r['id'],r['category'],r['question'],r['expected'],r['answer'],r['error'] or ('Unsupported claim' if r['hallucinated'] else 'Incorrect or irrelevant')])+'</tr>' for r in bad)
    return f'''<section><h2>{esc(mode.upper())} runs <small>({len(runs)})</small></h2><p class="status {status.lower()}">{status} · {m['cases']} cases · {m['errors']} errors · {esc(latest['timestamp'][:19])} UTC</p><p>{esc(fail)}</p><div class="grid">{''.join(chart(runs,*f) for f in FIELDS)}</div><p>Retrieval recall: {fmt(m['retrieval_recall'],'percent')} · Evaluation judge cost: {fmt(m['judge_cost_usd'],'cost')} · Golden hash: <code>{esc(latest['fingerprints']['golden'][:12])}</code></p><h3>Run history</h3><div class="scroll"><table><thead><tr><th>UTC timestamp</th><th>Commit</th><th>Model</th><th>Fault</th><th>Gate</th><th>Hallucination</th><th>p95</th><th>Cost/query</th></tr></thead><tbody>{history}</tbody></table></div><h3>Latest run failures ({len(bad)})</h3><div class="scroll"><table><thead><tr><th>ID</th><th>Category</th><th>Question</th><th>Expected</th><th>Actual</th><th>Reason</th></tr></thead><tbody>{details or '<tr><td colspan="6">No failing cases.</td></tr>'}</tbody></table></div></section>'''
def main():
    p=argparse.ArgumentParser();p.add_argument('--inputs',nargs='+',type=Path,default=[Path('artifacts'),Path('history')]);p.add_argument('--output',type=Path,default=Path('artifacts/dashboard.html'));a=p.parse_args(); runs={}
    for path in a.inputs:
        for file in ([path] if path.is_file() else path.rglob('*report.json')):
            r=json.loads(file.read_text());runs[(r['timestamp'],r['commit'],r['mode'],r['fault'])]=r
    if not runs: raise SystemExit('No reports found')
    body=''.join(section(mode,sorted([r for r in runs.values() if r['mode']==mode],key=lambda r:r['timestamp'])) for mode in ('demo','live') if any(r['mode']==mode for r in runs.values()))
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LLM EvalOps | Quality dashboard</title><style>body{font:15px system-ui,sans-serif;background:#f2f5f8;color:#1b2d3d;margin:0}main{max-width:1200px;margin:auto;padding:32px}h1{font-size:34px;margin-bottom:6px}h2{border-bottom:1px solid #cbd5df;padding-bottom:10px}h3{font-size:16px;margin:0 0 12px}small{font-weight:400}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}article{background:white;border:1px solid #dce4eb;border-radius:9px;padding:16px}article strong{font-size:27px}svg{width:100%;margin-top:10px}svg text{font-size:10px;fill:#526576}.status{font-weight:700}.pass{color:#147d68}.fail{color:#b63535}.scroll{overflow:auto;background:white;border:1px solid #dce4eb;border-radius:8px;margin-bottom:22px}table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:11px;border-bottom:1px solid #e2e8ef;vertical-align:top}th{background:#e8eef5}section{margin-top:36px}p{line-height:1.6}</style><main><h1>LLM EvalOps</h1><p>Evaluation trends and regression diagnostics. Green points passed; red points failed. Separate panels prevent mixing simulated and real model timings. Each point is a run, not a fixed time interval. Compare like-for-like datasets and configurations.</p>'''+body+'</main></html>'
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(page,encoding='utf-8');print(a.output)
if __name__=='__main__': main()
