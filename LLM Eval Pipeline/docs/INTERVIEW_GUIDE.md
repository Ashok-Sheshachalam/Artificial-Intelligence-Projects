# Interview guide: LLM evaluation and regression testing

## Elevator pitch
I built a reference LLM evaluation pipeline that runs a versioned golden benchmark against a RAG system on each Git change. It computes groundedness, relevance, latency percentiles and estimated token cost, emits a machine-readable report and fails a configurable CI quality gate. Historical reports are visualized in a dashboard. The offline implementation is deterministic; the same orchestration can evaluate a real model with an independent LLM judge after configuration.

## Walk through a test case
1. `run.py` loads question and reference, then sends only the question to `pipeline.py`.
2. The retriever ranks documents by query-topic token overlap. The candidate answers with source IDs. In live mode the system prompt is also sent to the model.
3. `parse_answer` validates the JSON structure. The evaluator sees the reference and retrieved evidence, and checks grounding and citation validity.
4. The judge counts supported and unsupported claims and checks whether the answer is relevant. The runner also verifies abstention for questions lacking evidence.
5. `metrics.py` aggregates all 120 results. A single malformed or missing evaluation fails closed; aggregate hallucination >5% also fails.
6. GitHub Actions reads the exit code; required status checks prevent merging a failure. History artifacts support trend analysis.

## Common interview questions
**How is hallucination different from faithfulness?** Hallucination is a response-level rate; faithfulness is claim-level support. A response with nine supported claims and one unsupported claim is hallucinated but 90% faithful.

**How is relevancy different?** A grounded answer to the wrong question may be faithful yet irrelevant. A relevant-sounding answer can be unsupported and hallucinated.

**Why use golden datasets?** Fixed expected outputs allow regression comparison. Independent human review and a held-out dataset reduce benchmark contamination. Model-generated examples need verification.

**Why p95 instead of only average latency?** Tail latency represents the slower experiences that means can hide. p95 is a percentile, not the maximum or a guarantee for every request. Fix environment and workload when comparing runs.

**How do you block merges?** The Python runner exits 1 on a gate violation. GitHub Actions marks its required check failed. Configure repository rules explicitly; do not assume a failing job alone blocks a merge.

**How do you judge answers with paraphrases?** Exact match is suitable for this deterministic synthetic demo, but not broad natural language. Live mode uses an independent rubric-driven judge. Verify agreement against human labels, test bias and injection resistance, and freeze judge/version for comparable runs.

**What if the judge or API times out?** Record an error, fail closed, retain a partial report if the runner reaches aggregation. Never treat missing scores as success. In production, consider bounded retries and distinguish infrastructure failures from model quality failures.

**How do you isolate retrieval versus generation?** Track expected source recall independently of answer correctness. Missing evidence points toward retrieval; adequate evidence with a wrong answer points toward generation or prompting. This is a diagnostic, not a proof of root cause.

**How do you compare model costs?** Multiply actual prompt/completion token counts by configured per-million rates, divide by 1,000,000, then average over queries. Judge cost is separate. Provider billing may differ due to caching, rounding and other charges.

**What if the knowledge base changes legitimately?** Update references only after independent review, version the benchmark, and compare on a common subset. Never automatically regenerate expected labels from the candidate KB to make failures disappear.

**What would you improve in production?** Hybrid retrieval, stronger independent benchmark, holdouts, repeated sampling, relative baseline comparison, protected evaluation configuration, durable time-series storage, secret isolation, request budgets, privacy review, calibrated judges and observability.

## Practical exercises
- Run the clean and hallucination-fault demos and inspect the nonzero exit code and case-level errors.
- Change the return window in the KB without editing the golden data; inspect retrieval recall versus relevancy. Change several policies to cross the aggregate threshold.
- Tighten the demo SLA and inject latency, then inspect the p95 trend.
- Add new independently reviewed questions including multi-document and unanswerable cases.
- Configure a real model and a separate judge. Run a baseline, change the prompt, and compare report fingerprints, scores and cost.
- Push to GitHub, enable branch protection, and demonstrate a failing pull request and a corrected pull request.

## How to describe results accurately
The included offline benchmark has 120 synthetic examples. Clean and injected-regression results are measured locally; they are not claims about a real model. Real API and GitHub-hosted execution must be validated after setup. Do not describe this portfolio project as production work experience unless it genuinely was.
