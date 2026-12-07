# LLM EvalOps

Automated RAG evaluation and merge gating for prompt, model and knowledge-base changes. Python 3.10+; no runtime dependencies in the demo. Fictional customer-support domain. The benchmark is synthetic and must not be mistaken for a human-validated production dataset.

## Quick start

From the repository root:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell (instead): .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m evalops.run --mode demo
python scripts/dashboard.py
```

Open `artifacts/dashboard.html` in a browser. No web server is needed. `examples/dashboard.html` already contains two actual local demonstration runs. Inference is free and no API key is needed in demo mode.

## Try a failing change

```bash
python -m evalops.run --fault hallucination --output history/hallucination/report.json
python scripts/dashboard.py
```

The evaluation exits **1** (expected); it writes the report before returning. Run the dashboard command separately, not with `&&`. 24/120 answers get an unsupported bonus claim. Try a latency regression against a deliberately tight local SLA:

```bash
python -m evalops.run --fault latency --config config/latency-demo.json --output history/latency/report.json
python scripts/dashboard.py
```

The latency fault adds 30 ms per answer, above the 10 ms demo SLA in the separate test config. To accumulate local runs, use unique `--output history/<run-name>/report.json` paths. Default runs overwrite `artifacts/report.json`. Changing the KB text without changing the golden reference causes a relevance regression; a single changed fact may not cross the aggregate gate. Demo mode uses a deterministic extractive pipeline and **does not actually execute system prompts or model swaps**. Those changes require live mode.

## Real model evaluation

Use a trusted OpenAI-compatible chat-completions endpoint supporting JSON object response format, temperature 0, and prompt/completion usage accounting. The adapter is intentionally small and does not guarantee compatibility with every model or vendor.

1. Set `model` and `judge_model` in `config/eval.json` to two different supported model IDs. Use a separate, calibrated judge model. The candidate receives question + retrieved documents + system prompt; the judge receives the reference, candidate, question and cited evidence.
2. Enter the provider's actual input/output USD rates per million tokens for each model in the two pricing maps. The null defaults prevent silent zero-cost assumptions. Cost is an estimate of token charges, excluding hosting, cached-token discounts, retrieval infrastructure and taxes.
3. Set environment variables `LLM_BASE_URL` (the API base ending in `/v1` if required, not `/chat/completions`) and `LLM_API_KEY`. For a separate judge provider, set `JUDGE_BASE_URL` and `JUDGE_API_KEY` too. If omitted, the judge shares the candidate endpoint/key. Do not commit secrets.
4. Run `python -m evalops.run --mode live` then `python scripts/dashboard.py`.

Live runs send up to 120 candidate and 120 judge requests sequentially. No retries are performed: errors fail closed. Real API latency, cost and model performance have **not been tested** with credentials. Configure quotas, timeout, endpoint, prices and SLA before using. Use synthetic/non-sensitive data unless approved to send it to both providers. The example judge is a starting point, not ground truth; validate against independent human labels, include adversarial responses, and monitor agreement.

## GitHub Actions setup

Create a repository and push all source files, including `.github/workflows/evaluate.yml`:

```bash
git init -b main
git add .
git commit -m "Initial LLM evaluation pipeline"
git remote add origin <your-repository-url>
git push -u origin main
```

The workflow runs on every push, pull request and manual dispatch; pushes and PRs may both trigger evaluation. It runs tests then the golden dataset, returns nonzero on gate failure, retrieves up to 30 retained prior reports, generates the historical dashboard, and uploads a named artifact even when evaluation fails (provided a report was produced). Initialization errors may fail before a report exists. Download the artifact from Actions → run → Artifacts and open `dashboard.html`. Artifacts are requested for 90 days, subject to repository settings; history is a bounded rolling window, not a permanent metrics database. History download is best effort; failures are visible in workflow logs. For long-term tracking use a durable database or object store with retention, access control and run identifiers.

**Enable merge protection yourself:** Settings → Rules → Rulesets (or Branches → Branch protection) → protect `main`, require pull requests and required status check `quality-gate` (select the check from the workflow after its first run). Require the branch to be current where appropriate, disable bypass where supported, and require review for changes to prompts, evaluation code, golden data, thresholds and workflow. A failing action alone does not prevent a merge without branch protection. See [GitHub protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

For real-model CI: add repository variables `EVAL_MODE=live`, `LLM_BASE_URL`, optional `JUDGE_BASE_URL` and repository secrets `LLM_API_KEY`, optional `JUDGE_API_KEY`. The workflow defaults to demo. **Only enable live secrets in a trusted private/internal repository with trusted contributors.** PR code can be malicious; fork PRs do not normally get secrets and live runs will fail closed. Never switch to `pull_request_target` to run untrusted code with secrets. For public contributions, isolate live evaluation in a separately trusted runner or approved protected workflow and keep the required live check separate from the demo check. Pin actions to reviewed immutable SHAs in hardened deployments. CI configuration was prepared but not executed on GitHub here.

## Files and theoretical explanations

| File | Responsibility and theory |
| --- | --- |
| `data/golden.jsonl` | 120 fixed expected outputs; evaluation oracle, not retrieval data. Each case has category, expected answer and source IDs. |
| `data/knowledge_base.jsonl` | 24 fictional policy documents used only as RAG corpus. Stable source IDs enable provenance checks. |
| `scripts/build_dataset.py` | Deterministic synthetic benchmark generator. Do not rerun to automatically bless a changed knowledge base: review reference changes independently. |
| `prompts/system.txt` | System instructions enforcing source grounding, abstention, JSON format and injection resistance. Actual model reads this in live mode. |
| `config/eval.json` | Model IDs, prices, retrieval top-k, quality thresholds, SLA and timeout. Separates policy from execution code. |
| `config/latency-demo.json` | Same settings with intentionally tight 10 ms demo SLA for reproducible negative testing. |
| `evalops/__init__.py` | Python package marker. |
| `evalops/pipeline.py` | Lexical retrieval and inference adapter; separates retrieval from generation. Uses monotonic elapsed time for retrieval + generation; checks output schema and records token usage. |
| `evalops/judge.py` | Exact extractive demo scorer and independent semantic judge for live mode. Claim-level grounding uses only actually cited sources. |
| `evalops/metrics.py` | Aggregates test-case scores, interpolates percentiles and applies configurable gates. |
| `evalops/run.py` | Orchestrates loading, validation, inference, evaluation, aggregation, fingerprinting and report writing. Exit codes communicate status to CI. |
| `tests/test_evalops.py` | Tests deterministic behavior, hallucinations, wrong citations, latency gates, schema validation, abstention, errors and KB changes. |
| `.github/workflows/evaluate.yml` | CI trigger, test steps, evaluation, best-effort history retrieval and artifact upload. |
| `scripts/sync_history.py` | Uses GitHub API and CLI to retrieve recent reports with read-only token. |
| `scripts/dashboard.py` | Static HTML/SVG dashboard generation, run trend plots and failure drill-down; separates demo/live series. |
| `requirements-dev.txt` | Optional pytest dependency; core runtime uses standard library. |
| `.gitignore` | Excludes generated artifacts, environments and local secrets from version control. |
| `examples/*` | Actual demonstration reports and dashboard, including intentional failed runs. |
| `docs/INTERVIEW_GUIDE.md` | Interview concepts, implementation walkthrough, limitations and extension ideas. |

## Metric definitions

- Hallucination rate = count of responses with unsupported claims or invalid citations / total cases. Evaluation errors are counted separately and always block. A failed judge cannot silently pass the gate.
- Relevancy = correct/relevant responses with appropriate abstention and valid citations / total cases. Demo uses normalized exact answer matching, live uses semantic judgment.
- Faithfulness = total supported factual claims / total factual claims, aggregated across successful evaluations; pure abstention has no factual claims. Zero total claims produces undefined faithfulness and fails the gate. An invalid citation makes the answer fail grounding.
- Latency p50/p95 = interpolated percentiles of candidate retrieval and generation elapsed time, not judge time. The absolute p95 SLA is the regression guard; a relative previous-release baseline is not implemented. Demo latency is not predictive of real-model latency.
- Cost/query = average estimated candidate model token charges across queries. Judge expense is recorded separately; aborted requests may incur unreported charges, and the error gate blocks those runs. Demo costs are zero because there is no API inference.
- Retrieval recall = mean fraction of expected source IDs retrieved over answerable cases with available retrieval measurements. Tracked, not gated by default.

Reports include UTC timestamp, Git commit, model, judge, SHA-256 fingerprints of prompt/KB/golden/config, thresholds, per-case details and pass/fail status. Changes to dataset, judging rules or pricing can invalidate comparisons. The dashboard separates demo/live but does not enforce same-benchmark filtering; compare fingerprints and model/judge settings. It shows run order rather than equal time intervals. Reports include questions and responses; protect artifacts appropriately.

## Scope and next steps

This is a working portfolio reference implementation, not a production certification system. Synthetic questions use similar templates; expand to independently authored, reviewed, multi-document, conflicting-evidence, multilingual and out-of-domain samples. Keep a hidden holdout to reduce overfitting. Replace lexical retrieval with production vector/hybrid retrieval; evaluate the actual deployed prompt and adapter. Use repeated runs, confidence intervals, category-specific gates, judge calibration, immutable datasets, fixed comparable latency baselines and durable metrics storage. 120 cases give only coarse evidence of a true hallucination rate. Protect evaluation code and thresholds from unauthorized changes. Use a dedicated release check for real model evaluation and production monitoring after deployment.
