from __future__ import annotations

import pytest

from app.services import runs as run_services


class FakeWorkflowHandle:
    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id
        self.signals: list[tuple[str, object]] = []
        self.run_id = "workflow-run-id"

    async def signal(self, name: str, payload: object) -> None:
        self.signals.append((name, payload))


class FakeTemporalClient:
    def __init__(self) -> None:
        self.started: list[tuple[str, object, str]] = []
        self.handles: dict[str, FakeWorkflowHandle] = {}

    async def start_workflow(self, workflow_run, payload, *, id: str, task_queue: str):
        handle = FakeWorkflowHandle(id)
        self.started.append((id, payload, task_queue))
        self.handles[id] = handle
        return handle

    def get_workflow_handle(self, workflow_id: str) -> FakeWorkflowHandle:
        return self.handles[workflow_id]


@pytest.fixture
def fake_temporal_client(monkeypatch: pytest.MonkeyPatch) -> FakeTemporalClient:
    client = FakeTemporalClient()

    async def _get_temporal_client() -> FakeTemporalClient:
        return client

    monkeypatch.setattr(run_services, "get_temporal_client", _get_temporal_client)
    return client


@pytest.mark.asyncio
async def test_supervisor_and_run_creation(api_client, fake_temporal_client: FakeTemporalClient) -> None:
    supervisors_response = await api_client.get("/api/supervisors")
    supervisors = supervisors_response.json()
    assert supervisors_response.status_code == 200
    assert len(supervisors) == 1

    created_supervisor = await api_client.post(
        "/api/supervisors",
        json={
            "name": "Refund Escalation Supervisor",
            "base_instruction": "Escalate refunds quickly.",
            "available_actions": [
                "message_fulfillment_team",
                "message_payments_team",
                "message_logistics_team",
                "message_customer",
                "create_internal_note",
            ],
            "default_wake_minutes": 60,
            "model_name": None,
            "wake_aggressiveness": "high",
        },
    )
    assert created_supervisor.status_code == 201

    run_response = await api_client.post(
        "/api/runs",
        json={
            "supervisor_id": supervisors[0]["id"],
            "order_id": "order-2001",
            "order_context": {"customer_name": "Aditi", "amount_usd": 149.99},
            "initial_instructions": ["Escalate delays quickly."],
        },
    )
    assert run_response.status_code == 201
    run = run_response.json()
    assert run["temporal_workflow_id"] == "order:order-2001"
    assert fake_temporal_client.started

    detail_response = await api_client.get(f"/api/runs/{run['id']}")
    assert detail_response.status_code == 200
    assert detail_response.json()["run"]["order_id"] == "order-2001"


@pytest.mark.asyncio
async def test_run_commands_are_forwarded_as_signals(api_client, fake_temporal_client: FakeTemporalClient) -> None:
    supervisors = (await api_client.get("/api/supervisors")).json()
    run = (
        await api_client.post(
            "/api/runs",
            json={
                "supervisor_id": supervisors[0]["id"],
                "order_id": "order-2002",
                "order_context": {"customer_name": "Sam"},
                "initial_instructions": [],
            },
        )
    ).json()

    await api_client.post(
        f"/api/runs/{run['id']}/events",
        json={"event_type": "payment_failed", "summary": "Card was declined.", "payload": {"attempt": 1}},
    )
    await api_client.post(
        f"/api/runs/{run['id']}/instructions",
        json={"instruction": "Do not message the customer without review."},
    )
    for command in ("interrupt", "pause", "resume", "terminate"):
        response = await api_client.post(f"/api/runs/{run['id']}/{command}", json={"reason": f"{command} reason"})
        assert response.status_code == 200

    handle = fake_temporal_client.get_workflow_handle("order:order-2002")
    signal_names = [name for name, _ in handle.signals]
    assert signal_names == [
        "ingest_event",
        "add_instruction",
        "interrupt",
        "pause",
        "resume",
        "terminate",
    ]

