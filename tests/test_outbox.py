from unittest.mock import AsyncMock

import pytest

from app.models import OutboxEvent
from app.outbox import publish_pending


@pytest.mark.asyncio
async def test_failed_publish_leaves_event_pending(session_factory):
    async with session_factory() as session:
        event = OutboxEvent(event_type="payment.created", payload={"payment_id": "1"})
        session.add(event)
        await session.commit()
        event_id = event.id

    publisher = AsyncMock()
    publisher.publish.side_effect = RuntimeError("rabbit unavailable")

    with pytest.raises(RuntimeError):
        await publish_pending(session_factory, publisher)

    async with session_factory() as session:
        event = await session.get(OutboxEvent, event_id)
        assert event.published_at is None
