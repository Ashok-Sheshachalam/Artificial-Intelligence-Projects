import json, os, re, time
from urllib.request import Request, urlopen
from dataclasses import dataclass

ABSTAIN = 'I do not have enough information in the provided sources.'

def words(text):
    return set(re.findall(r'[a-z0-9]+', text.lower()))

def retrieve(question, documents, k):
    q = words(question)
    ranked = sorted(documents, key=lambda d: (-len(q & words(d['topic']))/max(1,len(words(d['topic']))), -len(q & words(d['topic'])), d['id']))
    return [d for d in ranked if q & words(d['topic'])][:k]

@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0

class ChatClient:
    """Minimal OpenAI-compatible chat-completions transport; no external SDK."""
    def __init__(self, base_url, api_key, timeout):
        if not api_key or not base_url: raise ValueError('Live mode requires endpoint and API key')
        if not base_url.startswith('https://') and not base_url.startswith(('http://localhost:', 'http://127.0.0.1:')):
            raise ValueError('Use HTTPS (or local development endpoint)')
        self.url = base_url.rstrip('/') + '/chat/completions'
        self.key, self.timeout = api_key, timeout

    def call(self, model, messages, rates):
        if not model or model.startswith('configure-'): raise ValueError('Configure model ID')
        if any(not isinstance(rates.get(k), (int,float)) or rates[k] < 0 for k in ('input','output')):
            raise ValueError('Configure actual input and output token prices')
        body = json.dumps({'model':model,'messages':messages,'temperature':0,'response_format':{'type':'json_object'}}).encode()
        req = Request(self.url, data=body, headers={'Authorization':f'Bearer {self.key}','Content-Type':'application/json'})
        with urlopen(req, timeout=self.timeout) as resp:
            payload = json.load(resp)
        u = payload['usage']; a,b = u['prompt_tokens'],u['completion_tokens']
        if type(a) is not int or type(b) is not int or min(a,b)<0: raise ValueError('Invalid token accounting')
        usage = Usage(a,b,(a*rates['input']+b*rates['output'])/1_000_000)
        return payload['choices'][0]['message']['content'], usage

def parse_answer(raw):
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!= {'answer','citations'} or not isinstance(obj['answer'],str) or not obj['answer'].strip() or not isinstance(obj['citations'],list) or not all(isinstance(x,str) for x in obj['citations']):
        raise ValueError('Response must contain answer and citations only')
    return obj

class Pipeline:
    def __init__(self, documents, prompt, cfg, mode='demo', fault='none'):
        self.documents,self.prompt,self.cfg,self.mode,self.fault=documents,prompt,cfg,mode,fault
        self.client = ChatClient(os.getenv('LLM_BASE_URL',''),os.getenv('LLM_API_KEY',''),cfg['timeout_seconds']) if mode=='live' else None

    def run(self, question):
        start=time.perf_counter()
        sources=retrieve(question,self.documents,self.cfg['top_k'])
        if self.mode=='live':
            raw,usage=self.client.call(self.cfg['model'],[{'role':'system','content':self.prompt},{'role':'user','content':json.dumps({'question':question,'sources':sources})}],self.cfg['pricing_usd_per_million_tokens'])
        else:
            # Extractive simulation: reads retrieved source, never golden data.
            if not sources or 'vip exception' in question.lower(): answer={'answer':ABSTAIN,'citations':[]}
            else: answer={'answer':sources[0]['text'],'citations':[sources[0]['id']]}
            if self.fault=='hallucination' and 'new customer' in question.lower():
                answer['answer'] += ' All customers receive a $999 bonus.'
            if self.fault=='latency': time.sleep(0.03)
            raw,usage=json.dumps(answer),Usage()
        return raw, sources, usage, (time.perf_counter()-start)*1000
