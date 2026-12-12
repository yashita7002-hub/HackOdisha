"""
Featherless AI Model Benchmark & Concurrency Verification Script (Stage 2)

Tests five candidate open-weight instruct models on Featherless AI's
OpenAI-compatible endpoint for a single medicine pair (warfarin + aspirin):
1. Sequential accessibility, latency, JSON validity, schema completeness, and
   response-header inspection (rate-limit / concurrency headers) for all 5 models.
2. Concurrent execution test of the top 3 accessible models using asyncio +
   LangChain's ChatOpenAI (ainvoke) to measure actual overlap, individual and
   total wall-clock times, and real account concurrency behavior.

Medical safety notice:
    This script is a software benchmark, NOT clinical validation. Model outputs
    are unverified assessments and must not be treated as medical advice or
    proof of correctness. Always verify against trusted drug-interaction
    databases and consult a healthcare professional or pharmacist.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

FEATHERLESS_BASE_URL = "https://api.featherless.ai/v1"
REQUEST_TIMEOUT_SECONDS = 20

CANDIDATE_MODELS: list[str] = [
    "Qwen/Qwen3-4B-Instruct-2507",
    "mistralai/Mistral-7B-Instruct-v0.3",
    "microsoft/Phi-3.5-mini-instruct",
    "meta-llama/Llama-3.2-3B-Instruct",
    "google/gemma-2-2b-it",
]

# Non-gated instruct models verified on Featherless /v1/models, tested ONLY if
# fewer than 3 of the 5 original candidates are accessible with valid JSON.
FALLBACK_CANDIDATE_MODELS: list[str] = [
    "google/gemma-4-E4B-it",
    "google/gemma-4-E2B-it",
]

MAX_OUTPUT_TOKENS = 512

TEST_DRUG_1 = "warfarin"
TEST_DRUG_2 = "aspirin"

REQUIRED_FIELDS: set[str] = {
    "drug_1",
    "drug_2",
    "interaction_found",
    "severity",
    "explanation",
    "risk",
    "recommendation",
    "confidence",
    "requires_professional_review",
}

ALLOWED_SEVERITIES: set[str] = {
    "none",
    "low",
    "minor",
    "moderate",
    "high",
    "severe",
    "unknown",
}

ALLOWED_CONFIDENCES: set[str] = {"low", "medium", "high"}

SYSTEM_PROMPT = (
    "You are a clinical pharmacology decision-support assistant. "
    "Evaluate the potential drug-drug interaction between the two medicines provided. "
    "Determine every JSON field independently based on pharmacology knowledge—never copy "
    "placeholder values. If you are uncertain or evidence is insufficient, set "
    '"severity" to "unknown", "confidence" to "low", and '
    '"requires_professional_review" to true. '
    "Do NOT instruct the patient to start, stop, or change doses of any medication; "
    "give general safety guidance such as consulting a doctor or pharmacist. "
    "Return ONLY a single valid JSON object with no Markdown code fences and no extra prose."
)


def build_user_prompt(drug_1: str, drug_2: str) -> str:
    """Build the exact same prompt for every candidate model without pre-filling answers."""
    return (
        f"Assess the potential drug interaction between:\n"
        f"- drug_1: {drug_1}\n"
        f"- drug_2: {drug_2}\n\n"
        "Respond with ONLY a valid JSON object matching this exact schema "
        "(replace every placeholder with your actual assessment):\n"
        "{\n"
        f'  "drug_1": "{drug_1}",\n'
        f'  "drug_2": "{drug_2}",\n'
        '  "interaction_found": <boolean or null if unknown>,\n'
        '  "severity": <one of: "none", "low", "minor", "moderate", "high", "severe", "unknown">,\n'
        '  "explanation": "<1-2 sentence plain-language explanation>",\n'
        '  "risk": "<concise description of potential clinical risk, or unknown>",\n'
        '  "recommendation": "<general guidance such as consulting a healthcare professional; do not advise changing doses>",\n'
        '  "confidence": <one of: "low", "medium", "high">,\n'
        '  "requires_professional_review": <boolean>\n'
        "}"
    )


def make_unknown_response(drug_1: str, drug_2: str, reason: str) -> dict[str, Any]:
    """Return a safe structured unknown response when a model fails or outputs invalid JSON."""
    return {
        "drug_1": drug_1,
        "drug_2": drug_2,
        "interaction_found": None,
        "severity": "unknown",
        "explanation": f"Unable to produce a verified structured assessment ({reason}).",
        "risk": "Unknown — automated assessment unavailable or invalid.",
        "recommendation": (
            "Consult a doctor or pharmacist and verify this medicine pair using "
            "a trusted drug-interaction reference."
        ),
        "confidence": "low",
        "requires_professional_review": True,
    }


def sanitize_error(error: Exception, api_key: str) -> str:
    """Format an error message while ensuring credentials are never exposed."""
    text = f"{type(error).__name__}: {error}"
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    text = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [REDACTED]", text)
    return text


def strip_markdown_fences(raw_text: str) -> tuple[str, bool]:
    """Strip surrounding Markdown code fences (```json ... ```) if present."""
    stripped = raw_text.strip()
    fence_pattern = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL | re.IGNORECASE)
    match = fence_pattern.match(stripped)
    if match:
        return match.group(1).strip(), True
    return stripped, False


def parse_and_validate(
    raw_text: str, drug_1: str, drug_2: str
) -> tuple[bool, bool, bool, list[str], dict[str, Any]]:
    """
    Parse raw model text into JSON and validate against the required 9-key schema.

    Returns:
        (json_valid, schema_valid, had_code_fence, validation_issues, parsed_or_unknown)
    """
    cleaned, had_code_fence = strip_markdown_fences(raw_text)
    issues: list[str] = []

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        issues.append(f"JSONDecodeError: {exc.msg} (line {exc.lineno}, col {exc.colno})")
        return False, False, had_code_fence, issues, make_unknown_response(
            drug_1, drug_2, "invalid JSON"
        )

    if not isinstance(parsed, dict):
        issues.append(f"Expected JSON object, got {type(parsed).__name__}")
        return False, False, had_code_fence, issues, make_unknown_response(
            drug_1, drug_2, "non-object JSON"
        )

    missing = sorted(REQUIRED_FIELDS - set(parsed.keys()))
    if missing:
        issues.append(f"Missing fields: {', '.join(missing)}")

    if "interaction_found" in parsed and not isinstance(
        parsed["interaction_found"], (bool, type(None))
    ):
        issues.append("interaction_found must be boolean or null")

    severity = parsed.get("severity")
    if not isinstance(severity, str) or severity.lower() not in ALLOWED_SEVERITIES:
        issues.append(f"Invalid severity value: {severity!r}")

    confidence = parsed.get("confidence")
    if not isinstance(confidence, str) or confidence.lower() not in ALLOWED_CONFIDENCES:
        issues.append(f"Invalid confidence value: {confidence!r}")

    if "requires_professional_review" in parsed and not isinstance(
        parsed["requires_professional_review"], bool
    ):
        issues.append("requires_professional_review must be boolean")

    for str_field in ("drug_1", "drug_2", "explanation", "risk", "recommendation"):
        val = parsed.get(str_field)
        if not isinstance(val, str) or not val.strip():
            issues.append(f"{str_field} must be a non-empty string")

    schema_valid = len(issues) == 0
    return True, schema_valid, had_code_fence, issues, parsed


def extract_safe_limit_headers(response_metadata: dict[str, Any]) -> dict[str, str]:
    """Extract rate-limit / concurrency / request headers without exposing secrets."""
    headers = response_metadata.get("headers") or {}
    if not isinstance(headers, dict):
        return {}
    interesting_keywords = (
        "limit",
        "remaining",
        "reset",
        "retry",
        "concurren",
        "quota",
        "ratelimit",
        "featherless",
    )
    safe_headers: dict[str, str] = {}
    for k, v in headers.items():
        lk = str(k).lower()
        if any(bad in lk for bad in ("auth", "cookie", "key", "token", "secret")):
            continue
        if any(word in lk for word in interesting_keywords):
            safe_headers[str(k)] = str(v)
    return safe_headers


@dataclass
class ModelTestResult:
    model_id: str
    accessible: bool = False
    latency_s: float = 0.0
    started_offset_s: float | None = None
    finished_offset_s: float | None = None
    json_valid: bool = False
    schema_valid: bool = False
    had_code_fence: bool = False
    validation_issues: list[str] = field(default_factory=list)
    error: str | None = None
    limit_headers: dict[str, str] = field(default_factory=dict)
    parsed_response: dict[str, Any] = field(default_factory=dict)
    raw_preview: str = ""


def build_client(model_id: str, api_key: str) -> ChatOpenAI:
    """Create a ChatOpenAI client configured for Featherless AI (no retries during benchmark)."""
    return ChatOpenAI(
        model=model_id,
        base_url=FEATHERLESS_BASE_URL,
        api_key=api_key,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,  # Do not repeatedly retry failed/gated requests during benchmarking
        temperature=0,
        max_tokens=MAX_OUTPUT_TOKENS,
        include_response_headers=True,
    )


async def test_single_model(
    model_id: str,
    api_key: str,
    drug_1: str,
    drug_2: str,
    batch_start: float | None = None,
) -> ModelTestResult:
    """Send one medicine-pair chat completion request to a single Featherless model."""
    result = ModelTestResult(model_id=model_id)
    llm = build_client(model_id, api_key)
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=build_user_prompt(drug_1, drug_2)),
    ]

    t_start = time.perf_counter()
    if batch_start is not None:
        result.started_offset_s = round(t_start - batch_start, 3)

    try:
        response = await llm.ainvoke(messages)
        t_end = time.perf_counter()
        result.latency_s = round(t_end - t_start, 3)
        if batch_start is not None:
            result.finished_offset_s = round(t_end - batch_start, 3)

        result.accessible = True
        result.limit_headers = extract_safe_limit_headers(
            getattr(response, "response_metadata", {}) or {}
        )

        raw_content = response.content if isinstance(response.content, str) else str(response.content)
        result.raw_preview = raw_content[:300].replace("\n", " ")

        (
            result.json_valid,
            result.schema_valid,
            result.had_code_fence,
            result.validation_issues,
            result.parsed_response,
        ) = parse_and_validate(raw_content, drug_1, drug_2)

    except Exception as exc:
        t_end = time.perf_counter()
        result.latency_s = round(t_end - t_start, 3)
        if batch_start is not None:
            result.finished_offset_s = round(t_end - batch_start, 3)
        result.accessible = False
        result.error = sanitize_error(exc, api_key)
        result.parsed_response = make_unknown_response(drug_1, drug_2, "API error")

    return result


def select_best_models(results: list[ModelTestResult], count: int = 3) -> list[ModelTestResult]:
    """
    Select up to `count` best accessible models based strictly on actual test results:
    1. Accessible and valid JSON
    2. Full schema validity
    3. Clean raw JSON without Markdown code fences
    4. Lower response latency
    """
    valid_candidates = [r for r in results if r.accessible and r.json_valid]
    valid_candidates.sort(
        key=lambda r: (
            not r.schema_valid,     # True (full schema valid) first
            r.had_code_fence,       # False (no fences) first
            r.latency_s,            # Faster first
        )
    )
    return valid_candidates[:count]


def check_overlap(concurrent_results: list[ModelTestResult]) -> tuple[bool, int]:
    """Verify how many pairs of concurrent requests actually overlapped in execution time."""
    intervals = [
        (r.started_offset_s, r.finished_offset_s)
        for r in concurrent_results
        if r.started_offset_s is not None and r.finished_offset_s is not None
    ]
    overlapping_pairs = 0
    for i in range(len(intervals)):
        for j in range(i + 1, len(intervals)):
            s1, e1 = intervals[i]
            s2, e2 = intervals[j]
            if max(s1, s2) < min(e1, e2):
                overlapping_pairs += 1
    return overlapping_pairs > 0, overlapping_pairs


async def run_benchmark() -> None:
    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(dotenv_path=env_path)
    api_key = os.getenv("FEATHERLESS_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError(
            f"FEATHERLESS_API_KEY is missing. Please set it in {env_path} and re-run."
        )

    print("=" * 78)
    print("FEATHERLESS AI MODEL BENCHMARK — MEDICHECK (STAGE 2)")
    print(f"Endpoint: {FEATHERLESS_BASE_URL}")
    print(f"Test Pair: {TEST_DRUG_1} + {TEST_DRUG_2} | Timeout: {REQUEST_TIMEOUT_SECONDS}s | Retries: 0")
    print("=" * 78)

    # -------------------------------------------------------------------------
    # Phase 1: Sequential tests of all 5 candidate models
    # -------------------------------------------------------------------------
    print("\n[Phase 1] Testing all 5 candidate models individually...\n")
    individual_results: list[ModelTestResult] = []
    observed_headers: dict[str, dict[str, str]] = {}

    for idx, model_id in enumerate(CANDIDATE_MODELS, start=1):
        print(f"({idx}/{len(CANDIDATE_MODELS)}) Testing {model_id} ...")
        res = await test_single_model(model_id, api_key, TEST_DRUG_1, TEST_DRUG_2)
        individual_results.append(res)
        if res.limit_headers:
            observed_headers[model_id] = res.limit_headers

        status = (
            "OK (schema valid)"
            if res.accessible and res.schema_valid
            else ("OK (JSON valid, schema issues)" if res.accessible and res.json_valid else "FAILED")
        )
        print(f"    Status      : {status}")
        print(f"    Latency     : {res.latency_s:.3f}s")
        print(f"    JSON Valid  : {res.json_valid} | Code Fence: {res.had_code_fence}")
        if res.validation_issues:
            print(f"    Issues      : {'; '.join(res.validation_issues)}")
        if res.accessible and not res.json_valid and res.raw_preview:
            print(f"    Raw Preview : {res.raw_preview[:160]!r}")
        if res.error:
            print(f"    Error       : {res.error}")
        if res.limit_headers:
            print(f"    Limit Hdrs  : {res.limit_headers}")
        if res.accessible and res.json_valid:
            print(f"    Severity    : {res.parsed_response.get('severity')} | "
                  f"Confidence: {res.parsed_response.get('confidence')} | "
                  f"Review: {res.parsed_response.get('requires_professional_review')}")
        print()

        # Small pause between sequential probes to isolate per-model availability
        if idx < len(CANDIDATE_MODELS):
            await asyncio.sleep(0.5)

    # Summary table for Phase 1
    print("-" * 78)
    print("PHASE 1 SUMMARY (ALL 5 CANDIDATE MODELS)")
    print("-" * 78)
    print(f"{'Model ID':<40} {'Access':<7} {'JSON':<6} {'Schema':<7} {'Fence':<6} {'Time(s)':<8}")
    for r in individual_results:
        print(
            f"{r.model_id:<40} {str(r.accessible):<7} {str(r.json_valid):<6} "
            f"{str(r.schema_valid):<7} {str(r.had_code_fence):<6} {r.latency_s:<8.3f}"
        )

    print("\nObserved Rate-Limit / Concurrency Headers:")
    if observed_headers:
        for m, hdrs in observed_headers.items():
            print(f"  - {m}: {hdrs}")
    else:
        print("  - None returned in response headers (concurrency will be verified directly in Phase 2).")

    # -------------------------------------------------------------------------
    # Optional Phase 1b: If fewer than 3 primary candidates passed, test
    # non-gated fallback candidates from the live Featherless catalog
    # -------------------------------------------------------------------------
    all_tested_results = list(individual_results)
    primary_passing = [r for r in individual_results if r.accessible and r.json_valid]

    if len(primary_passing) < 3 and FALLBACK_CANDIDATE_MODELS:
        print(
            f"\n[Phase 1b] Only {len(primary_passing)}/5 primary candidates returned valid JSON. "
            "Testing non-gated Featherless fallback candidates...\n"
        )
        for idx, model_id in enumerate(FALLBACK_CANDIDATE_MODELS, start=1):
            print(f"(Fallback {idx}/{len(FALLBACK_CANDIDATE_MODELS)}) Testing {model_id} ...")
            res = await test_single_model(model_id, api_key, TEST_DRUG_1, TEST_DRUG_2)
            all_tested_results.append(res)
            if res.limit_headers:
                observed_headers[model_id] = res.limit_headers

            status = (
                "OK (schema valid)"
                if res.accessible and res.schema_valid
                else ("OK (JSON valid, schema issues)" if res.accessible and res.json_valid else "FAILED")
            )
            print(f"    Status      : {status}")
            print(f"    Latency     : {res.latency_s:.3f}s")
            print(f"    JSON Valid  : {res.json_valid} | Code Fence: {res.had_code_fence}")
            if res.validation_issues:
                print(f"    Issues      : {'; '.join(res.validation_issues)}")
            if res.accessible and not res.json_valid and res.raw_preview:
                print(f"    Raw Preview : {res.raw_preview[:160]!r}")
            if res.error:
                print(f"    Error       : {res.error}")
            if res.accessible and res.json_valid:
                print(
                    f"    Severity    : {res.parsed_response.get('severity')} | "
                    f"Confidence: {res.parsed_response.get('confidence')} | "
                    f"Review: {res.parsed_response.get('requires_professional_review')}"
                )
            print()
            if idx < len(FALLBACK_CANDIDATE_MODELS):
                await asyncio.sleep(0.5)

    # -------------------------------------------------------------------------
    # Select best 3 accessible models based on actual test results
    # -------------------------------------------------------------------------
    selected = select_best_models(all_tested_results, count=3)
    selected_ids = [r.model_id for r in selected]

    print("\n" + "=" * 78)
    print(f"SELECTED TOP {len(selected_ids)} ACCESSIBLE MODELS (BY ACTUAL BENCHMARK RESULTS)")
    print("=" * 78)
    for rank, r in enumerate(selected, start=1):
        print(
            f"  {rank}. {r.model_id} "
            f"(schema_valid={r.schema_valid}, fence={r.had_code_fence}, latency={r.latency_s:.3f}s)"
        )

    if len(selected_ids) < 2:
        print("\n[!] Fewer than 2 accessible models returned valid JSON; skipping concurrency test.")
        return

    # -------------------------------------------------------------------------
    # Phase 2: Concurrent execution of selected models
    # -------------------------------------------------------------------------
    print("\n" + "=" * 78)
    print(f"[Phase 2] Running {len(selected_ids)} selected models CONCURRENTLY...")
    print("=" * 78)

    batch_start = time.perf_counter()
    concurrent_results = await asyncio.gather(
        *[
            test_single_model(model_id, api_key, TEST_DRUG_1, TEST_DRUG_2, batch_start=batch_start)
            for model_id in selected_ids
        ]
    )
    total_wall_time = round(time.perf_counter() - batch_start, 3)
    sum_individual_times = round(sum(r.latency_s for r in concurrent_results), 3)
    overlapped, overlap_pairs = check_overlap(concurrent_results)

    print("\nConcurrent Timing Breakdown:")
    for r in concurrent_results:
        status = "OK" if (r.accessible and r.json_valid) else f"ERROR ({r.error})"
        print(
            f"  - {r.model_id:<40} | start={r.started_offset_s:.3f}s "
            f"end={r.finished_offset_s:.3f}s duration={r.latency_s:.3f}s | {status}"
        )

    print(f"\n  Sum of individual durations : {sum_individual_times:.3f}s")
    print(f"  Total wall-clock time       : {total_wall_time:.3f}s")
    print(f"  Requests overlapped?        : {overlapped} ({overlap_pairs} overlapping pairs)")
    if total_wall_time < sum_individual_times and all(r.accessible for r in concurrent_results):
        speedup = round(sum_individual_times / total_wall_time, 2) if total_wall_time > 0 else 1.0
        print(f"  Observed concurrency        : All {len(selected_ids)} requests succeeded concurrently (~{speedup}x speedup vs sequential).")
    else:
        rate_limited = [r.model_id for r in concurrent_results if r.error and "429" in r.error]
        if rate_limited:
            print(
                f"  Observed concurrency limit  : HTTP 429 hit on {rate_limited}. "
                "Account concurrency limit may be lower than 3 simultaneous requests."
            )
        else:
            print("  Observed concurrency        : Partial or serialized execution; check individual errors/timings above.")

    # Print all 3 independent JSON votes cleanly
    print("\n" + "=" * 78)
    print(f"INDEPENDENT JSON VOTES FOR ({TEST_DRUG_1}, {TEST_DRUG_2})")
    print("=" * 78)
    for r in concurrent_results:
        print(f"\n--- Model: {r.model_id} (valid_json={r.json_valid}, latency={r.latency_s:.3f}s) ---")
        print(json.dumps(r.parsed_response, indent=2))

    # Print medical safety reminder
    print("\n" + "-" * 78)
    print(
        "SAFETY NOTICE: This benchmark tests API availability, JSON reliability, and "
        "concurrency only. Model outputs are NOT clinically validated and model agreement "
        "is NOT proof of medical accuracy. Verify interactions with trusted medical "
        "references and consult a qualified healthcare professional."
    )
    print("-" * 78)


if __name__ == "__main__":
    asyncio.run(run_benchmark())
