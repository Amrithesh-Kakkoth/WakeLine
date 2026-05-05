# WakeLine

Long-running order supervision proof of concept built with Next.js, FastAPI, Temporal, PostgreSQL, and a pluggable LLM adapter.

## Overview

The system starts one durable Temporal workflow per order. That workflow:

- wakes on workflow start
- wakes on urgent incoming order events
- wakes on a scheduled review timer
- stores compact memory and a timeline
- executes mock business actions through activities
- sleeps until the next timer or signal
- produces final summary, learnings, and recommendations when the run ends

This is intentionally a small, believable POC rather than a production platform.

## Stack

- Frontend: Next.js App Router + Tailwind CSS
- Backend: FastAPI
- Workflow orchestration: Temporal Python SDK
- Persistence: PostgreSQL
- LLM provider modes:
  - `mock`
  - `groq`
  - `openai`

## Repo Layout

- [frontend](/Users/akente/Downloads/sageai/frontend): dashboard and run detail UI
- [backend](/Users/akente/Downloads/sageai/backend): API, Temporal workflow, activities, persistence
- [docs/architecture.md](/Users/akente/Downloads/sageai/docs/architecture.md): short architecture note
- [docker-compose.yml](/Users/akente/Downloads/sageai/docker-compose.yml): local PostgreSQL + Temporal stack

## Core Behavior

- One workflow per order, using workflow id `order:{order_id}`
- One product-facing run snapshot row in PostgreSQL per order run
- One unified activity log for:
  - incoming events
  - wake decisions
  - sleep decisions
  - manual instructions
  - business actions
  - final output

Required business actions:

- `message_fulfillment_team`
- `message_payments_team`
- `message_logistics_team`
- `message_customer`
- `create_internal_note`

These actions are mocked. They do not call external systems; they append activity records.

## Quick Start

### 1. Create environment config

```bash
cd /Users/akente/Downloads/sageai
cp .env.example .env
```

### 2. Start PostgreSQL and Temporal

```bash
docker compose up -d
```

Services exposed locally:

- PostgreSQL: `localhost:5432`
- Temporal frontend: `localhost:7233`
- Temporal UI: `http://localhost:8080`

### 3. Install backend dependencies

If you do not already have a virtualenv:

```bash
cd /Users/akente/Downloads/sageai/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

If you already created `venv` instead of `.venv`, use that path consistently.

### 4. Install frontend dependencies

```bash
cd /Users/akente/Downloads/sageai/frontend
npm install
```

### 5. Start the backend API

The frontend proxy is configured to target `127.0.0.1:8001` by default, so run the backend on port `8001`:

```bash
cd /Users/akente/Downloads/sageai/backend
source .venv/bin/activate
uvicorn app.main:app --port 8001
```

Health check:

- [http://127.0.0.1:8001/health](http://127.0.0.1:8001/health)

### 6. Start the Temporal worker

Use a second terminal:

```bash
cd /Users/akente/Downloads/sageai/backend
source .venv/bin/activate
python -m app.temporal.worker
```

The API can be healthy without the worker, but workflows will not progress correctly without it.

### 7. Start the frontend

Use a third terminal:

```bash
cd /Users/akente/Downloads/sageai/frontend
npm run dev
```

Open:

- App: [http://localhost:3000](http://localhost:3000)

## Frontend/Backend Connection Model

The frontend does not call the backend directly from the browser anymore.

Instead:

- Next.js proxies requests through `/backend-api/*`
- the rewrite target defaults to `http://127.0.0.1:8001/api`

This avoids browser CORS issues during local development.

If you change the backend URL, restart the frontend dev server so Next reloads the rewrite config.

## Environment Variables

Important variables from `.env`:

- `DATABASE_URL`: PostgreSQL connection string
- `TEMPORAL_HOST`: Temporal frontend address, default `localhost:7233`
- `TEMPORAL_NAMESPACE`: Temporal namespace, default `default`
- `TEMPORAL_TASK_QUEUE`: workflow/activity task queue
- `LLM_PROVIDER`: `mock`, `groq`, or `openai`
- `OPENAI_API_KEY`: only required for `openai`
- `OPENAI_MODEL`: OpenAI model override
- `GROQ_API_KEY`: only required for `groq`
- `GROQ_MODEL`: recommended starting model is `openai/gpt-oss-20b`
- `GROQ_BASE_URL`: defaults to `https://api.groq.com/openai/v1`
- `CORS_ORIGINS`: allowed browser origins for direct API calls

Frontend-related:

- `BACKEND_API_BASE_URL`: optional Next rewrite target override
- `NEXT_PUBLIC_API_BASE_URL`: fallback rewrite target source if `BACKEND_API_BASE_URL` is not set

## LLM Modes

### `mock`

Default mode. No external API key required.

Use this when you want:

- deterministic demo behavior
- no model cost
- a reliable local walkthrough

### `groq`

Use this if you do not have OpenAI credits.

Example `.env` values:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-20b
GROQ_BASE_URL=https://api.groq.com/openai/v1
```

### `openai`

Example `.env` values:

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-5-mini
```

## Demo Walkthrough

1. Open [http://localhost:3000](http://localhost:3000).
2. Use the seeded `Default WakeLine` or create a new template.
3. Start a run with a fresh `Order ID`.
4. Open the run detail page.
5. Inject events:
   - `payment_confirmed`
   - `shipment_created`
   - `shipment_delayed`
   - `payment_failed`
   - `refund_requested`
   - `delivered`
6. Add a live instruction.
7. Use `pause`, `resume`, `interrupt`, or `terminate`.
8. Inspect:
   - memory summary
   - next wake time
   - activity timeline
   - final summary
   - learnings
   - recommendations

## API Surface

Implemented endpoints:

- `POST /api/supervisors`
- `GET /api/supervisors`
- `GET /api/supervisors/{id}`
- `POST /api/runs`
- `GET /api/runs`
- `GET /api/runs/{run_id}`
- `POST /api/runs/{run_id}/events`
- `POST /api/runs/{run_id}/instructions`
- `POST /api/runs/{run_id}/interrupt`
- `POST /api/runs/{run_id}/pause`
- `POST /api/runs/{run_id}/resume`
- `POST /api/runs/{run_id}/terminate`

## Common Local Issues

### Backend health is OK, but `Start Order Run` fails

Run creation is the first step that needs Temporal, not just FastAPI.

Check:

- Temporal is running on `localhost:7233`
- the Temporal worker process is running

### `A run already exists for this order`

This is expected behavior.

The workflow id is derived from the order id:

```text
order:{order_id}
```

So this POC enforces a single workflow identity per order id. Use a fresh order id such as:

- `order-2001`
- `order-demo-2`
- `order-5007`

### The dashboard shows `Internal Server Error`

The most common reasons are:

- duplicate order id
- Temporal not running
- worker not running

Look at the backend terminal for the actual exception when you click `Start Order Run`.

### The browser shows a generic network error

Usually one of:

- frontend dev server needs restart
- backend is not running on `127.0.0.1:8001`
- stale Next.js dev output

Recommended recovery:

```bash
cd /Users/akente/Downloads/sageai/frontend
npm run dev
```

If needed, restart the backend too.

### Node 25 / `localStorage` dev-server issues

The frontend scripts disable Node's experimental web storage API automatically because Node 25 can expose a broken server-side `localStorage`.

### Stale `.next` chunks or missing module errors

The frontend scripts remove `.next` before `dev` and `build` automatically.

## Tests

Backend:

```bash
cd /Users/akente/Downloads/sageai/backend
source .venv/bin/activate
pytest -q
```

Frontend production build:

```bash
cd /Users/akente/Downloads/sageai/frontend
npm run build
```

## Architecture Summary

- FastAPI is the control plane
- Temporal owns long-running workflow behavior
- PostgreSQL is the UI/read-model source of truth
- activities call the LLM adapter and append activity records
- the workflow decides when to wake, act, persist, and sleep again

For the short architecture note, see [docs/architecture.md](/Users/akente/Downloads/sageai/docs/architecture.md).

## Notes

- Default provider is `mock`, so the app can run with no external model access.
- The UI polls instead of using websockets.
- The workflow is completed by workflow-owned rules, not just because the model wants to stop.
- Because a real API key was pasted during testing, rotate that key before using this repo beyond local experiments.
