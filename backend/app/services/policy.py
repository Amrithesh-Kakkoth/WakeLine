from __future__ import annotations

from datetime import timedelta

from app.contracts import (
    ACTION_NAMES,
    AgentActionInstruction,
    AgentDecision,
    EVENT_ORDER_STATE,
    FinalOutput,
    FinalOutputInput,
    SupervisorTurnInput,
    TERMINAL_EVENTS,
    URGENT_EVENTS,
)


def classify_wake(event_type: str, aggressiveness: str) -> tuple[bool, str]:
    normalized = event_type.strip().lower()
    if normalized in URGENT_EVENTS:
        return True, f"{normalized} is always urgent"
    if normalized not in EVENT_ORDER_STATE and normalized not in {"order_created"}:
        return True, f"{normalized} is unknown"
    if aggressiveness == "high" and normalized in {"payment_confirmed", "shipment_created"}:
        return True, f"{normalized} wakes on high aggressiveness"
    return False, f"{normalized} can wait for the scheduled review"


def apply_event_order_state(current_state: str, event_type: str) -> str:
    return EVENT_ORDER_STATE.get(event_type, current_state)


def is_terminal_event(event_type: str) -> bool:
    return event_type in TERMINAL_EVENTS


def compute_sleep_deadline(
    turn_input: SupervisorTurnInput,
    decision: AgentDecision,
) -> timedelta:
    if decision.sleep_for_seconds:
        return timedelta(seconds=max(decision.sleep_for_seconds, 60))
    return timedelta(minutes=max(turn_input.supervisor.default_wake_minutes, 5))


def build_mock_decision(turn_input: SupervisorTurnInput) -> AgentDecision:
    event_types = [event.event_type for event in turn_input.pending_events]
    latest = event_types[-1] if event_types else "scheduled_wake"
    order_state = turn_input.snapshot.order_state
    actions: list[AgentActionInstruction] = []
    summary = "No intervention needed."

    if latest == "payment_failed":
        order_state = "payment_failed"
        summary = "Payment failed. Notify the payments team and log the issue."
        actions = [
            AgentActionInstruction(
                action="message_payments_team",
                message="Payment failed for this order. Please investigate and confirm next steps.",
            ),
            AgentActionInstruction(
                action="create_internal_note",
                message="Supervisor noticed a payment failure and alerted the payments team.",
            ),
        ]
        sleep_for_seconds = 60 * 60
    elif latest == "shipment_delayed":
        order_state = "shipment_delayed"
        summary = "Shipment is delayed. Notify logistics and record the situation."
        actions = [
            AgentActionInstruction(
                action="message_logistics_team",
                message="Shipment delay detected. Please review the carrier status and recovery options.",
            ),
            AgentActionInstruction(
                action="create_internal_note",
                message="Supervisor escalated the shipment delay to logistics.",
            ),
        ]
        sleep_for_seconds = 2 * 60 * 60
    elif latest == "refund_requested":
        order_state = "refund_requested"
        summary = "Customer requested a refund. Add a note and acknowledge the situation."
        actions = [
            AgentActionInstruction(
                action="create_internal_note",
                message="Refund requested. Human review is likely required before next customer contact.",
            ),
            AgentActionInstruction(
                action="message_customer",
                message="We received your refund request and the team is reviewing the order.",
            ),
        ]
        sleep_for_seconds = 60 * 60
    elif latest == "customer_message_received":
        summary = "Customer sent a message. Acknowledge it and keep a trace."
        actions = [
            AgentActionInstruction(
                action="message_customer",
                message="Thanks for the update. The team is reviewing your order and will follow up if action is needed.",
            ),
            AgentActionInstruction(
                action="create_internal_note",
                message="Supervisor logged the incoming customer message for follow-up.",
            ),
        ]
        sleep_for_seconds = 60 * 60
    elif latest == "payment_confirmed":
        order_state = "payment_confirmed"
        summary = "Payment is confirmed. No immediate escalation is required."
        actions = [
            AgentActionInstruction(
                action="create_internal_note",
                message="Payment confirmed. Waiting for fulfillment progress.",
            ),
        ]
        sleep_for_seconds = 4 * 60 * 60
    elif latest == "shipment_created":
        order_state = "shipment_created"
        summary = "Shipment was created. No intervention is required right now."
        actions = [
            AgentActionInstruction(
                action="create_internal_note",
                message="Shipment created. Monitoring for delivery or delay events.",
            ),
        ]
        sleep_for_seconds = 6 * 60 * 60
    elif latest == "delivered":
        order_state = "delivered"
        summary = "Order delivered. Capture the outcome and prepare for closure."
        actions = [
            AgentActionInstruction(
                action="create_internal_note",
                message="Order delivered successfully. Final summary can be produced.",
            ),
        ]
        sleep_for_seconds = 30 * 60
    else:
        summary = f"Reviewed trigger {turn_input.trigger}. Continue monitoring."
        actions = [
            AgentActionInstruction(
                action="create_internal_note",
                message=f"Supervisor reviewed {latest} and chose to keep monitoring.",
            ),
        ]
        sleep_for_seconds = max(turn_input.supervisor.default_wake_minutes, 5) * 60

    memory = (
        f"Order state: {order_state}. "
        f"Last trigger: {latest}. "
        f"Instructions count: {len(turn_input.snapshot.extra_instructions)}."
    )
    return AgentDecision(
        decision_summary=summary,
        updated_memory_summary=memory,
        actions=[action for action in actions if action.action in ACTION_NAMES],
        sleep_for_seconds=sleep_for_seconds,
        recommended_order_state=order_state,
        recommend_close=latest == "delivered",
    )


def build_safety_fallback(turn_input: SupervisorTurnInput, error_message: str) -> AgentDecision:
    return AgentDecision(
        decision_summary="LLM output was unavailable. Logged a safety note and deferred to the default wake interval.",
        updated_memory_summary=turn_input.snapshot.memory_summary,
        actions=[
            AgentActionInstruction(
                action="create_internal_note",
                message=f"Supervisor fell back to safety mode: {error_message}",
            )
        ],
        sleep_for_seconds=max(turn_input.supervisor.default_wake_minutes, 5) * 60,
        recommended_order_state=turn_input.snapshot.order_state,
        recommend_close=False,
    )


def build_final_output_fallback(final_input: FinalOutputInput) -> FinalOutput:
    recent = ", ".join(entry.subtype for entry in final_input.recent_entries[-5:]) or "no recent activity"
    summary = (
        f"Run ended because {final_input.terminal_reason}. "
        f"Final order state was {final_input.snapshot.order_state}."
    )
    learnings = f"Recent timeline highlights: {recent}."
    recommendations = "Keep the wake policy simple and review unknown events immediately."
    return FinalOutput(summary=summary, learnings=learnings, recommendations=recommendations)

