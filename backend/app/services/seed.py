from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts import ACTION_NAMES
from app.models import SupervisorModel


DEFAULT_SUPERVISOR_NAME = "Default WakeLine"
LEGACY_SUPERVISOR_NAMES = (
    "Default Order Sentinel",
    "Default Order Supervisor",
)


async def seed_default_supervisor(session: AsyncSession) -> None:
    existing = await session.scalar(select(SupervisorModel).where(SupervisorModel.name == DEFAULT_SUPERVISOR_NAME))
    if existing:
        return
    for legacy_name in LEGACY_SUPERVISOR_NAMES:
        legacy = await session.scalar(select(SupervisorModel).where(SupervisorModel.name == legacy_name))
        if legacy:
            legacy.name = DEFAULT_SUPERVISOR_NAME
            await session.commit()
            return
    session.add(
        SupervisorModel(
            id=str(uuid4()),
            name=DEFAULT_SUPERVISOR_NAME,
            base_instruction=(
                "Monitor this order from creation through completion. "
                "Escalate payment or logistics problems quickly, keep memory compact, "
                "and avoid contacting the customer unless the event history suggests it is useful."
            ),
            available_actions=list(ACTION_NAMES),
            default_wake_minutes=360,
            model_name=None,
            wake_aggressiveness="normal",
        )
    )
    await session.commit()
