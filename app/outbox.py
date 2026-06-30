import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import OutboxEvent
from app.rabbit import broker, payments_exchange

logger = logging.getLogger(__name__)


async def publish_pending(
    session_factory: async_sessionmaker[AsyncSession],
    publisher=broker,
) -> int:
    published = 0
    async with session_factory() as session:
        events = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.created_at)
                .limit(100)
            )
        ).all()
        for event in events:
            await publisher.publish(
                event.payload,
                exchange=payments_exchange,
                routing_key=event.event_type,
                message_id=str(event.id),
            )
            event.published_at = datetime.now(timezone.utc)
            await session.commit()
            published += 1
    return published


async def outbox_loop(session_factory, interval_seconds: float) -> None:
    while True:
        try:
            await publish_pending(session_factory)
        except Exception:
            logger.exception("Outbox publication failed")
        await asyncio.sleep(interval_seconds)
