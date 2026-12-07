# File-by-file theory and interview guide

## 1. Project structure

| File | Responsibility and theory |
|---|---|
| `app.py` | Composition root and CLI. It loads settings, chooses real or demo adapters, indexes documents, compiles the graph and prints only the final result. Separating startup from domain logic makes testing and provider switching easier. |
| `rag/__init__.py` | Marks the module directory as a Python package. No business logic. |
| `rag/config.py` | Immutable configuration dataclass; reads environment variables and validates retry/top-k bounds. This avoids hard-coding secrets and gives predictable limits. |
| `rag/schemas.py` | Shared state and Pydantic structured outputs. State is the information passed across nodes; the Draft, Verdict and Reformulation schemas define contracts for model responses. Schema validation checks form, not truth. |
| `rag/vector_store.py` | Loads Markdown, splits words into overlapping chunks with source IDs, embeds text, normalizes vectors and performs top-k cosine similarity search. The protocol allows swapping embeddings. Hash vectors are a lexical stand-in, not semantic embeddings. |
| `rag/prompts.py` | System instructions for generation, critique and rewriting. Grounding requirements, original intent and untrusted data boundaries are defined here. Changes should be evaluated against a test set. |
| `rag/models.py` | Provider adapter. Uses LangChain ChatOpenAI structured output, distinct generator/critic calls and a rewriter. The demo is scripted to reproduce rejection and recovery without network calls. |
| `rag/nodes.py` | Domain logic for retrieve, generate, critique, rewrite, accept and fallback. Implements citation membership checks, bounded retries, repeated-query detection and per-node traces. This file contains most of the self-healing behavior. |
| `rag/graph.py` | LangGraph StateGraph orchestration. Defines nodes, fixed edges, conditional edges, the backward loop and terminal states; compiles to an executable graph. `run` applies a recursion ceiling and fails closed on errors. |
| `knowledge_base/billing.md` | Fictional billing and payment notifications facts, used for the recovery example. |
| `knowledge_base/refunds.md` | Fictional refund eligibility and processing rules, used for direct successful retrieval. |
| `knowledge_base/security.md` | Fictional password reset and MFA facts, used as extra retrieval evidence. |
| `knowledge_base/support.md` | Fictional support schedule and ticket instructions, providing more search candidates. |
| `tests/test_nodes.py` | Nine isolated tests for happy path, retry, abstention, malformed citations, duplicate queries, critic completeness, chunking/search, invalid configuration and empty retrieval. No network. |
| `tests/test_graph.py` | Integration tests for the real compiled graph: direct success, retry success, retry exhaustion and fail-closed provider error. Requires LangGraph. |
| `requirements.txt` | Dependency version ranges; not a fully locked environment. Install to recreate the project; lock tested versions before production. |
| `.env.example` | Template for model names, secret location and operational settings. Contains no secret. |
| `.gitignore` | Prevents local credentials, environments and caches from being accidentally committed. |
| `.github/workflows/tests.yml` | CI workflow for push/PR test execution using Python 3.11. Configure branch protection separately if tests must block merges. |
| `README.md` | Installation, demo, architecture, verification and limitations. |
| `FILE_GUIDE.md` | This theoretical explanation and interview preparation material. |

## 2. Core theory

### Ingestion, embeddings and retrieval

A long document is split into smaller chunks so the model receives a focused context rather than an entire corpus. Overlap reduces information loss at boundaries. An embedding converts text into a numeric vector; semantically similar text tends to have nearby vectors when a suitable semantic embedding model is used. Cosine similarity is dot(q,d)/(norm(q)*norm(d)); normalizing both vectors makes the dot product sufficient. The index selects the top-k chunks. Similarity does not prove relevance or truth. The system rebuilds the index when launched; a production system would persist and version it.

### Generator

The generator takes the original question and retrieved context. It returns a structured Draft with answer text and supporting chunk IDs. A system prompt forbids outside facts, but a prompt is not a guarantee. The graph therefore never publishes the draft directly.

### Critic

The critic checks groundedness (are material claims entailed by cited evidence?), relevance (does the answer address the original question?) and completeness (does it cover all requested parts?). Deterministic checks reject missing/unknown IDs before calling the critic. A true Boolean verdict means the model judged it acceptable, not proof of factual correctness. A structured Pydantic schema ensures the decision can be consumed programmatically.

### State and conditional routing

State contains original question, current retrieval query, chunks, draft, verdict, attempts, previous queries, trace, status, final answer and citations. Each node returns only fields that change. LangGraph merges those updates into the shared state. Fixed edges connect retrieve -> generate -> critique. Conditional edges route to accept, rewrite, or fallback. Rewrite routes back to retrieve if new or to fallback if repeated. This is a cycle, not a recursive Python function call.

### Self-healing and termination

The critic reason guides rewriting, and top-k broadens each round. The original question remains the anchor for generation and evaluation. An attempt is counted on retrieval; max_retries counts additional rounds. Failed answers never become final output. Repeated/empty queries end early, and the recursion limit is a secondary ceiling. This addresses hallucination and retrieval failures but cannot create knowledge absent from the corpus.

### Observability and security

Trace events record node names, chunk IDs, attempt numbers and verdicts. Useful metrics include faithfulness, answer correctness, coverage, retry recovery, abstention, latency and cost. Avoid logging sensitive content; even critic reasons can include it. Treat documents as untrusted input, separate roles in prompts and apply ACLs before retrieval in production. An LLM judge alone cannot guarantee resistance to injection.

## 3. Interview questions with sample answers

**Why LangGraph instead of a linear LangChain chain?** The workflow requires branching and backward transitions based on state. LangGraph explicitly represents these and supports bounded execution. A linear chain does not naturally represent the feedback loop.

**How do you detect hallucinations?** I verify citation IDs programmatically, then ask a critic to compare the answer with the cited chunks and evaluate groundedness, relevance and completeness. It is a probabilistic detector, so I would measure its precision and recall on labeled data.

**How do you avoid infinite loops?** A retry budget permits only a fixed number of retrieval rounds. Repeated or empty reformulations stop early. LangGraph's recursion limit independently protects the graph from unexpected cycles.

**What if the knowledge base doesn't contain the answer?** After the permitted retries, the graph returns an explicit insufficient-evidence response with no citations. Provider errors are distinguished from evidence failures in the status.

**What if the critic approves a wrong answer?** This can occur due to correlated model errors, prompt injection or weak entailment reasoning. I would evaluate false acceptance, calibrate a stronger/different judge, add deterministic claim checks where possible and use human review for high-stakes decisions.

**How do you reduce cost and latency?** Limit top-k and retry counts, cache document embeddings, persist the index, use retrieval filters and reranking, instrument per-node latency and token usage, and consider a smaller calibrated critic. Avoid blindly adding retries when evidence is missing.

**How would you scale it?** Use a persistent vector database, document versioning, ACL-aware retrieval, asynchronous API workers, deadlines and monitoring. Establish a labeled evaluation set and compare against a no-retry baseline before rollout.

## 4. Practical exercises

1. Run the three demo questions with `--trace`. Explain why each takes its path.
2. Set `MAX_RETRIES=0`, rerun the notification case, and observe the fallback.
3. Add a test backend returning an unsupported claim with a valid chunk ID; verify the critic rejects it.
4. Add a new Markdown policy and use live mode to ask a supported question. Then ask for a detail absent from the policy and compare behavior.
5. Add token-aware splitting and compare retrieval recall@k before and after.
6. Build a labeled golden dataset, measure supported answer accuracy and abstention, and compare the self-healing graph to single-pass RAG. Track p50/p95 latency and cost per answered question.
7. Add a FastAPI interface, persistent vector store and a dashboard. Keep the graph orchestration separate from transport code.

## 5. Interview project pitch (adapt to work you actually complete)

I built a self-healing RAG prototype with LangGraph, a vector index and structured critic feedback. The graph retrieves and generates, validates citations and evidence, and routes rejected drafts through query reformulation and fresh retrieval. Bounded retries and safe abstention prevent unchecked drafts from being returned intentionally. I included deterministic tests to demonstrate the recovery and failure paths, and identified production extensions for persistent search, evaluation and monitoring. I would report only measured results rather than claiming a hallucination-reduction percentage without an evaluation dataset.
