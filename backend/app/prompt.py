"""
Prompt construction for MediCheck (Member 4).

Builds evidence-grounded, JSON-only prompts for batched drug-pair
interaction assessment across multiple open-weight models.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

SYSTEM_PROMPT = (
    "You are a clinical drug-interaction verification assistant. "
    "Answer ONLY from the provided FDA drug-label evidence text. "
    "Do NOT use outside medical knowledge or guess. "
    "If the provided evidence does not cover a pair or is insufficient, "
    'set "severity" to "unknown" and "evidenceQuote" to "". '
    "Return ONLY valid JSON with no markdown fences, no commentary, and no extra keys."
)


def _parse_pair_key(pair_key: str) -> tuple[str, str]:
    if "||" in pair_key:
        left, right = pair_key.split("||", 1)
        return left.strip(), right.strip()
    return pair_key.strip(), ""


def build_messages(
    pairs_with_evidence: dict[str, str], language: str = "en"
) -> list[Any]:
    """
    Build [SystemMessage, HumanMessage] for a batch of drug pairs and their
    retrieved FDA label evidence.
    """
    evidence_blocks: list[str] = []
    for pair_key, text in pairs_with_evidence.items():
        drug_a, drug_b = _parse_pair_key(pair_key)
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
        '    "evidenceQuote": "<exact sentence copied verbatim from the evidence, or empty string if unknown>",\n'
        '    "reasoning": "<one concise sentence explaining why this severity was chosen>"\n'
        "  }\n"
        "}\n\n"
        "Pairs and retrieved evidence:\n\n"
        + "\n\n---\n\n".join(evidence_blocks)
    )

    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
