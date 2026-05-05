from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


ACTION_NAMES = (
    "message_fulfillment_team",
    "message_payments_team",
    "message_logistics_team",
    "message_customer",
    "create_internal_note",
)

URGENT_EVENTS = {
    "payment_failed",
    "shipment_delayed",
    "refund_requested",
    "customer_message_received",
    "delivered",
    "no_update_for_n_hours",
}

TERMINAL_EVENTS = {"delivered"}

EVENT_ORDER_STATE = {
    "order_created": "created",
    "payment_confirmed": "payment_confirmed",
    "payment_failed": "payment_failed",
    "shipment_created": "shipment_created",
    "shipment_delayed": "shipment_delayed",
    "delivered": "delivered",
    "refund_requested": "refund_requested",
}

ACTIVE_RUN_STATUSES = {"starting", "running", "sleeping", "paused"}


def utcnow() -> datetime:
    return datetime.now(UTC)


def utcnow_iso() -> str:
    return utcnow().isoformat()


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class OrderEvent:
    event_type: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utcnow_iso)


@dataclass
class SupervisorSnapshot:
    supervisor_id: str
    name: str
    base_instruction: str
    available_actions: list[str]
    default_wake_minutes: int
    model_name: str | None
    wake_aggressiveness: str = "normal"


@dataclass
class WorkflowStartInput:
    run_id: str
    order_id: str
    workflow_id: str
    workflow_run_id: str | None
    supervisor: SupervisorSnapshot
    order_context: dict[str, Any]
    initial_instructions: list[str] = field(default_factory=list)
    initial_event: OrderEvent = field(default_factory=lambda: OrderEvent(event_type="order_created", summary="Order created"))
    max_workflow_age_hours: int = 24 * 14


@dataclass
class ActivityLogEntry:
    run_id: str
    entry_type: str
    subtype: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utcnow_iso)


@dataclass
class RunStateSnapshot:
    run_id: str
    order_id: str
    supervisor_id: str
    workflow_id: str
    workflow_run_id: str | None
    status: str
    order_state: str
    order_context: dict[str, Any]
    memory_summary: str
    last_decision_summary: str
    next_wake_at: str | None
    paused_at: str | None
    extra_instructions: list[str] = field(default_factory=list)
    final_summary: str | None = None
    final_learnings: str | None = None
    final_recommendations: str | None = None
    completed_at: str | None = None
    updated_at: str = field(default_factory=utcnow_iso)


@dataclass
class PersistRunStateInput:
    snapshot: RunStateSnapshot
    activity_entries: list[ActivityLogEntry] = field(default_factory=list)


@dataclass
class AgentActionInstruction:
    action: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SupervisorTurnInput:
    trigger: str
    supervisor: SupervisorSnapshot
    snapshot: RunStateSnapshot
    pending_events: list[OrderEvent]
    recent_entries: list[ActivityLogEntry]
    now: str


@dataclass
class AgentDecision:
    decision_summary: str
    updated_memory_summary: str
    actions: list[AgentActionInstruction] = field(default_factory=list)
    sleep_until: str | None = None
    sleep_for_seconds: int | None = None
    recommended_order_state: str | None = None
    recommend_close: bool = False


@dataclass
class AgentDecisionResult:
    decision: AgentDecision
    provider_name: str
    used_fallback: bool = False
    error_message: str | None = None


@dataclass
class ToolActionInput:
    run_id: str
    message: str
    created_at: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class FinalOutputInput:
    snapshot: RunStateSnapshot
    recent_entries: list[ActivityLogEntry]
    terminal_reason: str
    now: str


@dataclass
class FinalOutput:
    summary: str
    learnings: str
    recommendations: str


@dataclass
class WorkflowCommand:
    reason: str | None = None
    created_at: str = field(default_factory=utcnow_iso)


@dataclass
class ManualInstruction:
    instruction: str
    created_at: str = field(default_factory=utcnow_iso)
