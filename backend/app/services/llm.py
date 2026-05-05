from __future__ import annotations

import asyncio
import json
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, Field

from app.config import Settings
from app.contracts import (
    ACTION_NAMES,
    AgentActionInstruction,
    AgentDecision,
    AgentDecisionResult,
    FinalOutput,
    FinalOutputInput,
    SupervisorTurnInput,
)
from app.services.policy import build_final_output_fallback, build_mock_decision, build_safety_fallback


class StructuredAction(BaseModel):
    action: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class StructuredDecision(BaseModel):
    decision_summary: str
    updated_memory_summary: str
    actions: list[StructuredAction] = Field(default_factory=list)
    sleep_until: str | None = None
    sleep_for_seconds: int | None = None
    recommended_order_state: str | None = None
    recommend_close: bool = False


class StructuredFinalOutput(BaseModel):
    summary: str
    learnings: str
    recommendations: str


class SupervisorLLMService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._openai_client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None
        self._groq_client = (
            OpenAI(api_key=settings.groq_api_key, base_url=settings.groq_base_url)
            if settings.groq_api_key
            else None
        )

    async def decide(self, turn_input: SupervisorTurnInput) -> AgentDecisionResult:
        provider = self.settings.llm_provider.lower()
        if provider == "openai" and self._openai_client:
            try:
                decision = await asyncio.to_thread(self._parse_openai_decision, turn_input)
                return AgentDecisionResult(decision=decision, provider_name="openai", used_fallback=False)
            except Exception as exc:  # noqa: BLE001
                fallback = build_safety_fallback(turn_input, str(exc))
                return AgentDecisionResult(
                    decision=fallback,
                    provider_name="openai",
                    used_fallback=True,
                    error_message=str(exc),
                )
        if provider == "groq" and self._groq_client:
            try:
                decision = await asyncio.to_thread(self._parse_groq_decision, turn_input)
                return AgentDecisionResult(decision=decision, provider_name="groq", used_fallback=False)
            except Exception as exc:  # noqa: BLE001
                fallback = build_safety_fallback(turn_input, str(exc))
                return AgentDecisionResult(
                    decision=fallback,
                    provider_name="groq",
                    used_fallback=True,
                    error_message=str(exc),
                )
        if provider not in {"mock", "openai", "groq"}:
            return AgentDecisionResult(
                decision=build_safety_fallback(turn_input, f"Unsupported provider: {provider}"),
                provider_name=provider,
                used_fallback=True,
                error_message=f"Unsupported provider: {provider}",
            )
        return AgentDecisionResult(
            decision=build_mock_decision(turn_input),
            provider_name="mock",
            used_fallback=False,
        )

    async def final_output(self, final_input: FinalOutputInput) -> FinalOutput:
        provider = self.settings.llm_provider.lower()
        if provider == "openai" and self._openai_client:
            try:
                return await asyncio.to_thread(self._parse_openai_final_output, final_input)
            except Exception:  # noqa: BLE001
                return build_final_output_fallback(final_input)
        if provider == "groq" and self._groq_client:
            try:
                return await asyncio.to_thread(self._parse_groq_final_output, final_input)
            except Exception:  # noqa: BLE001
                return build_final_output_fallback(final_input)
        if provider != "mock":
            return build_final_output_fallback(final_input)
        return build_final_output_fallback(final_input)

    def _parse_openai_decision(self, turn_input: SupervisorTurnInput) -> AgentDecision:
        assert self._openai_client is not None
        payload = {
            "trigger": turn_input.trigger,
            "supervisor": {
                "name": turn_input.supervisor.name,
                "base_instruction": turn_input.supervisor.base_instruction,
                "available_actions": turn_input.supervisor.available_actions,
                "default_wake_minutes": turn_input.supervisor.default_wake_minutes,
                "wake_aggressiveness": turn_input.supervisor.wake_aggressiveness,
            },
            "run": {
                "run_id": turn_input.snapshot.run_id,
                "order_id": turn_input.snapshot.order_id,
                "status": turn_input.snapshot.status,
                "order_state": turn_input.snapshot.order_state,
                "memory_summary": turn_input.snapshot.memory_summary,
                "last_decision_summary": turn_input.snapshot.last_decision_summary,
                "next_wake_at": turn_input.snapshot.next_wake_at,
                "extra_instructions": turn_input.snapshot.extra_instructions,
                "order_context": turn_input.snapshot.order_context,
            },
            "pending_events": [
                {
                    "event_type": event.event_type,
                    "summary": event.summary,
                    "payload": event.payload,
                    "created_at": event.created_at,
                }
                for event in turn_input.pending_events
            ],
            "recent_entries": [
                {
                    "entry_type": entry.entry_type,
                    "subtype": entry.subtype,
                    "summary": entry.summary,
                    "payload": entry.payload,
                    "created_at": entry.created_at,
                }
                for entry in turn_input.recent_entries[-25:]
            ],
        }
        instructions = (
            "You are supervising a single order in a long-running workflow. "
            "Review the order context, pending events, and the memory summary. "
            "Return a structured decision with zero or more business actions. "
            f"Allowed actions: {', '.join(ACTION_NAMES)}. "
            "Prefer concise, operational messages. "
            "If no action is needed, return an empty actions list and schedule the next wake-up. "
            "If you set sleep_until, use an ISO-8601 UTC timestamp."
        )
        response = self._openai_client.responses.parse(
            model=turn_input.supervisor.model_name or self.settings.openai_model,
            input=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            text_format=StructuredDecision,
        )
        parsed = response.output_parsed
        return AgentDecision(
            decision_summary=parsed.decision_summary,
            updated_memory_summary=parsed.updated_memory_summary,
            actions=[
                AgentActionInstruction(
                    action=action.action,
                    message=action.message,
                    metadata=action.metadata,
                )
                for action in parsed.actions
                if action.action in ACTION_NAMES
            ],
            sleep_until=parsed.sleep_until,
            sleep_for_seconds=parsed.sleep_for_seconds,
            recommended_order_state=parsed.recommended_order_state,
            recommend_close=parsed.recommend_close,
        )

    def _parse_openai_final_output(self, final_input: FinalOutputInput) -> FinalOutput:
        assert self._openai_client is not None
        payload = {
            "snapshot": {
                "run_id": final_input.snapshot.run_id,
                "order_id": final_input.snapshot.order_id,
                "status": final_input.snapshot.status,
                "order_state": final_input.snapshot.order_state,
                "memory_summary": final_input.snapshot.memory_summary,
                "last_decision_summary": final_input.snapshot.last_decision_summary,
            },
            "terminal_reason": final_input.terminal_reason,
            "recent_entries": [
                {
                    "entry_type": entry.entry_type,
                    "subtype": entry.subtype,
                    "summary": entry.summary,
                    "created_at": entry.created_at,
                }
                for entry in final_input.recent_entries[-25:]
            ],
        }
        response = self._openai_client.responses.parse(
            model=self.settings.openai_model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Summarize the finished order supervision run. "
                        "Return a short final summary, concrete learnings, and practical recommendations."
                    ),
                },
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            text_format=StructuredFinalOutput,
        )
        parsed = response.output_parsed
        return FinalOutput(
            summary=parsed.summary,
            learnings=parsed.learnings,
            recommendations=parsed.recommendations,
        )

    def _parse_groq_decision(self, turn_input: SupervisorTurnInput) -> AgentDecision:
        assert self._groq_client is not None
        payload = {
            "trigger": turn_input.trigger,
            "supervisor": {
                "name": turn_input.supervisor.name,
                "base_instruction": turn_input.supervisor.base_instruction,
                "available_actions": turn_input.supervisor.available_actions,
                "default_wake_minutes": turn_input.supervisor.default_wake_minutes,
                "wake_aggressiveness": turn_input.supervisor.wake_aggressiveness,
            },
            "run": {
                "run_id": turn_input.snapshot.run_id,
                "order_id": turn_input.snapshot.order_id,
                "status": turn_input.snapshot.status,
                "order_state": turn_input.snapshot.order_state,
                "memory_summary": turn_input.snapshot.memory_summary,
                "last_decision_summary": turn_input.snapshot.last_decision_summary,
                "next_wake_at": turn_input.snapshot.next_wake_at,
                "extra_instructions": turn_input.snapshot.extra_instructions,
                "order_context": turn_input.snapshot.order_context,
            },
            "pending_events": [
                {
                    "event_type": event.event_type,
                    "summary": event.summary,
                    "payload": event.payload,
                    "created_at": event.created_at,
                }
                for event in turn_input.pending_events
            ],
            "recent_entries": [
                {
                    "entry_type": entry.entry_type,
                    "subtype": entry.subtype,
                    "summary": entry.summary,
                    "payload": entry.payload,
                    "created_at": entry.created_at,
                }
                for entry in turn_input.recent_entries[-25:]
            ],
        }
        response = self._groq_client.chat.completions.create(
            model=turn_input.supervisor.model_name or self.settings.groq_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are supervising a single order in a long-running workflow. "
                        "Review the order context, pending events, and the memory summary. "
                        "Return a structured decision with zero or more business actions. "
                        f"Allowed actions: {', '.join(ACTION_NAMES)}. "
                        "Prefer concise, operational messages. "
                        "If no action is needed, return an empty actions list and schedule the next wake-up. "
                        "If you set sleep_until, use an ISO-8601 UTC timestamp."
                    ),
                },
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "supervisor_decision",
                    "strict": True,
                    "schema": self._groq_decision_schema(),
                },
            },
        )
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Groq returned empty decision content")
        parsed = StructuredDecision.model_validate(json.loads(content))
        return AgentDecision(
            decision_summary=parsed.decision_summary,
            updated_memory_summary=parsed.updated_memory_summary,
            actions=[
                AgentActionInstruction(
                    action=action.action,
                    message=action.message,
                    metadata=action.metadata,
                )
                for action in parsed.actions
                if action.action in ACTION_NAMES
            ],
            sleep_until=parsed.sleep_until,
            sleep_for_seconds=parsed.sleep_for_seconds,
            recommended_order_state=parsed.recommended_order_state,
            recommend_close=parsed.recommend_close,
        )

    def _parse_groq_final_output(self, final_input: FinalOutputInput) -> FinalOutput:
        assert self._groq_client is not None
        payload = {
            "snapshot": {
                "run_id": final_input.snapshot.run_id,
                "order_id": final_input.snapshot.order_id,
                "status": final_input.snapshot.status,
                "order_state": final_input.snapshot.order_state,
                "memory_summary": final_input.snapshot.memory_summary,
                "last_decision_summary": final_input.snapshot.last_decision_summary,
            },
            "terminal_reason": final_input.terminal_reason,
            "recent_entries": [
                {
                    "entry_type": entry.entry_type,
                    "subtype": entry.subtype,
                    "summary": entry.summary,
                    "created_at": entry.created_at,
                }
                for entry in final_input.recent_entries[-25:]
            ],
        }
        response = self._groq_client.chat.completions.create(
            model=self.settings.groq_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Summarize the finished order supervision run. "
                        "Return a short final summary, concrete learnings, and practical recommendations."
                    ),
                },
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "final_output",
                    "strict": True,
                    "schema": self._groq_final_output_schema(),
                },
            },
        )
        content = response.choices[0].message.content
        if not content:
            raise ValueError("Groq returned empty final output content")
        parsed = StructuredFinalOutput.model_validate(json.loads(content))
        return FinalOutput(
            summary=parsed.summary,
            learnings=parsed.learnings,
            recommendations=parsed.recommendations,
        )

    @staticmethod
    def _groq_decision_schema() -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "decision_summary": {"type": "string"},
                "updated_memory_summary": {"type": "string"},
                "actions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string", "enum": list(ACTION_NAMES)},
                            "message": {"type": "string"},
                        },
                        "required": ["action", "message"],
                        "additionalProperties": False,
                    },
                },
                "sleep_until": {"type": ["string", "null"]},
                "sleep_for_seconds": {"type": ["integer", "null"]},
                "recommended_order_state": {"type": ["string", "null"]},
                "recommend_close": {"type": "boolean"},
            },
            "required": [
                "decision_summary",
                "updated_memory_summary",
                "actions",
                "sleep_until",
                "sleep_for_seconds",
                "recommended_order_state",
                "recommend_close",
            ],
            "additionalProperties": False,
        }

    @staticmethod
    def _groq_final_output_schema() -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "learnings": {"type": "string"},
                "recommendations": {"type": "string"},
            },
            "required": ["summary", "learnings", "recommendations"],
            "additionalProperties": False,
        }
