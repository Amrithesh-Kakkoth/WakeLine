from __future__ import annotations

import asyncio

from temporalio.worker import Worker

from app.config import get_settings
from app.db import SessionLocal
from app.temporal.activities import SupervisorActivities
from app.temporal.client import get_temporal_client
from app.temporal.workflow import OrderSupervisorWorkflow


async def main() -> None:
    settings = get_settings()
    client = await get_temporal_client()
    activities = SupervisorActivities(SessionLocal, settings)
    activity_defs = [
        activities.run_supervisor_turn,
        activities.generate_final_output,
        activities.persist_run_state,
        activities.message_fulfillment_team,
        activities.message_payments_team,
        activities.message_logistics_team,
        activities.message_customer,
        activities.create_internal_note,
    ]
    task_queues = list(
        dict.fromkeys(
            [settings.temporal_task_queue, *settings.legacy_temporal_task_queues]
        )
    )
    workers = [
        Worker(
            client,
            task_queue=task_queue,
            workflows=[OrderSupervisorWorkflow],
            activities=activity_defs,
        )
        for task_queue in task_queues
    ]
    await asyncio.gather(*(worker.run() for worker in workers))


if __name__ == "__main__":
    asyncio.run(main())
