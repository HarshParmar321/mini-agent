# Mini Agent Orchestrator

A lightweight, event-driven order-processing agent built with **Python + FastAPI**.

> 💡 **Want to understand the project visually?**
> Open `visualizer.html` in your browser (while the server is running) to see the entire agent pipeline animate live — every stage lighting up, tools executing in real time, and the guardrail triggering on failures. Much easier than reading logs!  
It accepts a plain-English instruction, plans the required steps, executes them asynchronously, and enforces guardrails — all without using LangChain or any heavy framework.

---

## Quick Demo

```bash
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"request": "Cancel my order #9921 and email me the confirmation at user@example.com"}'
```

**✅ Success response (80% of the time):**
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
      "input": { "email": "user@example.com", "message": "Your order #9921 has been successfully cancelled." },
      "output": { "success": true, "message": "Email delivered to user@example.com." },
      "success": true
    }
  ]
}
```

**❌ Failure response — guardrail triggered (20% of the time):**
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

> Notice `send_email` is completely absent from the failure response — the guardrail stopped it from running.

---

## 🎨 Live Pipeline Visualizer

Want to see the agent pipeline animate in real time — nodes lighting up, tools executing, guardrails triggering?

**Just open `visualizer.html` in your browser.**

No setup needed. It talks directly to the running FastAPI server and shows:
- 💬 → 🧠 → 🎯 pipeline nodes lighting up as each stage runs
- Tool cards (`cancel_order`, `send_email`) animating individually
- A guardrail warning banner when cancellation fails and email is skipped
- Full syntax-highlighted JSON response at the bottom

> Make sure `uvicorn main:app --reload` is running before you open the file.

---

## Project Structure

```
mini-agent/
├── main.py           # FastAPI app — the entry point
├── planner.py        # Parses natural language into a list of steps
├── orchestrator.py   # Executes the plan with guardrails
├── tools.py          # Mock async tool functions
├── models.py         # Shared Pydantic data schemas
├── visualizer.html   # Live pipeline visualizer (open in browser)
├── requirements.txt  # Python dependencies
└── README.md
```

---

## File-by-File Breakdown

### `main.py` — The Entry Point
The FastAPI application. Exposes two routes:
- `GET /health` — simple liveness check, returns `{"status": "ok"}`
- `POST /process` — the main agent endpoint

When a request hits `/process`, it:
1. Calls the **planner** to convert the text into steps
2. Passes those steps to the **orchestrator** to execute them
3. Returns a structured JSON response with the full result

Also handles all LLM-related errors (auth failures, rate limits, connection errors) and maps them to the correct HTTP status codes so the caller always gets a meaningful error message.

---

### `planner.py` — The Brain
Converts a free-text user request into an ordered list of `PlannedStep` objects.

Uses **simple regex-based parsing** (no LLM API key required) to:
- Detect if a cancellation is requested
- Extract the order ID (any digits after `#`)
- Extract the email address using a standard email regex
- Build the correct sequence: `cancel_order` first, `send_email` second

The architecture is designed so swapping this mock planner with a real LLM (Claude / OpenAI tool-use) requires changing **only this file** — the orchestrator and tools don't care how the plan was produced.

---

### `orchestrator.py` — The Executor + Guardrail
Walks through the `PlannedStep` list and executes each tool in order.

The most important logic in the whole project lives here:

```python
if not step_result.success:
    return ExecutionResult(success=False, error=..., steps=completed)
```

This is the **guardrail**. If `cancel_order` returns `success: false`, the orchestrator immediately stops and returns a failure — `send_email` is never called. This prevents sending a false "your order was cancelled" email when the cancellation actually failed.

State is tracked as a plain Python list (`completed: list[StepResult]`). Every step's full input and output is recorded, giving the caller a complete audit trail.

---

### `tools.py` — The Mock Async Tools
Two fake but realistic async functions that simulate real service calls:

**`cancel_order(order_id)`**
- Waits 0.5 seconds to simulate a database/API call
- Has a **20% random failure rate** to simulate real-world unreliability
- Returns `{"success": true, ...}` or `{"success": false, "error": "..."}`

**`send_email(email, message)`**
- Waits 1 second to simulate SMTP/email delivery latency
- Always succeeds
- Returns `{"success": true, "message": "Email delivered to ..."}`

Also exports `TOOL_MAP` — a plain dictionary mapping tool names to their functions. The orchestrator uses this to look up and call the right function by name.

---

### `models.py` — The Data Contracts
All Pydantic schemas used across the project, in one place:

| Schema | Used for |
|---|---|
| `ProcessRequest` | Body of `POST /process` (what the user sends) |
| `PlannedStep` | One tool-call produced by the planner |
| `StepResult` | The outcome of executing one step |
| `ExecutionResult` | The overall orchestrator result |
| `ProcessResponse` | What the API returns to the caller |

Keeping all schemas here means any change to the data shape is immediately visible across the whole codebase.

---

### `visualizer.html` — The Live Pipeline Visualizer
A standalone single-file HTML/CSS/JS visualizer that connects to the running FastAPI server and animates the entire pipeline in real time.

Open this file in your browser while the server is running to see:
- Each pipeline stage (Input → Planner → Orchestrator) light up as it executes
- Individual tool cards animate from idle → active → success/error
- A yellow guardrail warning banner when the cancel fails and email is skipped
- Syntax-highlighted JSON output of the full API response

No installation needed — just open the file directly in Chrome or Safari.

---

### `requirements.txt` — Python Dependencies
```
fastapi        — web framework and async HTTP server
uvicorn        — ASGI server to run FastAPI
anthropic      — Anthropic SDK (ready for real Claude integration)
pydantic       — data validation and schema enforcement
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  POST /process                          │
│                   (main.py)                             │
└──────────────────────┬──────────────────────────────────┘
                       │ plain text request
                       ▼
┌─────────────────────────────────────────────────────────┐
│                    PLANNER                              │
│                  (planner.py)                           │
│                                                         │
│  Regex parses intent → ordered list of PlannedSteps     │
└──────────────────────┬──────────────────────────────────┘
                       │ [PlannedStep, PlannedStep]
                       ▼
┌─────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR                           │
│                (orchestrator.py)                        │
│                                                         │
│  For each step:                                         │
│    1. Look up tool in TOOL_MAP                          │
│    2. await tool(**step.input)                          │
│    3. If success=False → HALT, return failure  ⚠️        │
│    4. Append StepResult to state list                   │
└──────────────┬───────────────────┬─────────────────────┘
               │                   │
               ▼                   ▼
┌──────────────────────┐ ┌──────────────────────────┐
│   cancel_order()     │ │      send_email()         │
│   (tools.py)         │ │      (tools.py)           │
│                      │ │                           │
│  0.5s async delay    │ │  1.0s async delay         │
│  20% failure rate    │ │  always succeeds          │
└──────────────────────┘ └──────────────────────────┘
```

---

## Key Design Decisions

### 1. Planner / Executor Separation
The planner only produces a plan — it never executes anything. The orchestrator only executes — it doesn't care how the plan was made. This separation means either half can be swapped or mocked independently.

### 2. No LangChain or Agent Frameworks
All orchestration logic is plain Python. The planner is a simple async function. The orchestrator is a for-loop with an early return. This makes the code easy to read, debug, and extend.

### 3. Sequential Async Execution
`cancel_order` and `send_email` have a hard dependency (you can't confirm cancellation before it happens), so they run in sequence with `async/await` — not `asyncio.gather()`. Each tool awaits its simulated latency without blocking FastAPI's event loop.

### 4. Guardrail as Early Return
The guardrail is a single `if not step_result.success: return` — not a complex state machine. Simple, readable, and impossible to accidentally bypass.

### 5. State as an Audit Trail
Every step's full input and output is stored in order. The caller always gets a complete picture of what ran, what succeeded, and what failed — even in partial failure scenarios.

---

## Setup & Run

```bash
# 1. Clone the repo
git clone https://github.com/your-username/mini-agent
cd mini-agent

# 2. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server
uvicorn main:app --reload

# 5. Open the visualizer
#    Double-click visualizer.html in Finder / File Explorer
#    (make sure the server is running first)

# OR test via Swagger UI at:
#    http://127.0.0.1:8000/docs
```

---

## Test the Guardrail

Run the endpoint multiple times — roughly 1 in 5 requests will hit the failure path:

```bash
for i in {1..10}; do
  curl -s -X POST http://localhost:8000/process \
    -H "Content-Type: application/json" \
    -d '{"request": "Cancel order #1234 and confirm via email at test@example.com"}' \
  | python3 -m json.tool | grep '"success"'
done
```

You'll see approximately 2 out of 10 show `"success": false` with only `cancel_order` in the steps — proving `send_email` was never called.
