from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.contracts import OrderEvent, RunStateSnapshot, SupervisorSnapshot, SupervisorTurnInput, utcnow_iso
from app.services.llm import SupervisorLLMService


def make_turn_input() -> SupervisorTurnInput:
    snapshot = RunStateSnapshot(
        run_id="run-1",
        order_id="order-1",
        supervisor_id="sup-1",
        workflow_id="order:order-1",
        workflow_run_id=None,
        status="running",
        order_state="created",
        order_context={"customer_name": "Aditi"},
        memory_summary="Memory",
        last_decision_summary="Initial",
        next_wake_at=None,
        paused_at=None,
        extra_instructions=["Escalate shipment delays immediately."],
    )
    supervisor = SupervisorSnapshot(
        supervisor_id="sup-1",
        name="Default",
        base_instruction="Monitor the order.",
        available_actions=["message_logistics_team", "create_internal_note"],
        default_wake_minutes=360,
        model_name=None,
        wake_aggressiveness="normal",
    )
    return SupervisorTurnInput(
        trigger="event:shipment_delayed",
        supervisor=supervisor,
        snapshot=snapshot,
        pending_events=[
            OrderEvent(
                event_type="shipment_delayed",
                summary="Carrier missed the promised handoff.",
                payload={"carrier": "MockCarrier"},
                created_at=utcnow_iso(),
            )
        ],
        recent_entries=[],
        now=utcnow_iso(),
    )


class FakeGroqCompletions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload = {
            "decision_summary": "Escalate the shipment delay to logistics.",
            "updated_memory_summary": "Shipment delay escalated. Waiting on logistics response.",
            "actions": [
                {
                    "action": "message_logistics_team",
                    "message": "Shipment delay detected. Please investigate the carrier issue.",
                },
                {
                    "action": "create_internal_note",
                    "message": "Supervisor escalated the shipment delay.",
                },
            ],
            "sleep_until": None,
            "sleep_for_seconds": 1800,
            "recommended_order_state": "shipment_delayed",
            "recommend_close": False,
        }
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
        )


@pytest.mark.asyncio
async def test_groq_provider_uses_structured_chat_completion() -> None:
    settings = Settings(llm_provider="groq", groq_api_key="test-key", groq_model="openai/gpt-oss-20b")
    service = SupervisorLLMService(settings)
    completions = FakeGroqCompletions()
    service._groq_client = SimpleNamespace(chat=SimpleNamespace(completions=completions))

    result = await service.decide(make_turn_input())

    assert result.provider_name == "groq"
    assert result.used_fallback is False
    assert result.decision.actions[0].action == "message_logistics_team"
    assert result.decision.sleep_for_seconds == 1800
    assert completions.calls[0]["response_format"]["json_schema"]["strict"] is True
    assert completions.calls[0]["model"] == "openai/gpt-oss-20b"
