"""
orchestrator.py — Stateful plan executor with guardrails.

Responsibility: Walk through the PlannedStep list produced by the planner
and call each tool in sequence, maintaining state and enforcing the
critical guardrail:

    ⚠️  If ANY step fails, halt immediately and do NOT execute
        subsequent steps (e.g. don't send a success email when the
        cancellation itself failed).

Design decisions
────────────────
Sequential execution (not concurrent):
    The two tasks here have a hard data dependency — the email body
    references the cancellation outcome — so they must run in order.
    asyncio.gather() would be wrong here. We use a simple async for-loop.

State as a plain list:
    Each StepResult is appended as it completes. This gives the caller
    a full audit trail, even for partial failures. In a production system
    this list would be persisted to a DB / event store.

Early-return on failure:
    We return an ExecutionResult(success=False) as soon as any tool
    returns success=False. Remaining steps are never started, preventing
    side-effects from cascading on a broken workflow.
"""

from __future__ import annotations
import logging
from models import ExecutionResult, PlannedStep, StepResult
from tools import TOOL_MAP

logger = logging.getLogger(__name__)


async def execute(steps: list[PlannedStep]) -> ExecutionResult:
    """
    Execute a list of PlannedSteps sequentially, applying guardrails.

    Args:
        steps: Ordered list produced by planner.plan().

    Returns:
        ExecutionResult with the outcome of every attempted step.
    """
    completed: list[StepResult] = []

    for i, step in enumerate(steps, start=1):
        logger.info("Executing step %d/%d | tool=%s", i, len(steps), step.tool)

        # ── Guardrail: unknown tool ───────────────────────────────────────
        tool_fn = TOOL_MAP.get(step.tool)
        if tool_fn is None:
            error = f"Unknown tool '{step.tool}' — aborting workflow."
            logger.error(error)
            return ExecutionResult(
                success=False,
                error=error,
                steps=completed,
            )

        # ── Call the (async) tool ─────────────────────────────────────────
        try:
            output: dict = await tool_fn(**step.input)
        except TypeError as exc:
            # Mismatched kwargs between the plan and the tool signature.
            error = f"Tool '{step.tool}' received invalid arguments: {exc}"
            logger.error(error)
            return ExecutionResult(success=False, error=error, steps=completed)
        except Exception as exc:                        # noqa: BLE001
            # Unexpected runtime error in the tool itself.
            error = f"Tool '{step.tool}' raised an unexpected error: {exc}"
            logger.exception(error)
            return ExecutionResult(success=False, error=error, steps=completed)

        step_result = StepResult(
            tool=step.tool,
            input=step.input,
            output=output,
            success=output.get("success", False),
        )
        completed.append(step_result)

        # ── Core guardrail: halt on tool failure ──────────────────────────
        if not step_result.success:
            error = output.get(
                "error",
                f"Step '{step.tool}' reported failure with no error message.",
            )
            logger.warning(
                "Step FAILED — halting workflow | tool=%s error=%s",
                step.tool,
                error,
            )
            return ExecutionResult(success=False, error=error, steps=completed)

        logger.info("Step SUCCEEDED | tool=%s", step.tool)

    logger.info("All %d steps completed successfully.", len(steps))
    return ExecutionResult(success=True, steps=completed)
