from __future__ import annotations

from dataclasses import asdict
from temporalio import activity
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.contracts import (
    ACTION_NAMES,
    ActivityLogEntry,
    AgentDecisionResult,
    FinalOutput,
    FinalOutputInput,
    PersistRunStateInput,
    SupervisorTurnInput,
    ToolActionInput,
    parse_iso_datetime,
    utcnow,
)
from app.models import ActivityLogModel, OrderRunModel
from app.services.llm import SupervisorLLMService


class SupervisorActivities:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], settings: Settings) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.llm_service = SupervisorLLMService(settings)

    @activity.defn(name="run_supervisor_turn")
    async def run_supervisor_turn(self, turn_input: SupervisorTurnInput) -> AgentDecisionResult:
        return await self.llm_service.decide(turn_input)

    @activity.defn(name="generate_final_output")
    async def generate_final_output(self, final_input: FinalOutputInput) -> FinalOutput:
        return await self.llm_service.final_output(final_input)

    @activity.defn(name="persist_run_state")
    async def persist_run_state(self, persist_input: PersistRunStateInput) -> None:
        async with self.session_factory() as session:
            run = await session.scalar(select(OrderRunModel).where(OrderRunModel.id == persist_input.snapshot.run_id))
            if run is None:
                return
            run.status = persist_input.snapshot.status
            run.order_state = persist_input.snapshot.order_state
            run.order_context_json = persist_input.snapshot.order_context
            run.memory_summary = persist_input.snapshot.memory_summary
            run.last_decision_summary = persist_input.snapshot.last_decision_summary
            run.next_wake_at = parse_iso_datetime(persist_input.snapshot.next_wake_at)
            run.paused_at = parse_iso_datetime(persist_input.snapshot.paused_at)
            run.extra_instructions_json = persist_input.snapshot.extra_instructions
            run.final_summary = persist_input.snapshot.final_summary
            run.final_learnings = persist_input.snapshot.final_learnings
            run.final_recommendations = persist_input.snapshot.final_recommendations
            run.completed_at = parse_iso_datetime(persist_input.snapshot.completed_at)
            run.temporal_run_id = persist_input.snapshot.workflow_run_id
            run.updated_at = parse_iso_datetime(persist_input.snapshot.updated_at) or utcnow()
            for entry in persist_input.activity_entries:
                session.add(
                    ActivityLogModel(
                        run_id=entry.run_id,
                        entry_type=entry.entry_type,
                        subtype=entry.subtype,
                        summary=entry.summary,
                        payload_json=entry.payload,
                        created_at=parse_iso_datetime(entry.created_at) or utcnow(),
                    )
                )
            await session.commit()

    @activity.defn(name="message_fulfillment_team")
    async def message_fulfillment_team(self, payload: ToolActionInput) -> ActivityLogEntry:
        return await self._store_action("message_fulfillment_team", payload)

    @activity.defn(name="message_payments_team")
    async def message_payments_team(self, payload: ToolActionInput) -> ActivityLogEntry:
        return await self._store_action("message_payments_team", payload)

    @activity.defn(name="message_logistics_team")
    async def message_logistics_team(self, payload: ToolActionInput) -> ActivityLogEntry:
        return await self._store_action("message_logistics_team", payload)

    @activity.defn(name="message_customer")
    async def message_customer(self, payload: ToolActionInput) -> ActivityLogEntry:
        return await self._store_action("message_customer", payload)

    @activity.defn(name="create_internal_note")
    async def create_internal_note(self, payload: ToolActionInput) -> ActivityLogEntry:
        return await self._store_action("create_internal_note", payload)

    async def _store_action(self, action_name: str, payload: ToolActionInput) -> ActivityLogEntry:
        if action_name not in ACTION_NAMES:
            raise ValueError(f"Unsupported action: {action_name}")
        entry = ActivityLogEntry(
            run_id=payload.run_id,
            entry_type="action",
            subtype=action_name,
            summary=payload.message,
            payload=payload.metadata,
            created_at=payload.created_at,
        )
        async with self.session_factory() as session:
            session.add(
                ActivityLogModel(
                    run_id=entry.run_id,
                    entry_type=entry.entry_type,
                    subtype=entry.subtype,
                    summary=entry.summary,
                    payload_json=entry.payload,
                    created_at=parse_iso_datetime(entry.created_at) or utcnow(),
                )
            )
            await session.commit()
        activity.logger.info("stored action", extra={"action": action_name, "payload": asdict(payload)})
        return entry
