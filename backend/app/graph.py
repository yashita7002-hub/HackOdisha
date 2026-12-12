"""
LangGraph multi-model verification pipeline for MediCheck (Member 2).

Pipeline topology (per `.claude/skills/medicheck/skill.md`):
    START -> normalize -> evidence -> [model_0 | model_1 | model_2] (parallel) -> consensus -> END

Approved Featherless AI models (verified in Stage 2 benchmark):
    - model_0: Qwen/Qwen3-4B-Instruct-2507
    - model_1: microsoft/Phi-3.5-mini-instruct
    - model_2: google/gemma-4-E4B-it

Ownership & integration boundaries:
    - Member 2 owns `graph.py`, `main.py`, and `schemas.py` (Featherless LLM
      configuration, parallel model nodes, defensive JSON parsing, error
      isolation, and graph wiring).
    - Member 3 owns `normalize.py` and `evidence.py`.
    - Member 4 owns `prompt.py` and `consensus.py`.
    When Member 3 or Member 4 modules are not yet present in `backend/app/`,
    this module uses strictly safe pass-through / unknown boundaries without
    inventing drug mappings, label evidence, clinical severities, or advice.
"""

from __future__ import annotations

import asyncio
import dataclasses
import importlib
import itertools
import json
import operator
import os
import re
import time
from pathlib import Path
from typing import Annotated, Any, Callable, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from app.duplicates import detect_duplicate_ingredients
from app.insights import (
    assess_evidence_coverage,
    build_explainability_items,
    build_pairwise_matrix,
    canonical_pair,
    summarize_evidence_coverage,
)
from app.monitoring import PerformanceMonitor
from app.schemas import CheckResponse, Interaction, MAX_MEDICINES, ModelVote, Severity

# Load backend/.env once at module import without printing or exposing values.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_BACKEND_DIR / ".env")

FEATHERLESS_BASE_URL = "https://api.featherless.ai/v1"
MODEL_TIMEOUT_SECONDS = 20
MODEL_MAX_RETRIES = 0
MODEL_MAX_ATTEMPTS = 3
RETRY_BASE_DELAY_SECONDS = 0.75
MODEL_TEMPERATURE = 0.0
MODEL_MAX_TOKENS = 2048

SELECTED_MODELS: tuple[str, ...] = (
    "Qwen/Qwen3-4B-Instruct-2507",
    "microsoft/Phi-3.5-mini-instruct",
    "google/gemma-4-E4B-it",
)

# Shared privacy-safe operational monitor (decoupled from clinical logic)
performance_monitor = PerformanceMonitor(known_models=SELECTED_MODELS)

VALID_SEVERITIES: set[str] = {"none", "minor", "moderate", "severe", "unknown"}
PAIR_KEY_SEPARATOR = "||"
NO_EVIDENCE_SENTINEL = "no label evidence found"

SAFE_DEFAULT_ADVICE = (
    "Consult a doctor or pharmacist and verify this medicine combination "
    "against a trusted drug-interaction reference."
)

EVIDENCE_ONLY_SYSTEM_PROMPT = (
    "You are a clinical pharmacology assistant. "
    "Use ONLY the retrieved drug-label evidence provided for each medicine pair. "
    "If the evidence does not clearly cover a pair or is insufficient, set "
    '"severity" to "unknown". Never guess or invent facts not present in the evidence. '
    "Do not instruct the user to start, stop, or alter medication doses; recommend "
    "consulting a doctor or pharmacist. "
    "Respond with ONLY a single valid JSON object—no prose and no Markdown code fences."
)


class State(TypedDict, total=False):
    """Shared LangGraph state matching `.claude/skills/medicheck/skill.md`."""

    medicines: list[str]
    language: str
    normalized_medicines: list[dict[str, Any]]
    generics: list[str]
    evidence: dict[str, str]  # {pair_key: trimmed label text}
    evidence_meta: dict[str, dict[str, Any]]  # {pair_key: audit/citation metadata}
    votes: Annotated[list[dict[str, Any]], operator.add]  # merges parallel model outputs
    result: dict[str, Any]


# ---------------------------------------------------------------------------
# Environment & Featherless client helpers
# ---------------------------------------------------------------------------


def get_featherless_api_key() -> str:
    """Read FEATHERLESS_API_KEY from environment (loaded from backend/.env)."""
    load_dotenv(dotenv_path=_BACKEND_DIR / ".env", override=False)
    api_key = os.getenv("FEATHERLESS_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "FEATHERLESS_API_KEY is not configured. Set it in backend/.env or environment."
        )
    return api_key


def sanitize_error_message(error: Exception) -> str:
    """Return a concise, credential-safe error description."""
    api_key = os.getenv("FEATHERLESS_API_KEY", "").strip()
    raw = f"{type(error).__name__}: {error}"
    if api_key:
        raw = raw.replace(api_key, "[REDACTED]")
    raw = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", raw)
    return raw[:240]


def classify_error_code(error: Exception) -> str:
    """Return a structured, privacy-safe error category for performance monitoring."""
    name = type(error).__name__.lower()
    text = str(error).lower()
    if "timeout" in name or "timed out" in text:
        return "timeout"
    if "ratelimit" in name or "429" in text or "at capacity" in text:
        return "rate_limit_429"
    if "permissiondenied" in name or "403" in text or "gated" in text:
        return "permission_403"
    if "authentication" in name or "401" in text or "api_key" in text:
        return "auth_error"
    return "api_error"


def classify_error(error: Exception) -> str:
    """Classify API/runtime errors into safe, actionable reason labels."""
    code = classify_error_code(error)
    if code == "timeout":
        return "Model request timed out after 20s."
    if code == "rate_limit_429":
        return "Model temporarily rate-limited or at capacity (HTTP 429)."
    if code == "permission_403":
        return "Model access denied (HTTP 403)."
    if code == "auth_error":
        return "Featherless authentication or API key configuration error."
    return f"Model request failed ({type(error).__name__})."


def build_featherless_client(model_id: str) -> ChatOpenAI:
    """Instantiate a LangChain ChatOpenAI client targeting Featherless AI."""
    return ChatOpenAI(
        model=model_id,
        base_url=FEATHERLESS_BASE_URL,
        api_key=get_featherless_api_key(),
        timeout=MODEL_TIMEOUT_SECONDS,
        max_retries=MODEL_MAX_RETRIES,
        temperature=MODEL_TEMPERATURE,
        max_tokens=MODEL_MAX_TOKENS,
    )


# ---------------------------------------------------------------------------
# Optional member-module discovery (Member 3 & Member 4 integration boundaries)
# ---------------------------------------------------------------------------


def _load_optional_module(module_name: str) -> Any | None:
    """Import an optional team module (e.g. app.normalize) if present."""
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name == module_name:
            return None
        raise


def get_integration_status() -> dict[str, bool]:
    """Report which team modules are available for the LangGraph pipeline."""
    return {
        "normalize": _load_optional_module("app.normalize") is not None,
        "evidence": _load_optional_module("app.evidence") is not None,
        "prompt": _load_optional_module("app.prompt") is not None,
        "consensus": _load_optional_module("app.consensus") is not None,
    }


# ---------------------------------------------------------------------------
# Pair key & evidence utilities
# ---------------------------------------------------------------------------


def make_pair_key(drug_a: str, drug_b: str) -> str:
    """Build a canonical pair key safe for multi-word or hyphenated drug names."""
    return f"{drug_a}{PAIR_KEY_SEPARATOR}{drug_b}"


def parse_pair_key(pair_key: str) -> tuple[str, str]:
    """Split a pair key back into a 2-tuple of drug names."""
    for sep in (PAIR_KEY_SEPARATOR, "|", "+"):
        if sep in pair_key:
            left, right = pair_key.split(sep, 1)
            return left.strip(), right.strip()
    return pair_key.strip(), ""


def has_usable_evidence(evidence_text: Any) -> bool:
    """Return True only when real label evidence text is present for a pair."""
    if not isinstance(evidence_text, str):
        return False
    cleaned = evidence_text.strip()
    if not cleaned:
        return False
    if cleaned.lower() == NO_EVIDENCE_SENTINEL:
        return False
    return True


def build_unique_pairs(generics: list[str]) -> list[tuple[str, str]]:
    """Build unique unordered medicine pairs capped at MAX_MEDICINES generics."""
    deduped: list[str] = []
    seen: set[str] = set()
    for item in generics:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)
    capped = deduped[:MAX_MEDICINES]
    return list(itertools.combinations(capped, 2))


# ---------------------------------------------------------------------------
# Prompting & defensive JSON parsing for batched model calls
# ---------------------------------------------------------------------------


def build_batched_messages(
    pairs_with_evidence: dict[str, str], language: str = "en"
) -> list[Any]:
    """
    Build one batched prompt covering all pairs that have retrieved evidence.

    Delegates to Member 4's `app.prompt` module if it exists and exposes
    `build_messages(evidence, language=...)`; otherwise uses the evidence-only
    JSON prompt defined by the project safety rules.
    """
    prompt_mod = _load_optional_module("app.prompt")
    if prompt_mod is not None and callable(getattr(prompt_mod, "build_messages", None)):
        return prompt_mod.build_messages(pairs_with_evidence, language=language)

    evidence_blocks: list[str] = []
    for pair_key, text in pairs_with_evidence.items():
        drug_a, drug_b = parse_pair_key(pair_key)
        evidence_blocks.append(
            f'Pair key: "{pair_key}" ({drug_a} + {drug_b})\n'
            f"Label evidence:\n{text.strip()}"
        )

    user_prompt = (
        f"Language for explanation and advice: {language}\n\n"
        "Assess ONLY the medicine pairs listed below using ONLY the provided label evidence.\n"
        "Return a single JSON object whose top-level keys are the exact pair keys below.\n"
        "For each pair key, return an object with these exact keys:\n"
        "{\n"
        '  "<pair_key>": {\n'
        '    "severity": "none" | "minor" | "moderate" | "severe" | "unknown",\n'
        '    "explanation": "<1-2 plain-language sentences grounded strictly in the evidence>",\n'
        '    "advice": "<general safety advice such as consulting a doctor or pharmacist>",\n'
        '    "evidenceQuote": "<exact sentence copied from the evidence, or empty string if unknown>",\n'
        '    "reasoning": "<one concise sentence explaining why this severity was chosen>"\n'
        "  }\n"
        "}\n\n"
        "Pairs and retrieved evidence:\n\n"
        + "\n\n---\n\n".join(evidence_blocks)
    )

    return [
        SystemMessage(content=EVIDENCE_ONLY_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]


def strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding or embedded Markdown code fences (```json ... ```) if present."""
    stripped = raw_text.strip()
    exact_pattern = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL | re.IGNORECASE)
    match = exact_pattern.match(stripped)
    if match:
        return match.group(1).strip()

    embedded_pattern = re.compile(r"```(?:json)?\s*\n?(.*?)\n?```", re.DOTALL | re.IGNORECASE)
    embedded_match = embedded_pattern.search(stripped)
    if embedded_match:
        return embedded_match.group(1).strip()

    return stripped


def _extract_json_object(text: str) -> Any:
    """Parse JSON directly, falling back to the outer {...} span if wrapped in prose."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _canonical_pair_tokens(pair_key: str) -> frozenset[str]:
    """Return an order- and case-insensitive pair token set for resilient key lookup."""
    left, right = parse_pair_key(pair_key)
    return frozenset(t.strip().lower() for t in (left, right) if t.strip())


def make_unknown_pair_vote(
    pair_key: str,
    reason: str,
    *,
    available: bool = True,
    error: str | None = None,
) -> dict[str, Any]:
    """Return a structured vote entry for a single pair (marking unavailable when failed)."""
    return {
        "pair": pair_key,
        "severity": "unknown",
        "reasoning": reason,
        "explanation": reason,
        "advice": SAFE_DEFAULT_ADVICE,
        "evidenceQuote": "",
        "available": available,
        "error": error,
    }


def _coerce_severity(value: Any) -> Severity:
    """Validate severity strictly against the agreed schema; invalid values stay unknown."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in VALID_SEVERITIES:
            return normalized  # type: ignore[return-value]
    return "unknown"


def parse_batched_model_response(
    raw_content: Any, expected_pair_keys: list[str]
) -> tuple[dict[str, dict[str, Any]], bool, str | None]:
    """
    Parse and validate a model's batched JSON response for all expected pair keys.

    Returns:
        (per_pair_votes, parsed_ok, error_note)
    """
    text = raw_content if isinstance(raw_content, str) else str(raw_content)
    cleaned = strip_markdown_fences(text)

    try:
        parsed = _extract_json_object(cleaned)
    except json.JSONDecodeError:
        fallback = {
            pk: make_unknown_pair_vote(
                pk,
                "Model returned invalid JSON; excluded from vote.",
                available=False,
                error="Invalid JSON from model",
            )
            for pk in expected_pair_keys
        }
        return fallback, False, "Invalid JSON from model."

    if not isinstance(parsed, dict):
        fallback = {
            pk: make_unknown_pair_vote(
                pk,
                "Model returned non-object JSON; excluded from vote.",
                available=False,
                error="Model response was not a JSON object",
            )
            for pk in expected_pair_keys
        }
        return fallback, False, "Model response was not a JSON object."

    # Support optional {"pairs": {...}} wrapper if a prompt module or model uses one
    container = parsed.get("pairs") if isinstance(parsed.get("pairs"), dict) else parsed

    # Build canonical lookup so reversed/spaced/capitalized pair keys still match safely
    canonical_lookup: dict[frozenset[str], dict[str, Any]] = {}
    for raw_key, raw_val in container.items():
        if isinstance(raw_key, str) and isinstance(raw_val, dict):
            tokens = _canonical_pair_tokens(raw_key)
            if len(tokens) == 2 and tokens not in canonical_lookup:
                canonical_lookup[tokens] = raw_val

    per_pair: dict[str, dict[str, Any]] = {}
    for pair_key in expected_pair_keys:
        entry = container.get(pair_key)
        if not isinstance(entry, dict):
            entry = canonical_lookup.get(_canonical_pair_tokens(pair_key))
        if not isinstance(entry, dict):
            per_pair[pair_key] = make_unknown_pair_vote(
                pair_key,
                "Model response omitted this pair; excluded from vote.",
                available=False,
                error="Omitted pair in model output",
            )
            continue

        severity = _coerce_severity(entry.get("severity"))
        raw_reasoning = entry.get("reasoning")
        reasoning = (
            raw_reasoning.strip()
            if isinstance(raw_reasoning, str) and raw_reasoning.strip()
            else (
                "Model returned an unrecognized severity value; treated as unknown."
                if severity == "unknown"
                else "No reasoning provided by model."
            )
        )
        raw_explanation = entry.get("explanation")
        explanation = (
            raw_explanation.strip()
            if isinstance(raw_explanation, str) and raw_explanation.strip()
            else reasoning
        )
        raw_advice = entry.get("advice")
        advice = (
            raw_advice.strip()
            if isinstance(raw_advice, str) and raw_advice.strip()
            else SAFE_DEFAULT_ADVICE
        )
        raw_quote = entry.get("evidenceQuote")
        evidence_quote = raw_quote.strip() if isinstance(raw_quote, str) else ""

        per_pair[pair_key] = {
            "pair": pair_key,
            "severity": severity,
            "reasoning": reasoning,
            "explanation": explanation,
            "advice": advice,
            "evidenceQuote": evidence_quote,
            "available": True,
            "error": None,
        }

    return per_pair, True, None


# ---------------------------------------------------------------------------
# LangGraph nodes
# ---------------------------------------------------------------------------


def normalize_node(state: State) -> dict[str, Any]:
    """
    Normalize input medicine names.

    Delegates to Member 3's `app.normalize` when available; otherwise performs
    trim/lowercase pass-through without fabricating brand-to-generic mappings.
    """
    raw_medicines = list(state.get("medicines") or [])
    normalize_mod = _load_optional_module("app.normalize")

    if normalize_mod is not None:
        fn = getattr(normalize_mod, "normalize_medicines", None) or getattr(
            normalize_mod, "normalize", None
        )
        if callable(fn):
            out = fn(raw_medicines)
            if isinstance(out, dict):
                return out
            if isinstance(out, list):
                generics: list[str] = []
                for item in out:
                    gen = item.get("generic") if isinstance(item, dict) else None
                    if isinstance(gen, list):
                        generics.extend(str(g).strip().lower() for g in gen if str(g).strip())
                    elif isinstance(gen, str) and gen.strip():
                        generics.append(gen.strip().lower())
                return {"normalized_medicines": out, "generics": generics}

    # Safe pass-through boundary when normalize.py is not yet present
    normalized_records: list[dict[str, str]] = []
    generics_pass: list[str] = []
    for raw in raw_medicines:
        cleaned = raw.strip().lower()
        if cleaned:
            normalized_records.append({"input": raw.strip(), "generic": cleaned})
            generics_pass.append(cleaned)

    return {
        "normalized_medicines": normalized_records,
        "generics": generics_pass,
    }


def evidence_node(state: State) -> dict[str, Any]:
    """
    Retrieve drug-label and structured DDI evidence for each medicine pair.

    Delegates to Member 3's `app.evidence` when available; otherwise populates
    pair keys with the missing-evidence sentinel so models never guess.
    """
    # Respect pre-supplied evidence (e.g. from unit tests or evaluation harness)
    if "evidence" in state and isinstance(state["evidence"], dict):
        return {
            "evidence": state["evidence"],
            "evidence_meta": state.get("evidence_meta") or {},
        }

    generics = list(state.get("generics") or [])
    evidence_mod = _load_optional_module("app.evidence")

    if evidence_mod is not None:
        bundle_fn = getattr(evidence_mod, "fetch_evidence_bundle", None)
        if callable(bundle_fn):
            bundle = bundle_fn(generics)
            if isinstance(bundle, dict):
                ev_map: dict[str, str] = {}
                ev_meta: dict[str, dict[str, Any]] = {}
                for pk, rec in bundle.items():
                    ev_map[pk] = rec.evidence_text
                    ev_meta[pk] = {
                        "has_interaction_evidence": rec.has_interaction_evidence,
                        "status_hint": rec.status_hint,
                        "label_retrieved_a": rec.label_retrieved_a,
                        "label_retrieved_b": rec.label_retrieved_b,
                        "fetch_ok_a": rec.fetch_ok_a,
                        "fetch_ok_b": rec.fetch_ok_b,
                        "matched_in_a": rec.matched_in_a,
                        "matched_in_b": rec.matched_in_b,
                        "structured_hits": [
                            dataclasses.asdict(h) for h in rec.structured_hits
                        ],
                        "citations": list(rec.citations),
                        "sections_searched": list(rec.sections_searched),
                        "terms_searched": list(rec.terms_searched),
                        "matched_terms": list(rec.matched_terms),
                        "unmatched_terms": list(rec.unmatched_terms),
                        "retrieval_failed_drugs": list(rec.retrieval_failed_drugs),
                    }
                return {"evidence": ev_map, "evidence_meta": ev_meta}

        fn = getattr(evidence_mod, "fetch_evidence", None) or getattr(
            evidence_mod, "get_evidence", None
        )
        if callable(fn):
            fetched = fn(generics)
            if isinstance(fetched, dict):
                return {"evidence": fetched, "evidence_meta": {}}

    # Safe boundary when evidence.py is not yet present: never invent evidence
    pairs = build_unique_pairs(generics)
    return {
        "evidence": {make_pair_key(a, b): NO_EVIDENCE_SENTINEL for a, b in pairs},
        "evidence_meta": {},
    }


def _build_model_vote_record(
    model_id: str,
    pair_votes: dict[str, dict[str, Any]],
    latency_s: float,
    status: str,
    error: str | None = None,
) -> dict[str, Any]:
    """Package one model node's batched output for LangGraph's votes reducer."""
    return {
        "model": model_id,
        "status": status,
        "latency_s": round(latency_s, 3),
        "error": error,
        "pairs": pair_votes,
    }


def _pair_has_interaction_evidence(
    pair_key: str,
    evidence_text: Any,
    evidence_meta: dict[str, dict[str, Any]],
) -> bool:
    """Return True only if retrieved evidence actually contains interaction text for this pair."""
    meta = evidence_meta.get(pair_key)
    if isinstance(meta, dict) and "has_interaction_evidence" in meta:
        return bool(meta["has_interaction_evidence"])
    if not has_usable_evidence(evidence_text):
        return False
    return "no interaction or warning mentioning" not in str(evidence_text).lower()


def _prepare_model_inputs(
    state: State,
) -> tuple[dict[str, str], dict[str, dict[str, Any]], str]:
    """
    Collect ONLY pairs that have retrieved interaction evidence for LLM summarization.
    Pairs with no retrieved interaction evidence are skipped completely (no LLM calls,
    no fabricated model votes).
    """
    evidence_map = state.get("evidence") or {}
    evidence_meta = state.get("evidence_meta") or {}
    language = state.get("language") or "en"

    pairs_with_evidence: dict[str, str] = {}
    for pair_key, evidence_text in evidence_map.items():
        if _pair_has_interaction_evidence(pair_key, evidence_text, evidence_meta):
            pairs_with_evidence[pair_key] = evidence_text

    return pairs_with_evidence, {}, language


def _is_retryable_model_error(exc: Exception) -> bool:
    """Retry transient 429 rate-limit, timeout, and API connection errors (not auth/403)."""
    return classify_error_code(exc) in ("rate_limit_429", "timeout", "api_error")


def _record_success_result(
    model_id: str,
    raw_content: Any,
    pair_keys: list[str],
    base_votes: dict[str, dict[str, Any]],
    latency_s: float,
    active_monitor: PerformanceMonitor,
) -> dict[str, Any]:
    parsed_votes, parsed_ok, parse_err = parse_batched_model_response(
        raw_content, pair_keys
    )
    status = "ok" if parsed_ok else "invalid_json"
    active_monitor.record_model_call(
        model_id=model_id, status=status, latency_s=latency_s
    )
    merged_votes = {**base_votes, **parsed_votes}
    record = _build_model_vote_record(
        model_id=model_id,
        pair_votes=merged_votes,
        latency_s=latency_s,
        status=status,
        error=parse_err,
    )
    return {"votes": [record]}


def _record_failure_result(
    model_id: str,
    exc: Exception,
    pair_keys: list[str],
    base_votes: dict[str, dict[str, Any]],
    latency_s: float,
    active_monitor: PerformanceMonitor,
) -> dict[str, Any]:
    err_code = classify_error_code(exc)
    reason = classify_error(exc)
    active_monitor.record_model_call(
        model_id=model_id,
        status="error",
        latency_s=latency_s,
        error_code=err_code,
    )
    failed_votes = {
        pk: make_unknown_pair_vote(pk, reason, available=False, error=reason)
        for pk in pair_keys
    }
    merged_votes = {**base_votes, **failed_votes}
    record = _build_model_vote_record(
        model_id=model_id,
        pair_votes=merged_votes,
        latency_s=latency_s,
        status="error",
        error=sanitize_error_message(exc),
    )
    return {"votes": [record]}


def make_model_node(
    model_id: str,
    llm_factory: Callable[[str], Any] = build_featherless_client,
    monitor: PerformanceMonitor | None = None,
    max_attempts: int = MODEL_MAX_ATTEMPTS,
    retry_base_delay: float = RETRY_BASE_DELAY_SECONDS,
) -> RunnableLambda:
    """
    Create a LangGraph model node supporting both sync (threadpool parallel) and
    async (asyncio parallel) batched calls to Featherless AI with exponential
    backoff retries (max 3 attempts) on transient failures/429s.
    """
    active_monitor = monitor if monitor is not None else performance_monitor
    attempts = max(1, int(max_attempts))

    def _run_sync(state: State) -> dict[str, Any]:
        pairs_with_evidence, base_votes, language = _prepare_model_inputs(state)
        if not pairs_with_evidence:
            active_monitor.record_model_call(
                model_id=model_id, status="skipped_no_evidence", latency_s=0.0
            )
            record = _build_model_vote_record(
                model_id=model_id,
                pair_votes=base_votes,
                latency_s=0.0,
                status="skipped_no_evidence",
            )
            return {"votes": [record]}

        pair_keys = list(pairs_with_evidence.keys())
        messages = build_batched_messages(pairs_with_evidence, language=language)
        t0 = time.perf_counter()
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                llm = llm_factory(model_id)
                response = llm.invoke(messages)
                latency_s = time.perf_counter() - t0
                return _record_success_result(
                    model_id,
                    getattr(response, "content", response),
                    pair_keys,
                    base_votes,
                    latency_s,
                    active_monitor,
                )
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < attempts and _is_retryable_model_error(exc):
                    delay = retry_base_delay * (2**attempt)
                    if delay > 0:
                        time.sleep(delay)
                    continue
                break

        latency_s = time.perf_counter() - t0
        assert last_exc is not None
        return _record_failure_result(
            model_id, last_exc, pair_keys, base_votes, latency_s, active_monitor
        )

    async def _run_async(state: State) -> dict[str, Any]:
        pairs_with_evidence, base_votes, language = _prepare_model_inputs(state)
        if not pairs_with_evidence:
            active_monitor.record_model_call(
                model_id=model_id, status="skipped_no_evidence", latency_s=0.0
            )
            record = _build_model_vote_record(
                model_id=model_id,
                pair_votes=base_votes,
                latency_s=0.0,
                status="skipped_no_evidence",
            )
            return {"votes": [record]}

        pair_keys = list(pairs_with_evidence.keys())
        messages = build_batched_messages(pairs_with_evidence, language=language)
        t0 = time.perf_counter()
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                llm = llm_factory(model_id)
                response = await llm.ainvoke(messages)
                latency_s = time.perf_counter() - t0
                return _record_success_result(
                    model_id,
                    getattr(response, "content", response),
                    pair_keys,
                    base_votes,
                    latency_s,
                    active_monitor,
                )
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < attempts and _is_retryable_model_error(exc):
                    delay = retry_base_delay * (2**attempt)
                    if delay > 0:
                        await asyncio.sleep(delay)
                    continue
                break

        latency_s = time.perf_counter() - t0
        assert last_exc is not None
        return _record_failure_result(
            model_id, last_exc, pair_keys, base_votes, latency_s, active_monitor
        )

    return RunnableLambda(func=_run_sync, afunc=_run_async)


def _enrich_response_with_stage5_features(
    base_result: dict[str, Any],
    state: State,
    monitor: PerformanceMonitor,
) -> dict[str, Any]:
    """
    Attach Stage 5 additive fields (duplicate ingredients, evidence coverage,
    pairwise matrix, explainability dashboard data) and record privacy-safe
    agreement telemetry without altering Member 4's consensus severities.
    """
    validated = CheckResponse.model_validate(base_result)
    normalized_medicines = list(state.get("normalized_medicines") or validated.medicines)
    generics = list(state.get("generics") or [])
    evidence_map: dict[str, str] = state.get("evidence") or {}
    evidence_meta: dict[str, dict[str, Any]] = state.get("evidence_meta") or {}

    evidence_by_pair: dict[tuple[str, str], str] = {}
    evidence_meta_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for pair_key, ev_text in evidence_map.items():
        left, right = parse_pair_key(pair_key)
        if left and right:
            pair_tup = canonical_pair(left, right)
            evidence_by_pair[pair_tup] = ev_text
            if pair_key in evidence_meta:
                evidence_meta_by_pair[pair_tup] = evidence_meta[pair_key]

    # Feature 1: Duplicate active ingredient detection (from verified normalization only)
    duplicate_warnings = detect_duplicate_ingredients(normalized_medicines)

    # Feature 2: Per-pair & overall evidence coverage indicators
    coverage_by_pair: dict[tuple[str, str], Any] = {}
    enriched_interactions: list[Interaction] = []
    for inter in validated.interactions:
        pair_tuple = canonical_pair(inter.pair[0], inter.pair[1])
        ev_text = evidence_by_pair.get(pair_tuple, "")
        pair_meta = evidence_meta_by_pair.get(pair_tuple)
        cov = assess_evidence_coverage(
            pair_tuple[0], pair_tuple[1], ev_text, pair_meta=pair_meta
        )
        coverage_by_pair[pair_tuple] = cov
        enriched_interactions.append(inter.model_copy(update={"evidenceCoverage": cov}))

    # Ensure every pair in evidence_map also has a coverage entry
    for pair_tuple, ev_text in evidence_by_pair.items():
        if pair_tuple not in coverage_by_pair:
            coverage_by_pair[pair_tuple] = assess_evidence_coverage(
                pair_tuple[0],
                pair_tuple[1],
                ev_text,
                pair_meta=evidence_meta_by_pair.get(pair_tuple),
            )

    coverage_summary = summarize_evidence_coverage(list(coverage_by_pair.values()))

    # Feature 3: Complete canonical pairwise interaction matrix (n*(n-1)/2)
    pairwise_matrix = build_pairwise_matrix(
        generics=generics,
        interactions=enriched_interactions,
        evidence_map=evidence_map,
        coverage_by_pair=coverage_by_pair,
    )

    # Feature 4: Explainability dashboard records
    explainability_items = build_explainability_items(
        interactions=enriched_interactions,
        evidence_by_pair=evidence_by_pair,
        coverage_by_pair=coverage_by_pair,
        evidence_meta_by_pair=evidence_meta_by_pair,
    )

    # Feature 5: Privacy-safe agreement telemetry (no medicine names recorded)
    for item in explainability_items:
        if item.modelVotes:
            monitor.record_pair_agreement(
                agreement_status=item.agreementStatus,
                has_evidence=(item.evidenceCoverage.status != "unavailable"),
            )

    enriched = CheckResponse(
        medicines=validated.medicines,
        interactions=enriched_interactions,
        duplicateIngredients=duplicate_warnings,
        evidenceCoverageSummary=coverage_summary,
        pairwiseMatrix=pairwise_matrix,
        explainability=explainability_items,
    )
    return enriched.model_dump()


def make_consensus_node(
    monitor: PerformanceMonitor | None = None,
) -> Callable[[State], dict[str, Any]]:
    """Create the LangGraph consensus node with Stage 5 additive enrichments."""
    active_monitor = monitor if monitor is not None else performance_monitor

    def _run_consensus(state: State) -> dict[str, Any]:
        base_out = consensus_node(state)
        enriched = _enrich_response_with_stage5_features(
            base_out["result"], state, active_monitor
        )
        return {"result": enriched}

    return _run_consensus


def consensus_node(state: State) -> dict[str, Any]:
    """
    Combine model votes into the agreed CheckResponse payload.

    Delegates to Member 4's `app.consensus` module when available. When
    `consensus.py` is not yet present, returns every model's collected votes
    under a safe `unknown` / `low` / `needsReview=True` boundary without
    inventing a consolidated severity, evidence quote, or clinical claim.
    """
    consensus_mod = _load_optional_module("app.consensus")
    if consensus_mod is not None:
        fn = getattr(consensus_mod, "build_consensus", None) or getattr(
            consensus_mod, "run_consensus", None
        )
        if callable(fn):
            # Pass votes sorted deterministically by SELECTED_MODELS order
            model_order = {model_id: idx for idx, model_id in enumerate(SELECTED_MODELS)}
            ordered_votes = sorted(
                list(state.get("votes") or []),
                key=lambda rec: model_order.get(rec.get("model", ""), 999),
            )
            ordered_state = {**state, "votes": ordered_votes}
            out = fn(ordered_state)
            if isinstance(out, dict) and "result" in out:
                return out
            if isinstance(out, dict):
                return {"result": out}

    normalized_medicines = list(state.get("normalized_medicines") or [])
    evidence_map = state.get("evidence") or {}
    vote_records = list(state.get("votes") or [])

    # Sort votes deterministically by SELECTED_MODELS order
    model_order = {model_id: idx for idx, model_id in enumerate(SELECTED_MODELS)}
    vote_records.sort(key=lambda rec: model_order.get(rec.get("model", ""), 999))

    interactions: list[Interaction] = []
    for pair_key, evidence_text in evidence_map.items():
        drug_a, drug_b = parse_pair_key(pair_key)
        model_votes: list[ModelVote] = []
        for rec in vote_records:
            model_name = str(rec.get("model", "unknown-model"))
            pair_entry = (rec.get("pairs") or {}).get(pair_key)
            if isinstance(pair_entry, dict):
                vote_severity = _coerce_severity(pair_entry.get("severity"))
                vote_reasoning = str(
                    pair_entry.get("reasoning") or "No reasoning returned by model."
                )
            else:
                vote_severity = "unknown"
                vote_reasoning = "Model did not return a vote for this pair."
            model_votes.append(
                ModelVote(
                    model=model_name,
                    severity=vote_severity,
                    reasoning=vote_reasoning,
                )
            )

        if not has_usable_evidence(evidence_text):
            explanation = (
                "No drug-label evidence was available for this pair (evidence module "
                "pending or no matching label text), so the interaction remains unknown."
            )
        else:
            explanation = (
                "Individual model votes were collected, but the consensus verification "
                "module (consensus.py) is not yet integrated; consolidated severity "
                "remains unknown pending pharmacist or consensus review."
            )

        interactions.append(
            Interaction(
                pair=(drug_a, drug_b),
                severity="unknown",
                confidence="low",
                needsReview=True,
                explanation=explanation,
                advice=SAFE_DEFAULT_ADVICE,
                evidenceQuote="",
                modelVotes=model_votes,
            )
        )

    response = CheckResponse(
        medicines=normalized_medicines,
        interactions=interactions,
    )
    return {"result": response.model_dump()}


# ---------------------------------------------------------------------------
# Graph builder & compiled default graph
# ---------------------------------------------------------------------------


def build_graph(
    models: tuple[str, ...] = SELECTED_MODELS,
    llm_factory: Callable[[str], Any] = build_featherless_client,
    monitor: PerformanceMonitor | None = None,
    max_attempts: int = MODEL_MAX_ATTEMPTS,
    retry_base_delay: float = RETRY_BASE_DELAY_SECONDS,
):
    """Build and compile the MediCheck LangGraph pipeline."""
    active_monitor = monitor if monitor is not None else performance_monitor
    builder = StateGraph(State)
    builder.add_node("normalize", normalize_node)
    builder.add_node("evidence", evidence_node)
    builder.add_node("consensus", make_consensus_node(monitor=active_monitor))

    builder.add_edge(START, "normalize")
    builder.add_edge("normalize", "evidence")

    # Fan-out to parallel model nodes (safe node names model_0, model_1, model_2)
    # and fan-in to consensus.
    for index, model_id in enumerate(models):
        node_name = f"model_{index}"
        builder.add_node(
            node_name,
            make_model_node(
                model_id,
                llm_factory=llm_factory,
                monitor=active_monitor,
                max_attempts=max_attempts,
                retry_base_delay=retry_base_delay,
            ),
        )
        builder.add_edge("evidence", node_name)
        builder.add_edge(node_name, "consensus")

    builder.add_edge("consensus", END)
    return builder.compile()


graph = build_graph()
