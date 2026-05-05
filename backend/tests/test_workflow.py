from __future__ import annotations

from datetime import timedelta

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from app.contracts import (
    ActivityLogEntry,
    AgentActionInstruction,
    AgentDecision,
    AgentDecisionResult,
    FinalOutput,
    OrderEvent,
    PersistRunStateInput,
    SupervisorSnapshot,
    SupervisorTurnInput,
    ToolActionInput,
    WorkflowCommand,
    WorkflowStartInput,
)
from app.temporal.workflow import OrderSupervisorWorkflow


class RecordingActivities:
    def __init__(self) -> None:
        self.turn_triggers: list[str] = []
        self.persist_calls: list[PersistRunStateInput] = []
        self.actions: list[str] = []

    @activity.defn(name="run_supervisor_turn")
    async def run_supervisor_turn(self, turn_input: SupervisorTurnInput) -> AgentDecisionResult:
        self.turn_triggers.append(turn_input.trigger)
        pending_types = [event.event_type for event in turn_input.pending_events]
        if "shipment_delayed" in pending_types:
            return AgentDecisionResult(
                decision=AgentDecision(
                    decision_summary="Escalate the shipment delay.",
                    updated_memory_summary="Delay was escalated.",
                    actions=[
                        AgentActionInstruction(
                            action="create_internal_note",
                            message="Escalated the shipment delay.",
                        )
                    ],
                    sleep_for_seconds=300,
                    recommended_order_state="shipment_delayed",
                    recommend_close=False,
                ),
                provider_name="mock",
            )
        if "delivered" in pending_types:
            return AgentDecisionResult(
                decision=AgentDecision(
                    decision_summary="Delivery confirmed.",
                    updated_memory_summary="Order delivered.",
                    actions=[],
                    sleep_for_seconds=300,
                    recommended_order_state="delivered",
                    recommend_close=True,
                ),
                provider_name="mock",
            )
        return AgentDecisionResult(
            decision=AgentDecision(
                decision_summary="Monitor the order.",
                updated_memory_summary="Monitoring.",
                actions=[],
                sleep_for_seconds=300,
                recommended_order_state=turn_input.snapshot.order_state,
                recommend_close=False,
            ),
            provider_name="mock",
        )

    @activity.defn(name="persist_run_state")
    async def persist_run_state(self, payload: PersistRunStateInput) -> None:
        self.persist_calls.append(payload)

    @activity.defn(name="generate_final_output")
    async def generate_final_output(self, _payload) -> FinalOutput:
        return FinalOutput(
            summary="Final summary",
            learnings="Key learning",
            recommendations="Recommendation",
        )

    @activity.defn(name="create_internal_note")
    async def create_internal_note(self, payload: ToolActionInput) -> ActivityLogEntry:
        self.actions.append(payload.message)
        return ActivityLogEntry(
            run_id=payload.run_id,
            entry_type="action",
            subtype="create_internal_note",
            summary=payload.message,
            payload=payload.metadata,
            created_at=payload.created_at,
        )


@pytest.mark.asyncio
async def test_workflow_wakes_on_start_urgent_signal_and_scheduled_timer() -> None:
    activities = RecordingActivities()
    supervisor = SupervisorSnapshot(
        supervisor_id="sup-1",
        name="Default",
        base_instruction="Monitor",
        available_actions=["create_internal_note"],
        default_wake_minutes=60,
        model_name=None,
        wake_aggressiveness="normal",
    )
    workflow_input = WorkflowStartInput(
        run_id="run-1",
        order_id="order-1",
        workflow_id="order:order-1",
        workflow_run_id=None,
        supervisor=supervisor,
        order_context={"customer_name": "Aditi"},
        initial_instructions=[],
        initial_event=OrderEvent(event_type="order_created", summary="Order created"),
        max_workflow_age_hours=24,
    )

    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test-queue",
            workflows=[OrderSupervisorWorkflow],
            activities=[
                activities.run_supervisor_turn,
                activities.persist_run_state,
                activities.generate_final_output,
                activities.create_internal_note,
            ],
        ):
            handle = await env.client.start_workflow(
                OrderSupervisorWorkflow.run,
                workflow_input,
                id="order:order-1",
                task_queue="test-queue",
            )

            await env.sleep(timedelta(seconds=1))
            assert activities.turn_triggers == ["workflow_start"]

            await handle.signal("ingest_event", OrderEvent(event_type="payment_confirmed", summary="Payment okay"))
            await env.sleep(timedelta(seconds=1))
            assert activities.turn_triggers == ["workflow_start"]

            await env.sleep(timedelta(minutes=5, seconds=1))
            assert activities.turn_triggers[-1] == "scheduled_wake"

            await handle.signal("ingest_event", OrderEvent(event_type="shipment_delayed", summary="Carrier issue"))
            await env.sleep(timedelta(seconds=1))
            assert "event:shipment_delayed" in activities.turn_triggers
            assert activities.actions == ["Escalated the shipment delay."]

            await handle.signal("ingest_event", OrderEvent(event_type="delivered", summary="Delivered"))
            result = await handle.result()
            assert result["final_summary"] == "Final summary"


@pytest.mark.asyncio
async def test_workflow_respects_pause_resume_and_manual_terminate() -> None:
    activities = RecordingActivities()
    supervisor = SupervisorSnapshot(
        supervisor_id="sup-1",
        name="Default",
        base_instruction="Monitor",
        available_actions=["create_internal_note"],
        default_wake_minutes=60,
        model_name=None,
        wake_aggressiveness="normal",
    )
    workflow_input = WorkflowStartInput(
        run_id="run-2",
        order_id="order-2",
        workflow_id="order:order-2",
        workflow_run_id=None,
        supervisor=supervisor,
        order_context={"customer_name": "Sam"},
        initial_instructions=[],
        initial_event=OrderEvent(event_type="order_created", summary="Order created"),
        max_workflow_age_hours=24,
    )

    async with await WorkflowEnvironment.start_time_skipping() as env:
        async with Worker(
            env.client,
            task_queue="test-queue-2",
            workflows=[OrderSupervisorWorkflow],
            activities=[
                activities.run_supervisor_turn,
                activities.persist_run_state,
                activities.generate_final_output,
                activities.create_internal_note,
            ],
        ):
            handle = await env.client.start_workflow(
                OrderSupervisorWorkflow.run,
                workflow_input,
                id="order:order-2",
                task_queue="test-queue-2",
            )
            await env.sleep(timedelta(seconds=1))
            await handle.signal("pause", WorkflowCommand(reason="pause"))
            await handle.signal("ingest_event", OrderEvent(event_type="shipment_delayed", summary="Delay"))
            await env.sleep(timedelta(seconds=1))
            assert activities.turn_triggers == ["workflow_start"]

            await handle.signal("resume", WorkflowCommand(reason="resume"))
            await env.sleep(timedelta(seconds=1))
            assert "resume" in activities.turn_triggers

            await handle.signal("terminate", WorkflowCommand(reason="manual stop"))
            result = await handle.result()
            assert result["terminal_reason"] == "manual stop"
