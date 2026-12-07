from pathlib import Path
import pytest
from rag.config import Settings
from rag.models import DemoBackend
from rag.nodes import Nodes, initial_state, FALLBACK
from rag.schemas import Draft, Verdict
from rag.vector_store import VectorStore, HashEmbeddings, load_chunks


def fixture_nodes(backend=None, retries=2):
    settings = Settings(max_retries=retries)
    return Nodes(VectorStore(load_chunks(settings.knowledge_dir), HashEmbeddings()), backend or DemoBackend(), settings)


def advance(nodes, s, name):
    return dict(s, **getattr(nodes, name)(s))


def round_trip(nodes, s):
    for name in ('retrieve','generate','critique'):
        s = advance(nodes, s, name)
    return s


def test_approved_answer():
    n = fixture_nodes()
    s = round_trip(n, initial_state('How many days do I have to request a refund?'))
    assert n.route(s) == 'accept'
    result = advance(n, s, 'accept')
    assert result['status'] == 'answered' and '14 calendar days' in result['answer']
    assert result['citations'] == ['refunds.md#1']


def test_rejected_draft_then_heals():
    n = fixture_nodes()
    s = round_trip(n, initial_state('Where are failed-payment notifications sent?'))
    assert 'SMS' in s['draft'].answer
    assert n.route(s) == 'rewrite'
    s = advance(n, s, 'rewrite')
    assert n.after_rewrite(s) == 'retrieve'
    s = round_trip(n, s)
    assert n.route(s) == 'accept'
    s = advance(n, s, 'accept')
    assert s['attempts'] == 2 and 'billing email' in s['answer']
    assert 'SMS' not in s['answer'] and s['citations'] == ['billing.md#1']


def test_exhausted_retries_returns_safe_fallback():
    n = fixture_nodes()
    s = initial_state('What is the CEO salary?')
    for attempt in range(3):
        s = round_trip(n, s)
        if attempt < 2:
            assert n.route(s) == 'rewrite'
            s = advance(n, s, 'rewrite')
    assert n.route(s) == 'fallback'
    s = advance(n, s, 'fallback')
    assert s['attempts'] == 3 and s['answer'] == FALLBACK and s['citations'] == []


def test_invalid_citations_block_even_if_critic_would_approve():
    class Bad(DemoBackend):
        def generate(self, *args): return Draft(answer='Invented', citations=['missing#1'])
        def critique(self, *args): raise AssertionError('Invalid citations must not reach critic')
    n = fixture_nodes(Bad(), retries=0)
    s = round_trip(n, initial_state('refund'))
    assert not s['verdict'].grounded and n.route(s) == 'fallback'


def test_repeated_query_stops_early():
    class Repeat(DemoBackend):
        def rewrite(self, question, query, reason, previous): return '  ' + query.upper() + '  '
    n = fixture_nodes(Repeat())
    s = round_trip(n, initial_state('unknown information'))
    s = advance(n, s, 'rewrite')
    assert n.after_rewrite(s) == 'fallback'


def test_critic_requires_all_three_checks():
    n = fixture_nodes(retries=0)
    s = initial_state('question')
    s['attempts'] = 1
    s['verdict'] = Verdict(grounded=True, relevant=True, complete=False, reason='Incomplete')
    assert n.route(s) == 'fallback'


def test_chunking_and_vector_search(tmp_path):
    (tmp_path/'doc.md').write_text('alpha beta gamma delta epsilon zeta', encoding='utf-8')
    chunks = load_chunks(tmp_path, size=3, overlap=1)
    assert [x['text'] for x in chunks] == ['alpha beta gamma','gamma delta epsilon','epsilon zeta']
    store = VectorStore(chunks, HashEmbeddings())
    assert store.search('alpha beta', 1)[0]['id'] == 'doc.md#1'


def test_empty_question_and_config():
    with pytest.raises(ValueError): initial_state('  ')
    with pytest.raises(ValueError): Settings(max_retries=100)


def test_empty_retrieval_never_generates():
    class EmptyStore:
        def search(self, query, k): return []
    class NoModel(DemoBackend):
        def generate(self, *args): raise AssertionError('Should skip empty retrieval')
    n = Nodes(EmptyStore(), NoModel(), Settings(max_retries=0))
    s = round_trip(n, initial_state('unknown'))
    assert n.route(s) == 'fallback'
