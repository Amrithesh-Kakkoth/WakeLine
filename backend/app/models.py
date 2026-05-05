from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.contracts import utcnow


class Base(DeclarativeBase):
    pass


class SupervisorModel(Base):
    __tablename__ = "supervisors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_instruction: Mapped[str] = mapped_column(Text, nullable=False)
    available_actions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    default_wake_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    model_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    wake_aggressiveness: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class OrderRunModel(Base):
    __tablename__ = "order_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    supervisor_id: Mapped[str] = mapped_column(ForeignKey("supervisors.id"), nullable=False, index=True)
    temporal_workflow_id: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    temporal_run_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="starting")
    order_state: Mapped[str] = mapped_column(String(64), nullable=False, default="created")
    order_context_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    memory_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    last_decision_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_wake_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    extra_instructions_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    final_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_learnings: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_recommendations: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ActivityLogModel(Base):
    __tablename__ = "activity_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("order_runs.id"), nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subtype: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

