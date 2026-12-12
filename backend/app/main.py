"""
FastAPI application entrypoint for MediCheck (Member 2).

Run from `medicheck/backend/`:
    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.graph import (
    FEATHERLESS_BASE_URL,
    SELECTED_MODELS,
    get_integration_status,
    graph,
    performance_monitor,
)
from app.schemas import CheckRequest, CheckResponse, PerformanceMetricsResponse

# Ensure backend/.env is loaded without exposing credentials.
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

app = FastAPI(
    title="MediCheck API",
    description=(
        "Cross-model verified medicine interaction checker backend using "
        "LangGraph and Featherless AI. Decision support only—not medical advice."
    ),
    version="0.1.0",
)

# Development CORS per skill.md; set ALLOWED_ORIGINS (comma-separated) in production.
_raw_origins = os.getenv("ALLOWED_ORIGINS", "*").strip()
_allowed_origins = (
    ["*"]
    if _raw_origins == "*"
    else [origin.strip() for origin in _raw_origins.split(",") if origin.strip()]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=_allowed_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Readiness probe (also used to warm free-tier hosting before demos)."""
    return {
        "status": "ok",
        "featherless_base_url": FEATHERLESS_BASE_URL,
        "api_key_configured": bool(os.getenv("FEATHERLESS_API_KEY", "").strip()),
        "models": list(SELECTED_MODELS),
        "modules": get_integration_status(),
    }


@app.post("/api/check", response_model=CheckResponse)
def check_interactions(payload: CheckRequest) -> CheckResponse:
    """
    Run the MediCheck LangGraph pipeline for the submitted medicines.

    Implemented as a plain `def` (sync) per skill.md so FastAPI runs the
    graph invocation in its worker threadpool while LangGraph executes the
    3 Featherless model nodes concurrently.
    """
    initial_state = {
        "medicines": payload.medicines,
        "language": payload.language,
        "votes": [],
    }
    final_state = graph.invoke(initial_state)
    return CheckResponse.model_validate(final_state["result"])


@app.get("/api/metrics", response_model=PerformanceMetricsResponse)
def get_performance_metrics() -> PerformanceMetricsResponse:
    """
    Feature 5: Return aggregate, privacy-safe model latency, reliability, and
    inter-model agreement metrics. Contains no medicine names or credentials.
    """
    return performance_monitor.snapshot()
