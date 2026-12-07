"""LangGraph orchestration: actual cyclic StateGraph and bounded routing."""
from .nodes import Nodes, initial_state, FALLBACK
from .schemas import State


def build_graph(store, backend, settings):
    from langgraph.graph import StateGraph, START, END
    n = Nodes(store, backend, settings)
    graph = StateGraph(State)
    for name in ('retrieve', 'generate', 'critique', 'rewrite', 'accept', 'fallback'):
        graph.add_node(name, getattr(n, name))
    graph.add_edge(START, 'retrieve')
    graph.add_edge('retrieve', 'generate')
    graph.add_edge('generate', 'critique')
    graph.add_conditional_edges('critique', n.route, {'accept':'accept', 'rewrite':'rewrite', 'fallback':'fallback'})
    graph.add_conditional_edges('rewrite', n.after_rewrite, {'retrieve':'retrieve', 'fallback':'fallback'})
    graph.add_edge('accept', END)
    graph.add_edge('fallback', END)
    return graph.compile()


def run(graph, question, settings):
    state = initial_state(question)
    try:
        # At most 4 nodes per round plus final node; independent safety ceiling.
        return graph.invoke(state, config={'recursion_limit':4*(settings.max_retries+1)+5})
    except Exception as exc:
        # Fail closed on provider/graph errors; never return an unchecked draft.
        return dict(state, status='error', answer=FALLBACK, trace=[{'node':'error','type':type(exc).__name__}])
