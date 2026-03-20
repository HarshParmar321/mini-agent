"""
models.py — Shared Pydantic schemas used across the agent pipeline.

Keeping all data contracts in one place makes it easy to see exactly
what shape data takes at each stage of the workflow.
"""

from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


# ── Inbound ──────────────────────────────────────────────────────────────────

class ProcessRequest(BaseModel):
    """Body of POST /process."""
    request: str = Field(
        ...,
        description="A natural-language instruction, e.g. 'Cancel order #9921 and email me at x@y.com'",
        min_length=5,
    )


# ── Internal pipeline ────────────────────────────────────────────────────────

class PlannedStep(BaseModel):
    """
    One tool-call emitted by the planner.

    The planner returns a list of these; the orchestrator walks through
    them in order, calling the matching tool with `input` as kwargs.
    """
    tool: str                        # name must match a key in TOOL_MAP
    input: dict[str, Any]            # kwargs forwarded to the tool
    claude_tool_use_id: str          # kept for traceability / logging


class StepResult(BaseModel):
    """
    Result of executing one PlannedStep.

    Stored in execution order so the final response gives the caller
    a full audit trail of what happened.
    """
    tool: str
    input: dict[str, Any]
    output: dict[str, Any]           # raw dict returned by the tool function
    success: bool


class ExecutionResult(BaseModel):
    """
    Overall result of the orchestrator run.

    `success` is True only when *every* step succeeded.
    `error` is populated on the first failing step.
    `steps` always contains results for every step that was attempted.
    """
    success: bool
    error: str | None = None
    steps: list[StepResult] = []


# ── Outbound ─────────────────────────────────────────────────────────────────

class ProcessResponse(BaseModel):
    """Body returned from POST /process."""
    success: bool
    message: str
    steps: list[StepResult] = []
