# MediCheck

**Cross-model verified medicine interaction checker grounded in FDA drug labels.**  
Built for **HackOdisha 6.0** with **Next.js**, **FastAPI**, **LangGraph**, and **Featherless AI**.

> **Medical Safety Disclaimer:** MediCheck is an informational decision-support tool grounded in retrieved FDA drug-label text and is **not** a substitute for professional medical advice, diagnosis, or treatment. Model agreement is not proof of clinical accuracy, and missing label evidence does not mean a combination is safe. Always consult a qualified doctor or pharmacist before starting, stopping, or changing any medication.

---

## Key Features

- **Indian Brand & Combination Normalization:** Maps Indian brand names (e.g., `Dolo`, `Combiflam`, `Ecosprin`, `Warf`, `Augmentin`, `Omez`) via `backend/app/data/brands.json`, recognizes canonical generic names locally, and falls back to the NLM RxNorm `approximateTerm` API.
- **Grounded FDA Drug-Label Evidence:** Fetches and caches interaction, warning, and boxed-warning snippets from openFDA (`https://api.fda.gov/drug/label.json`). Pairs without retrieved evidence stay `unknown` rather than guessing.
- **Parallel 3-Model Verification (Featherless AI):** Executes three distinct open-weight instruct models concurrently in one batched call per model via Featherless AI's OpenAI-compatible API (`https://api.featherless.ai/v1`), with per-model timeout, HTTP 429, and malformed-JSON isolation:
  1. `Qwen/Qwen3-4B-Instruct-2507`
  2. `microsoft/Phi-3.5-mini-instruct`
  3. `google/gemma-4-E4B-it`
- **Safety-Biased Consensus & Verbatim Grounding:** Escalates dissenting higher-severity votes, flags pharmacist review when models disagree or evidence is thin, and verifies `evidenceQuote` verbatim against retrieved FDA label text.
- **Duplicate Active Ingredient Detection:** Flags when 2+ submitted medicines (including combination brands such as `Dolo` + `Combiflam`) share a verified active generic ingredient, warning of accidental overdose risk without relying on raw brand-name similarity.
- **Evidence Coverage Indicator:** Distinguishes `available`, `partial`, and `unavailable` label coverage per pair and overall, explicitly separated from clinical confidence.
- **Pairwise Interaction Matrix:** Displays all $n(n-1)/2$ canonical unique medicine pairs (up to 6 medicines / 15 pairs) with severity, confidence, coverage, and review status—no duplicate or reversed pairs.
- **Explainability Dashboard:** Exposes per-pair consensus severity, agreement/disagreement status, individual model votes and reasoning, verbatim quote verification status, and collapsible retrieved FDA label excerpts.
- **Privacy-Safe Model Performance Monitoring:** Tracks per-model latency (`avg`/`min`/`max`), success/failure rates, timeouts, HTTP 429s, invalid JSON counts, skipped-no-evidence counts, and inter-model consistency via `GET /api/metrics` without storing or logging medicine names or secrets.

---

## Architecture

```text
START -> normalize -> evidence -> [model_0 | model_1 | model_2] (parallel) -> consensus + insights -> END
```

```text
medicheck/
  backend/
    app/
      main.py            # FastAPI app (GET /health, POST /api/check, GET /api/metrics, CORS)
      schemas.py         # Single source of truth Pydantic API contract
      graph.py           # LangGraph parallel 3-model pipeline + Featherless ChatOpenAI client
      normalize.py       # Indian brand map + local generics + RxNorm fallback
      evidence.py        # openFDA drug-label retrieval, snippet extraction & disk cache
      prompt.py          # Evidence-only JSON-only batched prompt templates
      consensus.py       # 3-vote consensus, safety escalation & verbatim quote check
      duplicates.py      # Duplicate active ingredient detection (verified generics only)
      insights.py        # Evidence coverage, pairwise matrix & explainability builders
      monitoring.py      # Thread-safe, privacy-safe model latency & reliability telemetry
      data/brands.json   # Indian brand -> generic mapping
      cache/             # Pre-cached openFDA labels and pair snippets
    eval/
      cases.json         # 20-case known-interaction benchmark set
      run.py             # Evaluation runner
      results.json       # Measured 20-case benchmark output
    tests/
      test_stage5_comprehensive.py  # Offline unittest suite (zero external API calls)
    test_models.py       # Live Featherless candidate benchmark & concurrency check
    requirements.txt
  frontend/
    app/
      page.tsx           # Medicine Interaction Checker UI
      accuracy/page.tsx  # Benchmark accuracy & live operational metrics (/accuracy)
    src/
      api.ts             # Typed fetch client for /api/check and /api/metrics
      types.ts           # TypeScript mirror of backend/app/schemas.py
      components/        # DuplicateIngredientsBanner, EvidenceCoverageBadge, PairwiseMatrixPanel,
                         # ExplainabilityDashboard, PerformanceMonitoringPanel, InteractionCard, etc.
```

---

## API Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Readiness probe, configured model IDs, API key status (`boolean`), and module wiring status |
| `POST` | `/api/check` | Accepts `{ "medicines": string[], "language": "en" }` (1–6 medicines) and returns `medicines`, `interactions`, `duplicateIngredients`, `evidenceCoverageSummary`, `pairwiseMatrix`, and `explainability` |
| `GET` | `/api/metrics` | Privacy-safe operational model latency, failure/timeout/429/JSON rates, and inter-model agreement stats (no medicine names or secrets) |

---

## Setup & Running Locally

### 1. Backend (`backend/`)

```powershell
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

python -m pip install -r requirements.txt
```

Create `backend/.env` (ignored by Git — never commit):

```env
FEATHERLESS_API_KEY=your_featherless_api_key_here
ALLOWED_ORIGINS=http://localhost:3000
```

Start the FastAPI server:

```powershell
uvicorn app.main:app --reload --port 8000
```

- Health check: `http://localhost:8000/health`
- Interactive Swagger docs: `http://localhost:8000/docs`
- Operational metrics: `http://localhost:8000/api/metrics`

### 2. Frontend (`frontend/`)

```powershell
cd frontend
npm install
```

Create `frontend/.env.local` (optional if backend runs on `http://localhost:8000`):

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_USE_MOCK=false
```

Start the Next.js development server:

```powershell
npm run dev
```

Open:
- `http://localhost:3000` — Interaction Checker (cards, duplicate ingredient warnings, evidence coverage, pairwise matrix, and explainability tabs)
- `http://localhost:3000/accuracy` — Evaluation Benchmark & Live Model Performance Monitoring

---

## Testing & Evaluation

### Offline Backend Test Suite (Zero External API Calls)

```powershell
cd backend
python -m unittest discover -s tests -v
```

Covers normalization, duplicate active ingredient detection, evidence coverage, quote grounding, pairwise matrix ($n(n-1)/2$), explainability states, privacy-safe performance monitoring, parallel partial-failure isolation (timeouts, HTTP 429, malformed JSON), and FastAPI endpoint validation.

### Frontend Type Check, Lint & Production Build

```powershell
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

### Live Featherless Benchmark & 20-Case Evaluation

- **Model selection & concurrency check:** `cd backend && python test_models.py`
- **20-case benchmark suite (`backend/eval/cases.json`):** `cd backend && python eval/run.py`

Measured results on the 20-case software benchmark (`backend/eval/results.json`, 42/42 live Featherless API calls succeeded with 0 timeouts, 0 HTTP 429s, and 0 invalid JSON errors):

| Method | Exact Accuracy (All 20) | Severe-Interaction Recall | False-Alarm Rate (`none`) | Avg Latency |
|---|---:|---:|---:|---:|
| **3-Model Safety Consensus** | **45.0%** (64.3% on 14 evidence-backed) | **100.0%** (3/3) | 16.7% (1/6) | Parallel |
| `Qwen/Qwen3-4B-Instruct-2507` | 35.0% | 0.0% | 16.7% | 3.92s |
| `microsoft/Phi-3.5-mini-instruct` | 45.0% | 100.0% | 16.7% | 5.30s |
| `google/gemma-4-E4B-it` | 30.0% | 0.0% | 0.0% | 11.43s |

- **Unknown-result frequency:** `6/20` (30.0%) — pairs where openFDA had no matching label text were safely kept `unknown` rather than guessing.
- **Model disagreement frequency:** `5/14` evidence-backed pairs (35.7%), including all 3 severe warfarin interactions where safety-biased consensus caught the severe risk and flagged pharmacist review.
- *Note: This 20-case suite is a small software benchmark, not clinical validation.*

---

## Platforms & Planned Integrations

- **Featherless AI (Core Inference):** Powers parallel multi-model open-weight verification behind one OpenAI-compatible API.
- **Planned Additive Integrations (Post-MVP):** Adaption AI (evaluation & optimization on verified datasets), Gnani AI (voice accessibility, subject to verified API capabilities), Graphify (architecture & repository knowledge graph), and Fueler (project proof-of-work showcase).
