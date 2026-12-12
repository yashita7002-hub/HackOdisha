---
name: medicheck
description: Full project context for MediCheck, a cross-model verified medicine interaction checker built for HackOdisha 6.0 on the Featherless AI track (React frontend, Python FastAPI + LangGraph backend, 3 open-weight models voting through Featherless). Use this skill whenever the user works on this project in any way - writing or debugging frontend or backend code, the LangGraph pipeline, prompts, consensus logic, RxNorm or openFDA integration, the Indian brand map, the evaluation set, deployment, the demo, the pitch or the submission - even if they only say "the checker", "the hackathon project", "medicheck" or "the interaction app".
---

# MediCheck: Cross-Model Verified Medicine Interaction Checker

## 1. What this project is

**One-liner:** A medicine interaction checker you can trust, because it shows you when AI models disagree.

**Event:** HackOdisha 6.0 (11-13 Dec 2026). Build window is about 24 hours. The team is aiming for the overall win, not only the sponsor prize.

**Sponsor platforms:** Featherless AI (core inference provider). Planned additional integrations: Adaption AI, Gnani AI, Graphify, and Fueler (see Section 17).

**Team:** 5 members. Team chat is in Hinglish; code, comments, README and UI text are in English (Hindi/Odia output is a stretch feature only).

**Hard constraints from the team:**
- Must solve a real-life world problem using the sponsor product.
- No farming or agriculture ideas.
- Must be finishable and demoable by 5 people in about 24 hours. Protect the MVP before adding anything.

### Problem
People, especially older patients and families managing several prescriptions, take multiple medicines from different doctors plus over-the-counter drugs with nobody checking how they combine. In India, brand names (Dolo, Combiflam, Crocin, Ecosprin) add confusion. A single AI chatbot answer can be confidently wrong, which is dangerous in healthcare.

### Solution
The user enters medicines. The app normalizes names to generics, retrieves real drug-label evidence, asks 3 different open-weight models on Featherless AI to assess each pair, and combines their answers with a consensus layer. If the models agree, confidence is high. If they disagree, the app flags "Needs pharmacist review" instead of guessing. Everything is grounded in cited label text, and the app reports its own measured accuracy.

### What makes it win (keep these visible in every decision)
1. **Disagreement is a feature.** The "models disagree, ask a pharmacist" moment is the centerpiece of the demo.
2. **It measures itself.** An accuracy dashboard compares each single model against the consensus on a test set of known interactions.
3. **Grounded answers.** Models only reason over retrieved label text and must quote the sentence they relied on.
4. **Central sponsor use.** Featherless provides many open models behind one OpenAI-compatible API, which is exactly what cross-verification needs.
5. **Local angle.** Indian brand names are handled through a local brand-to-generic map.

## 2. Tech stack

| Layer | Choice |
|---|---|
| Frontend | React (Vite + TypeScript recommended; `create-next-app` was already run, so a Next.js project used purely as a React UI is acceptable. Do not use Next.js API routes). |
| Backend | Python 3.11+, FastAPI, Uvicorn |
| Orchestration | LangGraph (parallel fan-out to 3 model nodes, fan-in to consensus) |
| LLM access | Featherless AI, OpenAI-compatible API at `https://api.featherless.ai/v1`, called via `langchain-openai` `ChatOpenAI` with a custom `base_url` |
| Drug name normalization | Local `brands.json` first, then RxNorm (RxNav) `approximateTerm` |
| Evidence source | openFDA drug labels (`https://api.fda.gov/drug/label.json`), `drug_interactions` section |
| Baseline vote (differentiator) | DDInter dataset CSV as a non-AI vote |
| Hosting | Frontend on Vercel (root directory `frontend`), backend on Render or Railway |

Notes:
- The old RxNav drug interaction API was discontinued in 2024. Do not build on it.
- openFDA has few Indian brands. Always map brand to generic before querying.
- Use real Featherless model IDs, picked after testing which ones return clean JSON. Placeholders in code (`model-id-a`) must be replaced. Check the plan's concurrency limit early.

## 3. Repository layout (monorepo)

```
medicheck/
  frontend/                  # React app (Member 1)
    src/
      types.ts               # TypeScript mirror of the contract
      mock.ts                # mock response for UI work
      api.ts                 # fetch wrapper using VITE_API_URL
      components/            # MedicineInput, InteractionCard, ModelVotesPanel, Disclaimer
  backend/                   # FastAPI + LangGraph (Members 2, 3, 4)
    app/
      main.py                # FastAPI app, /api/check, /health, CORS
      schemas.py             # Pydantic models (the contract)
      graph.py               # LangGraph pipeline
      normalize.py           # brands.json + RxNorm
      evidence.py            # openFDA fetch + trimming + cache
      prompt.py              # prompt templates
      consensus.py           # voting, confidence, grounding check
      data/brands.json       # Indian brand -> generic map
      data/ddinter.csv       # baseline dataset (optional)
      cache/                 # cached evidence for demo medicines
    eval/
      cases.json             # 20-30 known interactions with expected severity
      run.py                 # accuracy script, calls the graph directly
    requirements.txt
    .env                     # FEATHERLESS_API_KEY (never commit)
  README.md
  .gitignore                 # .env, .venv/, __pycache__/, node_modules/
```

## 4. The data contract (single source of truth)

Pydantic in `backend/app/schemas.py`, mirrored by hand in `frontend/src/types.ts`. Change both together and tell the team.

```python
Severity = Literal["none", "minor", "moderate", "severe", "unknown"]

class CheckRequest(BaseModel):
    medicines: list[str]
    language: str = "en"

class ModelVote(BaseModel):
    model: str
    severity: Severity
    reasoning: str

class Interaction(BaseModel):
    pair: tuple[str, str]
    severity: Severity
    confidence: Literal["high", "medium", "low"]
    needsReview: bool
    explanation: str
    advice: str
    evidenceQuote: str
    modelVotes: list[ModelVote]

class CheckResponse(BaseModel):
    medicines: list[dict]          # [{"input": "Dolo", "generic": "paracetamol"}]
    interactions: list[Interaction]
```

Example response item:

```json
{
  "pair": ["warfarin", "aspirin"],
  "severity": "severe",
  "confidence": "medium",
  "needsReview": true,
  "explanation": "Both drugs affect bleeding risk, so using them together raises the chance of serious bleeding.",
  "advice": "Do not combine without a doctor's guidance. Consult a pharmacist.",
  "evidenceQuote": "Concomitant use may increase the risk of bleeding.",
  "modelVotes": [
    {"model": "model-a", "severity": "severe", "reasoning": "Label warns of bleeding risk."},
    {"model": "model-b", "severity": "severe", "reasoning": "Known major interaction."},
    {"model": "model-c", "severity": "moderate", "reasoning": "Depends on dose."}
  ]
}
```

## 5. Backend pipeline (LangGraph)

```
START -> normalize -> evidence -> [model_0 | model_1 | model_2] (parallel) -> consensus -> END
```

State:

```python
class State(TypedDict):
    medicines: list[str]
    generics: list[str]
    evidence: dict                      # {pair_key: trimmed label text}
    votes: Annotated[list[dict], operator.add]   # reducer merges parallel node outputs
    result: dict
```

Rules:
- Fan-out: `add_edge("evidence", f"model_{i}")` for each model; fan-in: `add_edge(f"model_{i}", "consensus")`. Use safe node names (`model_0`), not raw model IDs with slashes.
- Each model node handles **all pairs in one call** (batched) to keep latency and rate limits manageable. N medicines produce N(N-1)/2 pairs; cap at 6 medicines (15 pairs) in the demo.
- Featherless client: `ChatOpenAI(model=..., base_url="https://api.featherless.ai/v1", api_key=os.environ["FEATHERLESS_API_KEY"], timeout=20, max_retries=1)`.
- FastAPI endpoint is a plain `def` (sync) calling `graph.invoke(...)`, so it runs in a threadpool.
- CORS: `allow_origins=["*"]` during development; restrict to the Vercel URL after deployment.
- Endpoints: `POST /api/check`, `GET /health` (used to warm the free-tier server before the demo).

### normalize
1. Lowercase and trim the input.
2. Look up `data/brands.json` (brand to generic, including combinations like Combiflam = ibuprofen + paracetamol; return a list of generics).
3. If not found, call RxNorm `approximateTerm`, take the best candidate.
4. If still not found, optional model fallback ("what is the generic name of X?"); otherwise mark unknown and tell the user.
5. Return `[{"input": "Dolo", "generic": "paracetamol"}]`. Expand combination brands into their component generics when building pairs.

Starter brand map (extend to about 50): Dolo/Crocin/Calpol = paracetamol; Combiflam = ibuprofen + paracetamol; Ecosprin = aspirin; Brufen = ibuprofen; Voveran = diclofenac; Augmentin = amoxicillin + clavulanic acid; Azithral = azithromycin; Pan/Pantocid = pantoprazole; Glycomet = metformin; Telma = telmisartan; Atorva = atorvastatin; Warf = warfarin; Thyronorm = levothyroxine; Cetzine = cetirizine; Allegra = fexofenadine. Verify each entry before adding it to the file.

### evidence
1. For each generic, query openFDA label search by generic name and read the `drug_interactions` field.
2. For each pair, keep only paragraphs/sentences that mention the other drug. Check both drugs' labels.
3. Cap evidence length to control tokens and cost.
4. Cache results on disk or in memory; pre-cache all demo medicines so the demo never depends on live APIs.
5. If no evidence is found, record "no label evidence found". Models must then answer `unknown` and confidence drops.

### model node
Prompt rules (put in `prompt.py`):
- System: "You are a clinical pharmacology assistant. Use ONLY the evidence text provided. If the evidence does not cover the pair, answer unknown. Respond with JSON only, no prose, no code fences."
- Ask for, per pair: `severity` (none/minor/moderate/severe/unknown), `explanation` (plain language, 1-2 sentences), `advice`, `evidenceQuote` (an exact sentence copied from the evidence), `reasoning` (one sentence).
- Pass `language` so explanations can be returned in Hindi or Odia (stretch).
- Parse defensively: strip code fences, `json.loads`, retry once on failure, and fall back to `{"severity": "unknown"}` for that model rather than crashing the request.
- Use temperature 0 or very low for stability.

### consensus
```python
SCORE = {"none": 0, "minor": 1, "moderate": 2, "severe": 3}

def decide(votes):
    known = [v for v in votes if v["severity"] in SCORE]
    if len(known) < 2:                      # not enough signal
        return "unknown", "low", True
    sev = [v["severity"] for v in known]
    top = max(set(sev), key=sev.count)
    agree = sev.count(top)
    if agree == len(votes):                 # all models agree
        return top, "high", False
    if agree >= 2:                          # majority
        # if any model says severe, surface it and flag for review (safety bias)
        return (top if "severe" not in sev else "severe"), "medium", ("severe" in sev)
    return max(sev, key=lambda s: SCORE[s]), "low", True   # all differ: take the highest, flag
```

Principles:
- **Safety bias:** when unsure, report the higher severity and flag for review. Never downplay.
- **Grounding check:** verify each `evidenceQuote` appears in the evidence text (normalize whitespace and case). If the quote is missing, downgrade that vote's weight or confidence.
- **Optional 4th vote:** DDInter severity for the pair. If DDInter disagrees with a unanimous LLM result, drop confidence one level and flag.
- `needsReview = true` whenever confidence is low, any severe vote exists without unanimity, or evidence is missing.

## 6. Frontend

Screens and components:
- **Main page:** medicine input with autocomplete (debounced), chips showing normalization ("Crocin -> paracetamol"), a Check button, summary line ("4 medicines, 2 interactions found"), persistent disclaimer banner.
- **InteractionCard:** pair title, severity badge (red severe, amber moderate, green minor/none, grey unknown), confidence badge, plain-language explanation, advice, cited evidence quote, "Needs pharmacist review" flag when applicable.
- **ModelVotesPanel:** expandable section under each card listing each model's severity and reasoning side by side. This is the key demo moment.
- **Accuracy page:** table or chart of single-model accuracy vs consensus on the eval set (data from `eval/run.py` output JSON).
- **States:** loading per request, error state, empty state, unknown-drug message, 6-medicine cap message.
- **Mobile-first layout.** Judges and users will open it on a phone.
- Config: `VITE_API_URL` (or `NEXT_PUBLIC_API_URL` if Next.js). Develop against `mock.ts`, then switch to the live backend.

## 7. Evaluation (the credibility feature)

- `eval/cases.json`: 20-30 well-known interactions with expected severity (include a few "none" pairs so the system is tested for false alarms). Take expected values from authoritative sources, not from the models.
- `eval/run.py`: runs every case through the graph, records each model's vote and the consensus, and writes `eval/results.json` with accuracy per model and for the consensus (exact severity match, plus "severe detected" recall, which matters most for safety).
- The dashboard headline number: consensus accuracy vs best single model. Report honestly; if consensus is not better, report safety recall and false-alarm rate instead.

## 8. Features and priorities

**Must-have (MVP):** medicine input with autocomplete, normalization with Indian brands, openFDA evidence, 3-model parallel verification via Featherless, consensus and confidence, severity-ranked cards, disclaimer.

**Differentiators (post-MVP priority):** model disagreement view, accuracy dashboard, grounding check, DDInter fourth vote, duplicate active ingredient detection, evidence coverage indicator, pairwise interaction matrix, explainability dashboard, model performance monitoring.

**Stretch & planned sponsor integrations (pick incrementally, only after MVP works end-to-end):** Hindi/Odia output (cheapest, best impact), alcohol and food flags, prescription photo OCR, patient profile (age, pregnancy, kidney issues), shareable PDF report, voice accessibility (Gnani AI), model evaluation and optimization (Adaption AI).

## 9. Team roles

| Member | Owns | Key tasks |
|---|---|---|
| 1 Frontend | `frontend/` | UI, chips, cards, votes panel, loading/error states, mobile layout |
| 2 Backend + Featherless | `graph.py`, `main.py`, `schemas.py` | FastAPI app, LangGraph pipeline, Featherless client, parallel calls, timeouts, retries, JSON parsing, model selection, env and keys |
| 3 Data | `normalize.py`, `evidence.py`, `data/` | brands.json, RxNorm client, openFDA fetch and trimming, DDInter import, caching demo medicines |
| 4 Consensus + eval | `prompt.py`, `consensus.py`, `eval/` | prompt iteration, consensus and grounding logic, test set, eval script, accuracy dashboard data |
| 5 Product + pitch | repo, deploy, README, demo | GitHub setup, Vercel + Render deployment, QA, demo script and video, slides, submission text |

Working rules: one feature per branch (`frontend`, `backend`, `data`, `eval`, ...), small commits, merge to `main` by hour 16 at the latest, no risky pushes near the deadline, never commit `.env`.

## 10. Setup and run commands (Windows PowerShell)

Connect the repo (the remote was not set initially):
```powershell
git remote add origin https://github.com/<user>/medicheck.git
git branch -M main
git push -u origin main
```

Backend:
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install fastapi "uvicorn[standard]" langgraph langchain-openai httpx pydantic python-dotenv
pip freeze > requirements.txt
uvicorn app.main:app --reload --port 8000     # docs at http://localhost:8000/docs
```

`backend/.env`:
```
FEATHERLESS_API_KEY=...
```

Frontend:
```powershell
cd frontend
npm install
npm run dev
```
`frontend/.env`: `VITE_API_URL=http://localhost:8000`

Deployment:
- Frontend: Vercel, Root Directory `frontend`.
- Backend: Render or Railway, root `backend`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, env var `FEATHERLESS_API_KEY`. Free tiers cold-start, so hit `/health` before demoing.
- After deploy, restrict CORS to the Vercel URL.

## 11. Workflow status and timeline

### Current implementation workflow
- **Completed — Stage 1 (Environment & Git safety):** Root `.gitignore` protecting `.env`, `backend/.venv`, and `backend/requirements.txt` (`langgraph==1.2.0` pinned for Windows compatibility).
- **Completed — Stage 2 (Featherless model benchmarking):** Live benchmark (`backend/test_models.py`) verifying candidate availability, JSON validity, and 3-way concurrency; finalized three approved models (`Qwen/Qwen3-4B-Instruct-2507`, `microsoft/Phi-3.5-mini-instruct`, `google/gemma-4-E4B-it`).
- **Completed — Stage 3 (Backend core & LangGraph pipeline):** Implemented `backend/app/schemas.py`, `backend/app/graph.py` (parallel batched model nodes, defensive JSON parsing, error isolation, no-guessing unknown boundaries), and `backend/app/main.py` (`GET /health`, `POST /api/check`, CORS), verified with offline tests.
- **Pending — Module integration:** Merge Member 3 (`normalize.py`, `evidence.py`, `data/brands.json`, demo cache), Member 4 (`prompt.py`, `consensus.py`, `eval/`), and connect Member 1's `frontend/` to the backend API.
- **Pending — End-to-end testing & deployment:** Live end-to-end testing with real label evidence, edge-case QA, Vercel + Render/Railway deployment, and demo preparation.
- **Pending — Additional features & sponsor integrations:** Incrementally add post-MVP differentiators and planned platform integrations (Adaption AI, Gnani AI, Graphify, Fueler) only after the end-to-end MVP is verified.

### Original 24-hour timeline (historical reference)

| Hours | Goal |
|---|---|
| 0-1 | Roles, contract agreed, repo structure, API keys working |
| 1-3 | Repo pushed, Vercel and Render live with mock/hello endpoints, UI on mock data, brand map started |
| 3-10 | Core pieces built independently: openFDA fetch, Featherless parallel calls, consensus, UI cards |
| 10-14 | Integration end to end, fix JSON parsing, start eval script |
| 14-18 | Disagreement view, DDInter vote, accuracy dashboard, one stretch goal |
| 18-21 | Polish and edge cases (unknown drug, single medicine, 6+ medicines, timeouts), cache demo cases |
| 21-23 | Feature freeze, demo video, slides, submission |
| 23-24 | Submit, test the live link on a phone, no code changes |

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Models return invalid JSON | JSON-only prompt, strip fences, retry once, fall back to unknown |
| Rate limits or slow responses | Cache demo results, 15-20 s timeouts, batch pairs per model call, per-request loading state |
| Too many pairs | Cap at 6 medicines in the demo |
| Indian brands not recognized | Local brand map, then RxNorm, then optional model fallback |
| No label evidence for a pair | Show "no label evidence found", lower confidence, never let models guess freely |
| Hallucinated safety claims | Grounding quote check, evidence-only prompt, disclaimer |
| Consensus agrees but is wrong | DDInter baseline vote, honest eval reporting, mention in pitch |
| Live API failure on stage | Pre-cached demo cases and a recorded backup video |
| Scope creep | Protect the MVP; stretch features only after end-to-end works |
| Free-tier backend cold start | Hit `/health` before the demo |

## 13. Demo script (about 3 minutes)

1. Open with a patient story: an elderly patient is given 4 medicines by different doctors.
2. Type brand names (for example Dolo, Combiflam, Ecosprin, Warf) and show them normalized to generics.
3. Run the check and show the severity-ranked results.
4. Open a card where the models disagree and show the "Needs pharmacist review" flag (this must be a prepared, cached example).
5. Show the accuracy dashboard: single models vs consensus.
6. Close with impact and a clear disclaimer.

## 14. Submission checklist

- Live deployed link that works on mobile
- GitHub repo with clear README and setup steps
- Demo video of 2-3 minutes (also the backup if live APIs fail)
- Slides: problem, solution, architecture diagram, accuracy number, Featherless usage (3 open models for cross-verification)
- Disclaimer visible in the UI and in the pitch

## 15. Safety and product rules (apply to all code and copy)

- This is decision support, not medical advice. A persistent banner must say so, and severe results must prompt "consult a doctor or pharmacist".
- Never claim the tool replaces a pharmacist or doctor, and never claim it is 100% accurate.
- Never invent an interaction or hide one: unknown stays unknown, and uncertainty is shown, not smoothed over.
- Err toward higher severity and human review when evidence is thin or models disagree.
- Do not store users' medicine lists on the server beyond the request (no accounts, no logging of medicine names in production logs) unless the team explicitly decides otherwise.
- Pitch honestly: mention limits (label text coverage, models can agree and still be wrong) and how the grounding check and baseline vote address them.

## 16. How Claude should help on this project

- Respect the stack: React frontend, FastAPI + LangGraph backend, Featherless AI for all LLM calls. Do not suggest switching sponsors, frameworks or adding unrelated features.
- Always keep Pydantic schemas and `types.ts` in sync, and say so when a change touches the contract.
- Prefer small, working, testable increments over big rewrites; the clock is 24 hours.
- When writing prompts or consensus code, preserve the safety bias and the grounding check.
- When the user writes in Hinglish, reply in Hinglish; keep code, comments and docs in English.
- For any claim about Featherless, RxNorm, openFDA, DDInter, Adaption AI, Gnani AI, Graphify, or Fueler behavior (endpoints, limits, model IDs, or API capabilities), tell the user to verify against current docs if unsure rather than guessing.
- Prioritize in this order: working end-to-end MVP, disagreement view, accuracy dashboard, demo reliability, then incremental differentiators and stretch/sponsor integrations.
- Protect the working MVP and avoid scope creep: do not start additional features or secondary sponsor integrations until the core end-to-end flow is working and verified.
- Implement additional features incrementally in small, isolated, testable steps that preserve the existing architecture, Pydantic contract, and medical safety rules.

## 17. Additional Features and Sponsor Integrations

All additional integrations are strictly additive to the core MVP and must preserve existing medical safety rules (decision support only, unknown stays unknown, no fabricated clinical claims).

| Platform | Role | Planned Scope & Constraints |
|---|---|---|
| **Featherless AI** | Core multi-model inference | Primary OpenAI-compatible inference endpoint (`https://api.featherless.ai/v1`) running the 3 approved open-weight models in parallel (`Qwen/Qwen3-4B-Instruct-2507`, `microsoft/Phi-3.5-mini-instruct`, `google/gemma-4-E4B-it`). |
| **Adaption AI** | Model evaluation & optimization | Offline evaluation and optimization workflows using verified reference datasets (e.g., `eval/cases.json` sourced from authoritative clinical references) to measure and improve model/prompt quality. |
| **Gnani AI** | Voice accessibility | Voice input for entering medicine names and spoken summaries of interaction results, strictly subject to verified Gnani AI API capabilities, supported languages, and latency limits. |
| **Graphify** | Architecture & repo knowledge graph | Generates a project architecture and repository knowledge graph to visualize modules, dependencies, and pipeline flow for onboarding, documentation, and pitch slides. |
| **Fueler** | Portfolio & proof-of-work showcase | Showcases MediCheck's architecture, measured benchmark/evaluation results, demo, and team proof-of-work after MVP completion. |