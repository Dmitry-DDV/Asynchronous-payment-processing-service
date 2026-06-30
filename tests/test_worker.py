from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.models import Payment
from app.worker import process_payment
from app.worker import deliver_webhook, send_webhook


@pytest.mark.asyncio
async def test_successful_webhook_is_sent_once():
    client = AsyncMock()
    response = MagicMock()
    response.raise_for_status.return_value = None
    client.post.return_value = response

    await send_webhook("https://example.com", {"status": "ok"}, client)

    client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_webhook_is_tried_three_times(monkeypatch):
    client = AsyncMock()
    client.post.side_effect = httpx.ConnectError("unavailable")
    sleep = AsyncMock()
    monkeypatch.setattr("app.worker.asyncio.sleep", sleep)

    with pytest.raises(httpx.ConnectError):
        await send_webhook("https://example.com", {"status": "failed"}, client)

    assert client.post.await_count == 3
    assert [call.args[0] for call in sleep.await_args_list] == [1, 2]


@pytest.mark.asyncio
async def test_exhausted_webhook_is_published_to_dlq(monkeypatch):
    client = AsyncMock()
    client.post.side_effect = httpx.ConnectError("unavailable")
    monkeypatch.setattr("app.worker.asyncio.sleep", AsyncMock())
    publish = AsyncMock()
    monkeypatch.setattr("app.worker.broker.publish", publish)

    await deliver_webhook(
        "https://example.com",
        {"status": "failed"},
        {"payment_id": "1"},
        client,
    )

    publish.assert_awaited_once()
    assert publish.await_args.kwargs["routing_key"] == "payment.failed"


@pytest.mark.asyncio
async def test_consumer_updates_payment_status(monkeypatch, session_factory):
    async with session_factory() as session:
        payment = Payment(
            amount=10,
            currency="USD",
            description="Test",
            idempotency_key="key",
            webhook_url="https://example.com",
        )
        session.add(payment)
        await session.commit()
        payment_id = payment.id

    monkeypatch.setattr("app.worker.SessionLocal", session_factory)
    monkeypatch.setattr("app.worker.asyncio.sleep", AsyncMock())
    monkeypatch.setattr("app.worker.random.random", lambda: 0.5)
    deliver = AsyncMock()
    monkeypatch.setattr("app.worker.deliver_webhook", deliver)

    await process_payment({"payment_id": str(payment_id)}, AsyncMock())

    async with session_factory() as session:
        payment = await session.get(Payment, payment_id)
        assert payment.status == "succeeded"
        assert payment.processed_at is not None
    deliver.assert_awaited_once()
