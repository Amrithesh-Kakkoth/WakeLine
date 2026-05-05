# Architecture Note

## Topology
- `frontend/`: Next.js App Router + Tailwind dashboard and run detail UI.
- `backend/`: FastAPI API, Temporal workflow definition, worker activities, and persistence layer.
- PostgreSQL stores product-facing read models and the activity timeline.
- Temporal owns the durable order workflow, sleep/wake timers, and signal handling.

## Runtime Shape
- One workflow runs per order using workflow id `order:{order_id}`.
- Workflow triggers:
  - initial start
  - incoming signal
  - scheduled wake timer
- Non-urgent events are still logged and persisted, but they do not wake the supervisor cycle immediately.
- Urgent events, manual instructions, interrupt, and resume wake the main supervisor cycle.

## State Ownership
- The workflow keeps the in-flight state:
  - run status
  - order state
  - rolling memory summary
  - last decision summary
  - pending events
  - next wake time
  - pause state
  - extra instructions
- PostgreSQL mirrors that state through the `persist_run_state` activity so the UI can read it without calling Temporal directly.

## Activities
- `run_supervisor_turn`: calls the LLM adapter or deterministic mock logic and returns a structured decision.
- `persist_run_state`: updates the run snapshot and inserts batched timeline entries.
- Business action activities:
  - `message_fulfillment_team`
  - `message_payments_team`
  - `message_logistics_team`
  - `message_customer`
  - `create_internal_note`
- `generate_final_output`: produces final summary, learnings, and recommendations.

## LLM Strategy
- Default mode is `mock` so the POC works without API keys.
- `openai` mode uses the OpenAI Responses API structured output pattern via the official Python SDK.
- If the live model fails or returns invalid output, the activity falls back to a deterministic safety decision.

