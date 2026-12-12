# MediCheck

Cross-model verified medicine interaction checker grounded in FDA drug labels. Built with Next.js, FastAPI, LangGraph, and Featherless AI.

> **Disclaimer:** MediCheck is an informational decision-support tool grounded in FDA drug labels and is not a substitute for professional medical advice, diagnosis, or treatment. Always consult a qualified doctor or pharmacist.

## Architecture

```
START -> normalize -> evidence -> [model_0 | model_1 | model_2] (parallel) -> consensus -> END
```

1. **Normalize (`backend/app/normalize.py`)**: Resolves Indian brand names (e.g., `Dolo`, `Combiflam`, `Ecosprin`, `Warf`) via `app/data/brands.json`, falling back to the NLM RxNorm `approximateTerm` API. Combination brands expand into their constituent generics.
2. **Evidence (`backend/app/evidence.py`)**: Retrieves `drug_interactions`, `warnings`, and `boxed_warning` sections from openFDA for each normalized generic pair, extracts relevant sentences with surrounding context, caps length, and caches results under `app/cache/`.
3. **Parallel Multi-Model Verification (`backend/app/graph.py`, `backend/app/prompt.py`)**: Sends the retrieved label evidence to 3 independent open-weight models via Featherless AI (`Qwen/Qwen3-4B-Instruct-2507`, `microsoft/Phi-3.5-mini-instruct`, `google/gemma-4-E4B-it`) strictly instructing JSON-only, evidence-grounded answers.
4. **Consensus & Grounding (`backend/app/consensus.py`)**:
   - All 3 agree -> `high` confidence
   - 2 of 3 agree -> `medium` confidence (with safety bias toward higher severity)
   - All 3 differ -> `low` confidence + `needsReview: true` + highest severity
   - Verifies that `evidenceQuote` appears verbatim in the retrieved label text.

## Setup & Running Locally

### 1. Backend (`backend/`)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

Create `backend/.env` with your Featherless API key:

```env
FEATHERLESS_API_KEY=your_featherless_api_key_here
ALLOWED_ORIGINS=http://localhost:3000
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --port 8000
```

Verify health: `GET http://localhost:8000/health`

### 2. Frontend (`frontend/`)

```bash
cd frontend
npm install
```

Create `frontend/.env.local` to connect to the live backend:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_USE_MOCK=false
```

Start the Next.js dev server:

```bash
npm run dev
```

Open `http://localhost:3000` (and `http://localhost:3000/accuracy` for model evaluation metrics).

### 3. Evaluation (`backend/eval/`)

Run the 20-case benchmark suite in `backend/eval/cases.json`:

```bash
cd backend
python eval/run.py
```

This writes detailed results to `backend/eval/results.json` and updates `frontend/public/results.json` for the `/accuracy` view.
