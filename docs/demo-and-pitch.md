# MediCheck — Demo Story & Pitch Slide Outline

## Demo Story (Elderly Patient on 4 Medicines)

**Persona:** Ramesh, 68, managing atrial fibrillation, mild knee pain, acidity, and cholesterol. He brings his daily pill strip to his family member / pharmacist:
1. **Warf** (`warfarin`) — blood thinner
2. **Ecosprin** (`aspirin`) — low-dose antiplatelet
3. **Pan 40** (`pantoprazole`) — acidity / gastroprotection
4. **Atorva** (`atorvastatin`) — cholesterol

**Live Demo Flow:**
1. Type `Warf`, `Ecosprin`, `Pan 40`, `Atorva` into the **MedicineInput** chips and click **Check Interactions**.
2. **Normalized Strip** shows the brand-to-generic resolution (`Warf -> warfarin`, `Ecosprin -> aspirin`, `Pan 40 -> pantoprazole`, `Atorva -> atorvastatin`).
3. **Top Card (`warfarin + aspirin`)** surfaces as **Severe** with **High Confidence**, an FDA-label **Evidence Quote**, and plain-language advice.
4. Expand **ModelVotesPanel** to show all 3 independent models (`Qwen3-4B`, `Phi-3.5-mini`, `Gemma-4-E4B`) voting side-by-side.
5. Point out the **"Needs pharmacist review"** banner and always-visible clinical disclaimer, plus a **minor/none** pair (`pantoprazole + atorvastatin`) to show low false-alarm behavior.
6. Switch to `/accuracy` to show consensus accuracy vs. individual models on the 20-pair benchmark.

---

## Pitch Slide Outline

1. **Title & Hook:** MediCheck — Cross-model verified drug interaction checker for Indian brand names.
2. **Problem:** Patients take multiple prescriptions by brand name (e.g., *Warf*, *Ecosprin*, *Combiflam*). Single-LLM wrappers hallucinate interactions or miss combination ingredients.
3. **Solution:** Ground every check in **official FDA drug labels** and verify with **3 independent open-weight LLMs in parallel** using a safety-biased consensus layer.
4. **How It Works (Architecture):** Brand Normalization (local Indian brands + RxNorm) → openFDA Label Retrieval → 3 Parallel Featherless Models → Consensus & Verbatim Quote Grounding.
5. **Live Demo:** 4-medicine elderly patient scenario + expandable 3-model vote breakdown.
6. **Evaluation Results:** 20-pair benchmark comparing consensus vs. single-model accuracy, severe-interaction recall, and false-alarm rate.
7. **Safety & Guardrails:** Evidence-only prompting, verbatim quote verification, safety-bias escalation on disagreement, and mandatory pharmacist-review flags.
8. **Future Scope:** Regional language explanations (`hi`, `or`), DDInter severity cross-check, and prescription OCR.
