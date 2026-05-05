from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.contracts import ACTION_NAMES


WakeAggressiveness = Literal["low", "normal", "high"]


class SupervisorCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    base_instruction: str = Field(min_length=1)
    available_actions: list[str] = Field(default_factory=lambda: list(ACTION_NAMES))
    default_wake_minutes: int = Field(default=360, ge=5, le=60 * 24 * 7)
    model_name: str | None = Field(default=None, max_length=80)
    wake_aggressiveness: WakeAggressiveness = "normal"


class SupervisorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    base_instruction: str
    available_actions: list[str]
    default_wake_minutes: int
    model_name: str | None
    wake_aggressiveness: WakeAggressiveness
    created_at: datetime
    updated_at: datetime


class RunCreateRequest(BaseModel):
    supervisor_id: str
    order_id: str = Field(min_length=1, max_length=120)
    order_context: dict[str, Any] = Field(default_factory=dict)
    initial_instructions: list[str] = Field(default_factory=list)


class RunResponse(BaseModel):
    id: str
    order_id: str
    supervisor_id: str
    temporal_workflow_id: str
    temporal_run_id: str | None
    status: str
    order_state: str
    order_context: dict[str, Any]
    memory_summary: str
    last_decision_summary: str
    next_wake_at: datetime | None
    paused_at: datetime | None
    extra_instructions: list[str]
    final_summary: str | None
    final_learnings: str | None
    final_recommendations: str | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActivityLogResponse(BaseModel):
    id: int
    run_id: str
    entry_type: str
    subtype: str
    summary: str
    payload: dict[str, Any]
    created_at: datetime


class RunDetailResponse(BaseModel):
    run: RunResponse
    activities: list[ActivityLogResponse]


class EventCreateRequest(BaseModel):
    event_type: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class InstructionCreateRequest(BaseModel):
    instruction: str = Field(min_length=1)


class CommandRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AckResponse(BaseModel):
    accepted: bool = True
    message: str

