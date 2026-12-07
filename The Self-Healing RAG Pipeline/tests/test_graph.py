import pytest
pytest.importorskip('langgraph')
from rag.config import Settings
from rag.graph import build_graph, run
from rag.models import DemoBackend
from rag.nodes import FALLBACK
from rag.vector_store import VectorStore, HashEmbeddings, load_chunks

@pytest.fixture
def system():
    settings = Settings()
    store = VectorStore(load_chunks(settings.knowledge_dir), HashEmbeddings())
    return build_graph(store, DemoBackend(), settings), settings

@pytest.mark.parametrize('question,status,attempts,needle', [
    ('How many days do I have to request a refund?', 'answered', 1, '14 calendar days'),
    ('Where are failed-payment notifications sent?', 'answered', 2, 'billing email'),
    ('What is the CEO salary?', 'insufficient_evidence', 3, FALLBACK),
])
def test_graph_paths(system, question, status, attempts, needle):
    graph, settings = system
    s = run(graph, question, settings)
    assert s['status'] == status and s['attempts'] == attempts and needle in s['answer']
    if status != 'answered': assert not s['citations']
    if attempts == 2: assert [e['node'] for e in s['trace']] == ['retrieve','generate','critique','rewrite','retrieve','generate','critique','accept']


def test_graph_provider_error_fails_closed():
    class Broken(DemoBackend):
        def generate(self, *args): raise RuntimeError('provider failure')
    settings = Settings()
    store = VectorStore(load_chunks(settings.knowledge_dir), HashEmbeddings())
    s = run(build_graph(store, Broken(), settings), 'refund days?', settings)
    assert s['status'] == 'error' and s['answer'] == FALLBACK and not s['citations']
