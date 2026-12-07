"""Business logic for graph nodes, independently testable without LangGraph."""
from .schemas import State, Draft, Verdict

FALLBACK = "I don't have enough information to answer this question reliably."

def initial_state(question: str) -> State:
    if not question.strip():
        raise ValueError('Question must not be empty')
    return dict(question=question.strip(), query=question.strip(), chunks=[], draft=None,
                verdict=None, attempts=0, queries=[], trace=[], status='running', answer='', citations=[])

def event(s, node, **details):
    return s['trace'] + [dict(node=node, **details)]

class Nodes:
    def __init__(self, store, backend, settings):
        self.store, self.backend, self.settings = store, backend, settings

    def retrieve(self, s: State):
        attempt = s['attempts'] + 1
        # Broaden retrieval after rejection; replace stale context with fresh results.
        k = min(self.settings.top_k * attempt, 20)
        chunks = self.store.search(s['query'], k)
        return dict(chunks=chunks, attempts=attempt, queries=s['queries']+[s['query']],
                    draft=None, verdict=None,
                    trace=event(s, 'retrieve', attempt=attempt, k=k, chunk_ids=[c['id'] for c in chunks]))

    def generate(self, s: State):
        draft = self.backend.generate(s['question'], s['chunks'], s['attempts']) if s['chunks'] else Draft(answer='', citations=[])
        return dict(draft=draft, trace=event(s, 'generate', attempt=s['attempts'], has_answer=bool(draft.answer.strip())))

    def critique(self, s: State):
        draft = s['draft']
        ids = {c['id'] for c in s['chunks']}
        if not draft or not draft.answer.strip() or not draft.citations or not set(draft.citations) <= ids:
            verdict = Verdict(grounded=False, relevant=False, complete=False, reason='Empty answer or missing/invalid citation IDs')
        else:
            cited = [c for c in s['chunks'] if c['id'] in draft.citations]
            verdict = self.backend.critique(s['question'], draft, cited)
        return dict(verdict=verdict, trace=event(s, 'critique', attempt=s['attempts'], grounded=verdict.grounded,
                    relevant=verdict.relevant, complete=verdict.complete, reason=verdict.reason))

    def route(self, s: State):
        v = s['verdict']
        if v and v.grounded and v.relevant and v.complete:
            return 'accept'
        return 'rewrite' if s['attempts'] < 1 + self.settings.max_retries else 'fallback'

    def rewrite(self, s: State):
        revised = self.backend.rewrite(s['question'], s['query'], s['verdict'].reason, s['queries']).strip()
        normalize = lambda q: ' '.join(q.lower().split())
        if not revised or normalize(revised) in {normalize(q) for q in s['queries']}:
            # No useful reformulation: stop rather than spin on the same query.
            return dict(query='', trace=event(s, 'rewrite', changed=False))
        return dict(query=revised, trace=event(s, 'rewrite', changed=True))

    def after_rewrite(self, s: State):
        return 'retrieve' if s['query'] else 'fallback'

    def accept(self, s: State):
        return dict(status='answered', answer=s['draft'].answer, citations=list(dict.fromkeys(s['draft'].citations)), trace=event(s, 'accept'))

    def fallback(self, s: State):
        return dict(status='insufficient_evidence', answer=FALLBACK, citations=[], trace=event(s, 'fallback'))
