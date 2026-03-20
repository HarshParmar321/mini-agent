# Mini Agent Orchestrator

A lightweight, event-driven order-processing agent built with **Python + FastAPI** and **Claude (Anthropic API)** as the planning LLM.

---

## Demo

Send a single natural-language instruction:

```bash
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"request": "Cancel my order #9921 and email me the confirmation at user@example.com"}'
```

**Success response:**
```json
{
  "success": true,
  "message": "All 2 step(s) completed successfully.",
  "steps": [
    {
      "tool": "cancel_order",
      "input": { "order_id": "9921" },
      "output": { "success": true, "message": "Order #9921 has been successfully cancelled." },
      "success": true
    },
    {
      "tool": "send_email",
      "input": { "email": "user@example.com", "message": "Your order #9921 has been cancelled." },
      "output": { "success": true, "message": "Email delivered to user@example.com." },
      "success": true
    }
  ]
}
```

**Failure response (20% chance on cancel_order):**
```json
{
  "success": false,
  "message": "Workflow failed: Order #9921 could not be cancelled: payment already processed.",
  "steps": [
    {
      "tool": "cancel_order",
      "input": { "order_id": "9921" },
      "output": { "success": false, "error": "Order #9921 could not be cancelled: payment already processed." },
      "success": false
    }
  ]
}
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  POST /process                          │
│                   (main.py)                             │
└──────────────────────┬──────────────────────────────────┘
                       │ user request (plain text)
                       ▼
┌─────────────────────────────────────────────────────────┐
│                    PLANNER                              │
│                  (planner.py)                           │
│                                                         │
│  Claude tool-use API call with CLAUDE_TOOLS schema      │
│  → returns ordered list of PlannedStep objects          │
└──────────────────────┬──────────────────────────────────┘
                       │ [PlannedStep, PlannedStep, ...]
                       ▼
┌─────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR                           │
│                (orchestrator.py)                        │
│                                                         │
│  for each step:                                         │
│    1. Look up tool in TOOL_MAP                          │
│    2. await tool(**step.input)                          │
│    3. If success=False → halt, return failure           │
│    4. Append StepResult to state list                   │
└──────────────┬───────────────────┬─────────────────────┘
               │                   │
               ▼                   ▼
┌──────────────────────┐ ┌──────────────────────┐
│   cancel_order()     │ │    send_email()       │
│   (tools.py)         │ │    (tools.py)         │
│                      │ │                       │
│  asyncio.sleep(0.5)  │ │  asyncio.sleep(1.0)   │
│  20% random failure  │ │  always succeeds      │
└──────────────────────┘ └──────────────────────┘
```

---

## Key Architectural Decisions

### 1. Planner / Executor Separation
The LLM (Claude) is used **exclusively as a planner** — it never touches live data or executes side effects. It translates intent → structured tool calls. The orchestrator then executes those calls independently. This means:
- The LLM can be swapped (different model, or mock) without touching execution logic
- The execution layer can be tested without any LLM calls

### 2. Claude's Tool-Use API (not free-text JSON)
Instead of prompting Claude to "return JSON", we use Anthropic's **native tool-use schema**. This gives us:
- Schema-validated, typed arguments guaranteed by the SDK
- No brittle regex or JSON parsing of freeform model output
- Correct handling of multi-step plans via multiple `tool_use` blocks in one response

### 3. Sequential Async Execution
`cancel_order` and `send_email` have a **hard data dependency** (the email references the cancellation result), so `asyncio.gather()` would be incorrect here. We use a sequential `async for` loop. Each tool `await`s its simulated latency without blocking the FastAPI event loop, so the server remains responsive during execution.

### 4. Guardrail: Halt on Failure
The core guardrail lives in `orchestrator.py`:
```python
if not step_result.success:
    return ExecutionResult(success=False, error=..., steps=completed)
```
If `cancel_order` returns `{"success": false}`, the orchestrator **immediately returns** — `send_email` is never called. This prevents sending a false "order cancelled!" email when the cancellation actually failed.

### 5. State as an Ordered List
Execution state is accumulated in a plain Python list (`completed: list[StepResult]`). Every step's full input/output is preserved. This gives the HTTP caller a complete audit trail and makes debugging trivial. In production this would be persisted to a database.

### 6. LLM Error Handling in main.py
`anthropic` SDK raises typed exceptions (`AuthenticationError`, `RateLimitError`, `APIConnectionError`, etc.). We catch each one in `main.py` and map it to the appropriate HTTP status code (401, 429, 503) rather than letting FastAPI's generic 500 handler swallow the detail.

---

## Setup

### Prerequisites
- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/)

### Install & Run

```bash
# 1. Clone the repo
git clone https://github.com/your-username/mini-agent
cd mini-agent

# 2. Create a virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your API key
export ANTHROPIC_API_KEY=sk-ant-...

# 5. Start the server
uvicorn main:app --reload
```

### Interactive API docs
Open http://localhost:8000/docs in your browser — FastAPI auto-generates a Swagger UI.

---

## Project Structure

```
mini-agent/
├── main.py          # FastAPI app, /process endpoint, error handling
├── planner.py       # Claude API integration, tool-use → PlannedStep list
├── orchestrator.py  # Sequential execution engine with guardrail
├── tools.py         # Mock async tools: cancel_order, send_email
├── models.py        # Pydantic schemas shared across all modules
├── requirements.txt
└── README.md
```

---

## Testing the Guardrail

The `cancel_order` tool has a built-in 20% failure rate. Run the endpoint several times to observe both outcomes:

```bash
for i in {1..10}; do
  curl -s -X POST http://localhost:8000/process \
    -H "Content-Type: application/json" \
    -d '{"request": "Cancel order #1234 and confirm via email at test@example.com"}' \
  | python -m json.tool | grep '"success"'
done
```

You'll see roughly 2 out of 10 requests return `"success": false` with only the `cancel_order` step in the response — proving `send_email` was never called.
