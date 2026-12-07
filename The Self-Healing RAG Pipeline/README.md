# Self-Healing RAG with LangGraph

A portfolio project demonstrating retrieval, generation, evidence verification, query reformulation and bounded retries. It never intentionally publishes a rejected draft. The example policies are fictional. Python 3.11 is recommended.

## Quick start

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell (instead of the above): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py "How many days do I have to request a refund?" --trace
python app.py "Where are failed-payment notifications sent?" --trace
python app.py "What is the CEO salary?" --trace
python app.py --diagram
python -m pytest -q
```

The default mode uses deterministic hashed-word vectors and a scripted teaching backend. It does not call an LLM, need an API key or incur API charges. The notification question intentionally produces a wrong first draft to demonstrate the feedback loop. Demo mode handles only a few sample intents and is not a general question-answering system.

### Live mode (real LLM and embeddings)

Copy `.env.example` to `.env` (`cp .env.example .env` on macOS/Linux, `Copy-Item .env.example .env` on PowerShell). Set `OPENAI_API_KEY` to your own key. Choose supported model IDs in `.env`; defaults are examples, not a guarantee of account access. API usage may incur charges. Never commit the key or place private data in the example knowledge base.

```bash
python app.py "How long do password reset links last?" --live --trace
```

The knowledge base is indexed at startup, so edits are picked up on the next command invocation. Add UTF-8 Markdown documents to `knowledge_base/`. The current index is in memory (not persisted); live mode re-embeds documents each CLI run.

## Design

```mermaid
flowchart TD
  S[Start] --> R[Retrieve]
  R --> G[Generate]
  G --> C[Critique]
  C -->|Grounded relevant complete| A[Accept]
  C -->|Rejected and budget remains| W[Rewrite]
  W -->|New query| R
  W -->|Empty or duplicate| F[Safe fallback]
  C -->|Budget exhausted| F
  A --> E[End]
  F --> E
```

`MAX_RETRIES=2` means one initial attempt plus at most two retries (three retrieval rounds total). Retrieval increases top-k each round, capped at 20, and replaces stale chunks. The original question never changes. The revised query is used only for retrieval. The critic sees only cited evidence, and an exact ID membership check runs first. All three critic flags must be true to accept. A recursion limit is an independent guard against accidental infinite loops. An empty/repeated reformulation stops early. Runtime graph/provider exceptions return status `error` and safe fallback, with exception class only in trace; startup failures exit nonzero. The status distinguishes missing knowledge from infrastructure errors.

### Expected demo behavior (not recorded live LLM output)

| Question | Status | Attempts | Expected answer |
|---|---|---:|---|
| How many days do I have to request a refund? | answered | 1 | Refund requests must be submitted within 14 calendar days of purchase. |
| Where are failed-payment notifications sent? | answered | 2 | Failed-payment notifications are sent to the account billing email address. |
| What is the CEO salary? | insufficient_evidence | 3 | I don't have enough information to answer this question reliably. |

The first successful answer cites `refunds.md#1`; the second cites `billing.md#1`. The fallback has no citations. Trace reveals the actual path and critic verdict, not model hidden reasoning. It may include sensitive critic feedback in live mode; do not enable publicly without redaction.

## Verification

At packaging time, 9 node/vector/config tests passed and 1 graph test module was skipped because LangGraph was unavailable and the package index did not provide it in the build environment. The skipped module includes four graph integration cases. Python compilation passed. Live OpenAI calls were not made. GitHub Actions is configured to install dependencies and run the full suite on pushes and pull requests; it has not been executed here.

## Limitations and production extensions

- A model critic is probabilistic and can approve a hallucination or reject a good answer. Citation IDs alone are not semantic evidence. Calibrate on a human-labeled dataset; track false acceptance, false rejection, faithfulness, answer coverage, retry success and abstention rates.
- The critic and generator default to the same model family, so correlated errors are possible. Try a different stronger critic, calibrated NLI, or human review for high-risk cases. No claim of zero hallucinations is made.
- Word-based chunking, brute-force cosine search and re-indexing on startup are intentionally simple; replace with token-aware splitting, persisted Qdrant/pgvector, hybrid search, reranking and versioned indexing as scale grows.
- Retrieved chunks are untrusted data. Prompts instruct the models not to follow embedded instructions, but this is not a complete injection defense. Add input validation, tenant-level access filtering, redaction and adversarial tests.
- There is a retry count and individual provider timeout, but no hard end-to-end latency or dollar budget. Introduce deadlines, token budgets, rate limits, monitoring and request cancellation.
- This is a single-request CLI prototype, not a deployed multi-user service. Add API authentication, request isolation, observability, deployment and operational monitoring as needed.

## Documentation

Read `FILE_GUIDE.md` for a file-by-file explanation, interview questions and implementation exercises. Official reference: https://docs.langchain.com/oss/python/langgraph/graph-api and https://reference.langchain.com/python/langchain-openai/chat_models/base/ChatOpenAI/with_structured_output .
