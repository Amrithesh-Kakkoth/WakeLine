from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.schemas import SupervisorCreateRequest, SupervisorResponse
from app.services.runs import create_supervisor, get_supervisor, list_supervisors


router = APIRouter(prefix="/supervisors", tags=["supervisors"])


@router.get("", response_model=list[SupervisorResponse])
async def get_supervisors(session: AsyncSession = Depends(get_session)) -> list[SupervisorResponse]:
    return [SupervisorResponse.model_validate(item) for item in await list_supervisors(session)]


@router.post("", response_model=SupervisorResponse, status_code=201)
async def post_supervisor(
    payload: SupervisorCreateRequest,
    session: AsyncSession = Depends(get_session),
) -> SupervisorResponse:
    supervisor = await create_supervisor(session, payload)
    return SupervisorResponse.model_validate(supervisor)


@router.get("/{supervisor_id}", response_model=SupervisorResponse)
async def get_supervisor_by_id(
    supervisor_id: str,
    session: AsyncSession = Depends(get_session),
) -> SupervisorResponse:
    supervisor = await get_supervisor(session, supervisor_id)
    return SupervisorResponse.model_validate(supervisor)

