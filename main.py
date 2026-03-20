"""
main.py — FastAPI application entry point.

A single endpoint: POST /process
It ties together the planner and orchestrator, translating their internal
models into a clean HTTP response.

Run locally:
    uvicorn main:app --reload

Environment variables required:
    ANTHROPIC_API_KEY — your Anthropic API key (loaded automatically by
                        the anthropic SDK from the environment or .env file)
"""

from __future__ import annotations
import logging
import os
import anthropic
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from models import ProcessRequest, ProcessResponse
from planner import plan
from orchestrator import execute

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── App lifecycle ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Startup checks before accepting traffic."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        logger.warning(
            "ANTHROPIC_API_KEY not set — Claude calls will fail. "
            "Set it in your environment or a .env file."
        )
    yield


app = FastAPI(
    title="Mini Agent Orchestrator",
    description=(
        "A lightweight event-driven order-processing agent. "
        "Send a natural-language instruction and the agent will plan and "
        "execute the required steps using Claude as its planner."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Simple liveness probe."""
    return {"status": "ok"}


@app.post("/process", response_model=ProcessResponse)
async def process_request(body: ProcessRequest) -> ProcessResponse:
    """
    Main agent endpoint.

    1. Sends the user's free-text request to Claude (planner) to produce
       an ordered list of tool-call steps.
    2. Passes that plan to the orchestrator which executes each step,
       enforcing the guardrail: failure in any step halts the workflow.
    3. Returns a structured response describing what happened.

    Example request body:
        { "request": "Cancel my order #9921 and email me at user@example.com" }
    """
    logger.info("Received request | %r", body.request)

    # ── Step 1: Plan ──────────────────────────────────────────────────────
    try:
        steps = await plan(body.request)
    except anthropic.AuthenticationError:
        raise HTTPException(
            status_code=500,
            detail="Invalid or missing ANTHROPIC_API_KEY. Check your environment.",
        )
    except anthropic.APIConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not reach Anthropic API: {exc}",
        )
    except anthropic.RateLimitError:
        raise HTTPException(
            status_code=429,
            detail="Anthropic rate limit hit. Try again shortly.",
        )
    except anthropic.APIError as exc:
        raise HTTPException(status_code=502, detail=f"LLM error: {exc}")

    if not steps:
        # Claude found no applicable tools for this request.
        return ProcessResponse(
            success=False,
            message=(
                "The agent could not identify any actionable steps from your request. "
                "Please try rephrasing — e.g. 'Cancel order #1234 and email me at x@y.com'."
            ),
            steps=[],
        )

    logger.info("Plan produced %d step(s): %s", len(steps), [s.tool for s in steps])

    # ── Step 2: Execute ───────────────────────────────────────────────────
    result = await execute(steps)

    # ── Step 3: Respond ───────────────────────────────────────────────────
    if result.success:
        message = f"All {len(result.steps)} step(s) completed successfully."
    else:
        message = f"Workflow failed: {result.error}"
        logger.warning("Workflow failed | %s", result.error)

    return ProcessResponse(
        success=result.success,
        message=message,
        steps=result.steps,
    )


# ── Error handlers ────────────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(_request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal error occurred."},
    )
