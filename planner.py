"""
planner.py — Mock planner (no API key needed).

Parses the user request using simple string matching instead of an LLM.
This is explicitly allowed by the assignment spec.
"""

from __future__ import annotations
import re
import logging
from models import PlannedStep

logger = logging.getLogger(__name__)

_id_counter = 0

def _fake_id() -> str:
    global _id_counter
    _id_counter += 1
    return f"mock_tool_use_{_id_counter}"


async def plan(user_request: str) -> list[PlannedStep]:
    logger.info("Mock planner invoked | request=%r", user_request)

    steps = []
    text = user_request.lower()

    # Extract order ID (any digits after # or "order")
    order_match = re.search(r"#?(\d+)", user_request)

    # Extract email address
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", user_request)

    # Step 1: cancel_order if cancellation is requested
    if ("cancel" in text or "cancell" in text) and order_match:
        steps.append(PlannedStep(
            tool="cancel_order",
            input={"order_id": order_match.group(1)},
            claude_tool_use_id=_fake_id(),
        ))

    # Step 2: send_email if email is mentioned
    if email_match and steps:
        order_id = order_match.group(1) if order_match else "unknown"
        steps.append(PlannedStep(
            tool="send_email",
            input={
                "email": email_match.group(0),
                "message": f"Your order #{order_id} has been successfully cancelled.",
            },
            claude_tool_use_id=_fake_id(),
        ))

    logger.info("Mock plan | steps=%s", [s.tool for s in steps])
    return steps