"""
tools.py — Mock asynchronous tools the agent can invoke.

Each tool is a plain async function that returns a dict with at minimum:
    {"success": bool, ...extra fields}

The orchestrator uses the `success` key to decide whether to continue
or abort the workflow — so every tool MUST include it.

Real implementations would hit actual APIs / databases here.
"""

from __future__ import annotations
import asyncio
import random
import logging

logger = logging.getLogger(__name__)


async def cancel_order(order_id: str) -> dict:
    """
    Mock order-cancellation service call.

    Simulates async latency (0.5 s) and a realistic 20 % failure rate
    so the orchestrator's guardrail logic gets exercised on roughly one
    in five requests.

    Args:
        order_id: The identifier of the order to cancel.

    Returns:
        {"success": True,  "message": "..."}   on success
        {"success": False, "error":   "..."}   on failure
    """
    logger.info("cancel_order called | order_id=%s", order_id)
    await asyncio.sleep(0.5)          # simulate network / DB latency

    if random.random() < 0.2:         # 20 % failure rate
        error_msg = f"Order #{order_id} could not be cancelled: payment already processed."
        logger.warning("cancel_order FAILED | order_id=%s reason=%s", order_id, error_msg)
        return {"success": False, "error": error_msg}

    message = f"Order #{order_id} has been successfully cancelled."
    logger.info("cancel_order SUCCESS | order_id=%s", order_id)
    return {"success": True, "message": message}


async def send_email(email: str, message: str) -> dict:
    """
    Mock email-delivery service call.

    Always succeeds but waits 1 second to simulate SMTP / SES latency.
    In the real world this would call SendGrid, SES, Postmark, etc.

    Args:
        email:   Recipient address.
        message: Plain-text body to deliver.

    Returns:
        {"success": True, "message": "..."}
    """
    logger.info("send_email called | to=%s", email)
    await asyncio.sleep(1)            # simulate email-delivery latency

    confirmation = f"Email delivered to {email}."
    logger.info("send_email SUCCESS | to=%s", email)
    return {"success": True, "message": confirmation}


# ── Tool registry ─────────────────────────────────────────────────────────────
# The orchestrator imports this dict and looks up the callable by name.
# Adding a new tool means adding it here AND defining it in planner.CLAUDE_TOOLS.

TOOL_MAP: dict[str, callable] = {
    "cancel_order": cancel_order,
    "send_email":   send_email,
}
