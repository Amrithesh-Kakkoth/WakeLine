# WakeLine Architecture

WakeLine is a small proof of concept for long-running order supervision. It uses Temporal for durable orchestration, FastAPI as a control plane, PostgreSQL as the product read model, and a Next.js operator UI.

## System Topology

```mermaid
flowchart LR
  U["Operator"] --> F["Next.js UI"]
  F --> P["Next.js rewrite proxy /backend-api/*"]
  P --> A["FastAPI API"]

  A --> DB["PostgreSQL"]
  A --> T["Temporal frontend"]

  T --> W["Temporal worker"]
  W --> WF["OrderSupervisorWorkflow"]
  WF --> ACT["Activities"]

  ACT --> DB
  ACT --> LLM["LLM adapter: mock / groq / openai"]
```

Ownership is intentionally split:

- Next.js owns the dashboard and run detail pages.
- FastAPI owns synchronous control-plane actions such as creating runs and forwarding signals.
- Temporal owns the long-running behavior, timers, sleep/wake logic, and workflow state transitions.
- PostgreSQL stores the product-facing read model that the UI polls.

## Runtime Model

One workflow is started per order using workflow id:

```text
order:{order_id}
```

That workflow remains alive until one of the workflow-owned completion rules is met:

- a terminal event arrives, currently `delivered`
- the run is manually terminated
- the configured max workflow age is reached

The workflow does not run in a loop that continuously calls the model. It wakes only when needed, executes a supervision turn, persists state, then sleeps again.

## Main Flow

```mermaid
sequenceDiagram
  actor User
  participant UI as Next.js UI
  participant API as FastAPI
  participant DB as PostgreSQL
  participant TF as Temporal frontend
  participant WK as Worker
  participant WF as Workflow
  participant ACT as Activities

  User->>UI: Start order run
  UI->>API: POST /api/runs
  API->>DB: Insert initial run row
  API->>TF: Start workflow
  TF->>WK: Schedule workflow task
  WK->>WF: Initialize workflow state
  WF->>ACT: run_supervisor_turn
  ACT->>WF: Agent decision
  WF->>ACT: persist_run_state
  ACT->>DB: Update run snapshot + activity log
  WF->>WF: Sleep until next signal or timer
```

## Frontend and API Boundary

The browser does not call the backend directly. The frontend uses a Next.js rewrite proxy:

- browser requests go to `/backend-api/*`
- Next forwards them to the backend API, defaulting to `http://127.0.0.1:8001/api`

This keeps local development simpler and avoids the CORS issues that showed up earlier when `localhost` and `127.0.0.1` were mixed.

FastAPI is deliberately thin:

- create supervisor templates
- create order runs
- list runs and run details
- forward events, instructions, and commands as Temporal signals

It does not hold long-running business logic in memory.

## Workflow State Ownership

The workflow in [backend/app/temporal/workflow.py](/Users/akente/Downloads/sageai/backend/app/temporal/workflow.py) owns the in-flight supervisor state:

- `status`
- `order_state`
- `memory_summary`
- `last_decision_summary`
- `next_wake_at`
- `paused_at`
- `extra_instructions`
- `pending_events`
- recent timeline entries
- terminal and manual termination reasons
- final summary output

The workflow is the source of truth for behavior. PostgreSQL mirrors that state through activities so the UI can render it without calling Temporal directly.

## Wake and Sleep Behavior

WakeLine supports three inference triggers:

- workflow start
- incoming signal
- scheduled wake timer

Incoming events first go through a lightweight deterministic wake policy in [backend/app/services/policy.py](/Users/akente/Downloads/sageai/backend/app/services/policy.py).

High-priority events wake the main supervisor immediately:

- `payment_failed`
- `shipment_delayed`
- `refund_requested`
- `customer_message_received`
- `delivered`
- `no_update_for_n_hours`

Lower-priority events are still logged but usually do not wake the model immediately:

- `payment_confirmed`
- `shipment_created`

Manual instructions, `interrupt`, and `resume` also wake the supervisor immediately unless the workflow is paused.

When a supervision turn completes, the workflow calculates the next wake time from:

- `sleep_until`
- `sleep_for_seconds`
- or the supervisor template default wake interval

## Signals and Commands

The workflow exposes these signals:

- `ingest_event`
- `add_instruction`
- `interrupt`
- `pause`
- `resume`
- `terminate`

Behavior is intentionally simple:

- `pause` blocks new supervision turns but still records incoming events
- `resume` re-enables supervision and triggers a wake
- `interrupt` triggers an immediate wake
- `terminate` marks the workflow for finalization
- terminal lifecycle events still end the run even if the agent itself did not ask to close

## Activity Model

All nondeterministic or I/O work happens in activities:

- `run_supervisor_turn`
- `generate_final_output`
- `persist_run_state`
- `message_fulfillment_team`
- `message_payments_team`
- `message_logistics_team`
- `message_customer`
- `create_internal_note`

This keeps the workflow deterministic while still allowing model calls, DB writes, and mock business actions.

## Persistence Model

The database has three product-facing tables:

- `supervisors`
- `order_runs`
- `activity_log`

`order_runs` stores the current snapshot for a run:

- status
- order state
- memory summary
- last decision
- next wake time
- extra instructions
- final summary fields

`activity_log` is the unified timeline for:

- incoming events
- wake policy checks
- wake events
- sleep decisions
- memory refreshes
- manual instructions
- pause/resume/terminate commands
- business actions
- final output

This design is intentionally denormalized for the UI. The goal is a simple, readable operator timeline rather than a perfect event-sourcing model.

## LLM and Decision Contract

The model-facing contract is defined in [backend/app/contracts.py](/Users/akente/Downloads/sageai/backend/app/contracts.py).

Each supervision turn receives:

- supervisor template
- current run snapshot
- pending events
- recent timeline slice
- compact memory summary
- current time

The expected decision shape includes:

- `decision_summary`
- `updated_memory_summary`
- `actions[]`
- `sleep_until` or `sleep_for_seconds`
- `recommended_order_state`
- `recommend_close`

Supported provider modes:

- `mock`
- `groq`
- `openai`

`mock` is the default for a deterministic, zero-credit demo.

If a live provider fails or returns invalid output, WakeLine falls back to a deterministic safety decision rather than crashing the workflow.

## Business Actions

The five required business actions are implemented as mock Temporal activities:

- `message_fulfillment_team`
- `message_payments_team`
- `message_logistics_team`
- `message_customer`
- `create_internal_note`

These actions do not integrate with external systems. Each action only appends an activity record and returns that log entry to the workflow.

That is enough for the POC because the UI only needs an auditable action history.

## Worker Model

The worker in [backend/app/temporal/worker.py](/Users/akente/Downloads/sageai/backend/app/temporal/worker.py) serves:

- the current WakeLine task queue: `wakeline`
- legacy queues from earlier local iterations:
  - `order-sentinel`
  - `order-supervisor`

That compatibility layer is intentional. It prevents older local runs from becoming stranded after project renames.

## Run Creation Rules

Run creation is intentionally strict:

- only one workflow identity exists per `order_id`
- duplicate active runs are rejected
- reused historical order ids are also rejected in this POC

This matches the design goal of “one durable supervisor per order” and keeps workflow identity management simple.

## Finalization

When a run ends, the workflow calls `generate_final_output` and persists:

- final summary
- key learnings
- recommendations

The final step is still activity-based so provider failures can be handled with fallback logic without breaking workflow determinism.

## Design Tradeoffs

What this POC optimizes for:

- clear Temporal usage
- believable long-running behavior
- compact UI-readable persistence
- simple local setup
- cheap deterministic demos through `mock`

What it explicitly does not try to solve:

- real commerce integrations
- real outbound messaging
- multi-agent coordination
- vector retrieval or advanced memory systems
- production-grade auth or multitenancy

## Operational Notes

- Backend health alone is not enough; run creation also requires Temporal.
- The API can start, answer `/health`, and still fail to create runs if Temporal is unavailable.
- The frontend should be restarted whenever the backend proxy target changes.
- The seeded default supervisor is renamed in place across earlier local project names so old local databases do not accumulate duplicate default templates.
