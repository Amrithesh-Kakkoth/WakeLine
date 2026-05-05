from __future__ import annotations

from app.contracts import RunStateSnapshot, SupervisorSnapshot, SupervisorTurnInput, utcnow
from app.services.policy import build_safety_fallback, classify_wake


def make_turn_input() -> SupervisorTurnInput:
    snapshot = RunStateSnapshot(
        run_id="run-1",
        order_id="order-1",
        supervisor_id="sup-1",
        workflow_id="order:order-1",
        workflow_run_id=None,
        status="sleeping",
        order_state="created",
        order_context={},
        memory_summary="steady",
        last_decision_summary="idle",
        next_wake_at=None,
        paused_at=None,
    )
    supervisor = SupervisorSnapshot(
        supervisor_id="sup-1",
        name="Default",
        base_instruction="Monitor",
        available_actions=["create_internal_note"],
        default_wake_minutes=360,
        model_name=None,
        wake_aggressiveness="normal",
    )
    return SupervisorTurnInput(
        trigger="scheduled_wake",
        supervisor=supervisor,
        snapshot=snapshot,
        pending_events=[],
        recent_entries=[],
        now=utcnow(),
    )


def test_classify_wake_for_urgent_and_non_urgent_events() -> None:
    urgent, _ = classify_wake("payment_failed", "normal")
    calm, _ = classify_wake("payment_confirmed", "normal")
    aggressive, _ = classify_wake("shipment_created", "high")
    unknown, _ = classify_wake("mystery_event", "normal")

    assert urgent is True
    assert calm is False
    assert aggressive is True
    assert unknown is True


def test_build_safety_fallback_preserves_memory_and_creates_note() -> None:
    turn_input = make_turn_input()
    decision = build_safety_fallback(turn_input, "provider timeout")

    assert decision.updated_memory_summary == "steady"
    assert decision.actions[0].action == "create_internal_note"
    assert "provider timeout" in decision.actions[0].message

