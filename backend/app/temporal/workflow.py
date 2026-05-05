from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.contracts import (
    ACTION_NAMES,
    ActivityLogEntry,
    AgentDecision,
    AgentDecisionResult,
    FinalOutput,
    FinalOutputInput,
    ManualInstruction,
    OrderEvent,
    PersistRunStateInput,
    RunStateSnapshot,
    SupervisorTurnInput,
    ToolActionInput,
    WorkflowCommand,
    WorkflowStartInput,
    parse_iso_datetime,
)
from app.services.policy import apply_event_order_state, build_safety_fallback, classify_wake, is_terminal_event


@workflow.defn(name="order_supervisor")
class OrderSupervisorWorkflow:
    def __init__(self) -> None:
        self.input: WorkflowStartInput | None = None
        self.status = "starting"
        self.order_state = "created"
        self.memory_summary = ""
        self.last_decision_summary = ""
        self.next_wake_at = None
        self.paused_at = None
        self.extra_instructions: list[str] = []
        self.pending_events: list[OrderEvent] = []
        self.recent_entries: list[ActivityLogEntry] = []
        self._pending_entries: list[ActivityLogEntry] = []
        self._pending_trigger: str | None = None
        self._paused = False
        self._manual_termination_reason: str | None = None
        self._terminal_reason: str | None = None
        self._final_output: FinalOutput | None = None
        self._state_dirty = False
        self._revision = 0

    @workflow.run
    async def run(self, input_data: WorkflowStartInput) -> dict[str, str | None]:
        self.input = input_data
        self.status = "running"
        self.order_state = "created"
        self.memory_summary = "Order created. Initial review pending."
        self.last_decision_summary = "Workflow started."
        self.extra_instructions = list(input_data.initial_instructions)
        self.pending_events = [input_data.initial_event]
        self._pending_trigger = "workflow_start"
        self._append_entry("system", "workflow_started", f"Workflow started for order {input_data.order_id}.")
        self._append_entry(
            "event",
            input_data.initial_event.event_type,
            input_data.initial_event.summary,
            input_data.initial_event.payload,
            created_at=input_data.initial_event.created_at,
        )

        while True:
            if self._should_finalize():
                return await self._finalize_workflow()
            if self._pending_trigger and not self._paused:
                trigger = self._pending_trigger
                self._pending_trigger = None
                await self._run_supervisor_cycle(trigger)
                continue
            if self._pending_entries or self._state_dirty:
                await self._flush_state()
                continue
            await self._wait_for_next_change()

    @workflow.signal(name="ingest_event")
    def ingest_event(self, event: OrderEvent) -> None:
        self.pending_events.append(event)
        self.order_state = apply_event_order_state(self.order_state, event.event_type)
        self._append_entry("event", event.event_type, event.summary, event.payload, created_at=event.created_at)
        wake_now, reason = classify_wake(event.event_type, self._supervisor.wake_aggressiveness)
        self._append_entry(
            "system",
            "wake_policy",
            f"Wake policy checked {event.event_type}: {'wake now' if wake_now else 'stay asleep'}.",
            {"reason": reason, "event_type": event.event_type},
            created_at=event.created_at,
        )
        if is_terminal_event(event.event_type):
            self._terminal_reason = f"terminal_event:{event.event_type}"
            if not self._paused:
                self._pending_trigger = f"terminal_event:{event.event_type}"
        elif wake_now and not self._paused:
            self._pending_trigger = f"event:{event.event_type}"
            self.status = "running"

    @workflow.signal(name="add_instruction")
    def add_instruction(self, instruction: ManualInstruction) -> None:
        self.extra_instructions.append(instruction.instruction)
        self._append_entry(
            "instruction",
            "manual_instruction",
            instruction.instruction,
            created_at=instruction.created_at,
        )
        if not self._paused:
            self._pending_trigger = "manual_instruction"
            self.status = "running"

    @workflow.signal(name="interrupt")
    def interrupt(self, command: WorkflowCommand) -> None:
        self._append_entry("system", "interrupt", command.reason or "Manual interrupt received.", created_at=command.created_at)
        if not self._paused:
            self._pending_trigger = "interrupt"
            self.status = "running"

    @workflow.signal(name="pause")
    def pause(self, command: WorkflowCommand) -> None:
        self._paused = True
        self.status = "paused"
        self.paused_at = command.created_at
        self._append_entry("system", "pause", command.reason or "Run paused from UI.", created_at=command.created_at)

    @workflow.signal(name="resume")
    def resume(self, command: WorkflowCommand) -> None:
        self._paused = False
        self.status = "running"
        self.paused_at = None
        self._append_entry("system", "resume", command.reason or "Run resumed from UI.", created_at=command.created_at)
        self._pending_trigger = "resume"

    @workflow.signal(name="terminate")
    def terminate(self, command: WorkflowCommand) -> None:
        self._manual_termination_reason = command.reason or "manual_terminate"
        self._append_entry("system", "terminate", self._manual_termination_reason, created_at=command.created_at)

    @property
    def _supervisor(self):
        assert self.input is not None
        return self.input.supervisor

    def _should_finalize(self) -> bool:
        if self._manual_termination_reason:
            return True
        if self._terminal_reason and not self.pending_events:
            return True
        if self.input is None:
            return False
        max_age_limit = workflow.info().start_time + timedelta(hours=self.input.max_workflow_age_hours)
        return workflow.now() >= max_age_limit

    async def _run_supervisor_cycle(self, trigger: str) -> None:
        assert self.input is not None
        self.status = "running"
        self._append_entry("system", "wake", f"Supervisor woke because {trigger}.")
        processed_count = len(self.pending_events)
        turn_input = SupervisorTurnInput(
            trigger=trigger,
            supervisor=self.input.supervisor,
            snapshot=self._snapshot(),
            pending_events=self.pending_events[:processed_count],
            recent_entries=self.recent_entries[-25:],
            now=workflow.now().isoformat(),
        )
        try:
            result: AgentDecisionResult = await workflow.execute_activity(
                "run_supervisor_turn",
                turn_input,
                result_type=AgentDecisionResult,
                start_to_close_timeout=timedelta(seconds=90),
                retry_policy=RetryPolicy(maximum_attempts=1),
            )
        except Exception as exc:  # noqa: BLE001
            fallback = build_safety_fallback(turn_input, str(exc))
            result = AgentDecisionResult(
                decision=fallback,
                provider_name="workflow_fallback",
                used_fallback=True,
                error_message=str(exc),
            )
        decision = result.decision
        self.pending_events = self.pending_events[processed_count:]
        self._apply_decision(decision, result)
        await self._run_actions(decision)

    async def _run_actions(self, decision: AgentDecision) -> None:
        for action in decision.actions:
            if action.action not in ACTION_NAMES:
                continue
            entry: ActivityLogEntry = await workflow.execute_activity(
                action.action,
                ToolActionInput(
                    run_id=self.input.run_id,
                    message=action.message,
                    metadata=action.metadata,
                    created_at=workflow.now().isoformat(),
                ),
                result_type=ActivityLogEntry,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=RetryPolicy(maximum_attempts=2),
            )
            self._record_recent_entry(entry)

    def _apply_decision(self, decision: AgentDecision, result: AgentDecisionResult) -> None:
        self.memory_summary = decision.updated_memory_summary or self.memory_summary
        self.last_decision_summary = decision.decision_summary
        if result.used_fallback:
            self.last_decision_summary = f"{self.last_decision_summary} (fallback)"
        if decision.recommended_order_state:
            self.order_state = decision.recommended_order_state
        self._append_entry(
            "system",
            "agent_decision",
            decision.decision_summary,
            {
                "provider": result.provider_name,
                "used_fallback": result.used_fallback,
                "recommend_close": decision.recommend_close,
            },
        )
        self._append_entry(
            "system",
            "memory_refresh",
            "Updated compact memory summary.",
            {"memory_summary": self.memory_summary},
        )
        self.next_wake_at = self._resolve_next_wake(decision)
        self.status = "sleeping" if not self._paused else "paused"
        self._append_entry(
            "system",
            "sleep_decision",
            f"Supervisor sleeping until {self.next_wake_at.isoformat()}.",
            {"next_wake_at": self.next_wake_at.isoformat()},
        )
        if decision.recommend_close:
            self._append_entry(
                "system",
                "close_recommendation",
                "Agent recommended closure, waiting for workflow-owned completion rules.",
            )

    def _resolve_next_wake(self, decision: AgentDecision):
        if decision.sleep_until:
            parsed = parse_iso_datetime(decision.sleep_until)
            if parsed is not None:
                return parsed
        if decision.sleep_for_seconds:
            return workflow.now() + timedelta(seconds=max(decision.sleep_for_seconds, 60))
        return workflow.now() + timedelta(minutes=max(self._supervisor.default_wake_minutes, 5))

    async def _flush_state(self) -> None:
        assert self.input is not None
        count = len(self._pending_entries)
        entries = self._pending_entries[:count]
        revision = self._revision
        await workflow.execute_activity(
            "persist_run_state",
            PersistRunStateInput(snapshot=self._snapshot(), activity_entries=entries),
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=3),
        )
        self._pending_entries = self._pending_entries[count:]
        if self._revision == revision:
            self._state_dirty = False

    async def _wait_for_next_change(self) -> None:
        timeout, timeout_reason = self._next_timeout()
        predicate = lambda: bool(self._pending_entries or (self._pending_trigger and not self._paused) or self._manual_termination_reason or self._terminal_reason)
        if timeout is None:
            await workflow.wait_condition(predicate)
            return
        try:
            await workflow.wait_condition(predicate, timeout=timeout, timeout_summary=timeout_reason)
        except asyncio.TimeoutError:
            if timeout_reason == "scheduled_wake" and not self._paused:
                self._append_entry("system", "scheduled_wake", "Scheduled wake-up reached.")
                self._pending_trigger = "scheduled_wake"
                self.status = "running"
            elif timeout_reason == "max_age":
                self._manual_termination_reason = "max_age_reached"
                self._append_entry("system", "max_age", "Workflow reached max age and will finish.")

    def _next_timeout(self) -> tuple[timedelta | None, str | None]:
        assert self.input is not None
        candidates: list[tuple[str, timedelta]] = []
        now = workflow.now()
        max_age_limit = workflow.info().start_time + timedelta(hours=self.input.max_workflow_age_hours)
        candidates.append(("max_age", max(max_age_limit - now, timedelta(seconds=0))))
        if self.next_wake_at and not self._paused:
            candidates.append(("scheduled_wake", max(self.next_wake_at - now, timedelta(seconds=0))))
        if not candidates:
            return None, None
        reason, timeout = min(candidates, key=lambda item: item[1].total_seconds())
        return timeout, reason

    async def _finalize_workflow(self) -> dict[str, str | None]:
        assert self.input is not None
        terminal_reason = self._manual_termination_reason or self._terminal_reason or "max_age_reached"
        self.status = "terminated" if self._manual_termination_reason else "completed"
        self.next_wake_at = None
        final_output: FinalOutput = await workflow.execute_activity(
            "generate_final_output",
            FinalOutputInput(
                snapshot=self._snapshot(),
                recent_entries=self.recent_entries[-25:],
                terminal_reason=terminal_reason,
                now=workflow.now().isoformat(),
            ),
            result_type=FinalOutput,
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        self._final_output = final_output
        self._append_entry("final_output", "final_summary", final_output.summary)
        self._append_entry("final_output", "final_learnings", final_output.learnings)
        self._append_entry("final_output", "final_recommendations", final_output.recommendations)
        await self._flush_state()
        return {
            "run_id": self.input.run_id,
            "terminal_reason": terminal_reason,
            "final_summary": final_output.summary,
        }

    def _snapshot(self) -> RunStateSnapshot:
        assert self.input is not None
        completed_at = workflow.now() if self.status in {"completed", "terminated"} else None
        return RunStateSnapshot(
            run_id=self.input.run_id,
            order_id=self.input.order_id,
            supervisor_id=self.input.supervisor.supervisor_id,
            workflow_id=self.input.workflow_id,
            workflow_run_id=self.input.workflow_run_id,
            status=self.status,
            order_state=self.order_state,
            order_context=self.input.order_context,
            memory_summary=self.memory_summary,
            last_decision_summary=self.last_decision_summary,
            next_wake_at=self.next_wake_at.isoformat() if self.next_wake_at else None,
            paused_at=self.paused_at,
            extra_instructions=list(self.extra_instructions),
            final_summary=self._final_output.summary if self._final_output else None,
            final_learnings=self._final_output.learnings if self._final_output else None,
            final_recommendations=self._final_output.recommendations if self._final_output else None,
            completed_at=completed_at.isoformat() if completed_at else None,
            updated_at=workflow.now().isoformat(),
        )

    def _append_entry(
        self,
        entry_type: str,
        subtype: str,
        summary: str,
        payload: dict | None = None,
        *,
        created_at=None,
    ) -> None:
        assert self.input is not None
        entry = ActivityLogEntry(
            run_id=self.input.run_id,
            entry_type=entry_type,
            subtype=subtype,
            summary=summary,
            payload=payload or {},
            created_at=created_at or workflow.now().isoformat(),
        )
        self._pending_entries.append(entry)
        self._record_recent_entry(entry)
        self._revision += 1
        self._state_dirty = True

    def _record_recent_entry(self, entry: ActivityLogEntry) -> None:
        self.recent_entries.append(entry)
        if len(self.recent_entries) > 25:
            self.recent_entries = self.recent_entries[-25:]
