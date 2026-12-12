"""
Prompt construction for MediCheck (Member 4).

Builds evidence-grounded, JSON-only prompts for batched drug-pair
interaction assessment across multiple open-weight models.
Models may ONLY summarize/normalize retrieved evidence and assign severity from it;
they are never invoked for pairs with no retrieved evidence.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

SYSTEM_PROMPT = (
    "You are a clinical drug-interaction verification assistant. "
    "You may ONLY summarize and normalize the retrieved source evidence provided below "
    "and assign severity strictly from that evidence. "
    "Do NOT use outside medical knowledge, do NOT guess, and do NOT invent interactions from memory. "
    "If the provided evidence does not clearly support an interaction or is insufficient, "
    'set "severity" to "unknown" and "evidenceQuote" to "". '
    "Never claim there is no interaction unless the retrieved evidence explicitly supports it with a verbatim quote. "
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
    Build [SystemMessage, HumanMessage] for a batch of drug pairs that have
    retrieved interaction evidence (structured DDI records and/or FDA label snippets).
    """
    evidence_blocks: list[str] = []
    for pair_key, text in pairs_with_evidence.items():
        drug_a, drug_b = _parse_pair_key(pair_key)
        evidence_blocks.append(
            f'Pair key: "{pair_key}" ({drug_a} + {drug_b})\n'
            f"Retrieved evidence:\n{text.strip()}"
        )

    user_prompt = (
        f"Language for explanation and advice: {language}\n\n"
        "Summarize and assign severity ONLY for the medicine pairs below using ONLY the retrieved evidence.\n"
        "Every interaction claim MUST copy an exact verbatim sentence/phrase into evidenceQuote.\n"
        "Return a single JSON object whose top-level keys are the exact pair keys below.\n"
        "For each pair key, return an object with these exact keys:\n"
        "{\n"
        '  "<pair_key>": {\n'
        '    "severity": "none" | "minor" | "moderate" | "severe" | "unknown",\n'
        '    "explanation": "<1-2 plain-language sentences grounded strictly in the retrieved evidence>",\n'
        '    "advice": "<general safety advice such as consulting a doctor or pharmacist>",\n'
        '    "evidenceQuote": "<exact sentence copied verbatim from the retrieved evidence, or empty string if unknown>",\n'
        '    "reasoning": "<one concise sentence explaining why this severity was chosen from the evidence>"\n'
        "  }\n"
        "}\n\n"
        "Pairs and retrieved evidence:\n\n"
        + "\n\n---\n\n".join(evidence_blocks)
    )

    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
