"""Command-line entry point. Demo needs no API key; live mode uses OpenAI."""
import argparse
import json
import os
import sys
from rag.config import Settings
from rag.models import DemoBackend, OpenAIBackend
from rag.vector_store import HashEmbeddings, VectorStore, load_chunks
from rag.graph import build_graph, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question', nargs='?')
    parser.add_argument('--live', action='store_true', help='Use paid OpenAI embeddings and LLMs')
    parser.add_argument('--trace', action='store_true', help='Show node decisions (may contain sensitive critic feedback)')
    parser.add_argument('--diagram', action='store_true', help='Print actual compiled graph as Mermaid')
    args = parser.parse_args()
    if not args.question and not args.diagram:
        parser.error('Provide a question or --diagram')
    try:
        settings = Settings.from_env()
        if args.live:
            if not os.getenv('OPENAI_API_KEY'):
                parser.error('Set OPENAI_API_KEY in .env for --live')
            from langchain_openai import OpenAIEmbeddings
            embeddings = OpenAIEmbeddings(model=settings.embedding_model, request_timeout=30, max_retries=1)
            backend = OpenAIBackend(settings)
        else:
            embeddings, backend = HashEmbeddings(), DemoBackend()
        store = VectorStore(load_chunks(settings.knowledge_dir), embeddings)
        graph = build_graph(store, backend, settings)
        if args.diagram:
            print(graph.get_graph().draw_mermaid())
            return 0
        result = run(graph, args.question, settings)
        output = {k:result[k] for k in ('status','answer','citations','attempts')}
        if args.trace:
            output['trace'] = result['trace']
            output['queries'] = result['queries']
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return 1 if result['status'] == 'error' else 0
    except Exception as exc:
        print(f'Initialization failed: {type(exc).__name__}. Check setup and configuration.', file=sys.stderr)
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
