from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.schemas import AckResponse, CommandRequest, EventCreateRequest, InstructionCreateRequest, RunCreateRequest, RunDetailResponse, RunResponse
from app.services.runs import add_instruction, create_run, get_run_detail, list_runs, send_command, send_event


router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=list[RunResponse])
async def get_runs(session: AsyncSession = Depends(get_session)) -> list[RunResponse]:
    return await list_runs(session)


@router.post("", response_model=RunResponse, status_code=201)
async def post_run(payload: RunCreateRequest, session: AsyncSession = Depends(get_session)) -> RunResponse:
    return await create_run(session, payload)


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(run_id: str, session: AsyncSession = Depends(get_session)) -> RunDetailResponse:
    return await get_run_detail(session, run_id)


@router.post("/{run_id}/events", response_model=AckResponse)
async def post_run_event(
    run_id: str,
    payload: EventCreateRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await send_event(session, run_id, payload)
    return AckResponse(message="Event sent to workflow")


@router.post("/{run_id}/instructions", response_model=AckResponse)
async def post_instruction(
    run_id: str,
    payload: InstructionCreateRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await add_instruction(session, run_id, payload.instruction)
    return AckResponse(message="Instruction sent to workflow")


@router.post("/{run_id}/interrupt", response_model=AckResponse)
async def post_interrupt(
    run_id: str,
    payload: CommandRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await send_command(session, run_id, "interrupt", payload.reason)
    return AckResponse(message="Interrupt signal sent")


@router.post("/{run_id}/pause", response_model=AckResponse)
async def post_pause(
    run_id: str,
    payload: CommandRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await send_command(session, run_id, "pause", payload.reason)
    return AckResponse(message="Pause signal sent")


@router.post("/{run_id}/resume", response_model=AckResponse)
async def post_resume(
    run_id: str,
    payload: CommandRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await send_command(session, run_id, "resume", payload.reason)
    return AckResponse(message="Resume signal sent")


@router.post("/{run_id}/terminate", response_model=AckResponse)
async def post_terminate(
    run_id: str,
    payload: CommandRequest,
    session: AsyncSession = Depends(get_session),
) -> AckResponse:
    await send_command(session, run_id, "terminate", payload.reason)
    return AckResponse(message="Terminate signal sent")

