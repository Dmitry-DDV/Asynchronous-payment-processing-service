import uuid

import pytest
from sqlalchemy import func, select

from app.models import OutboxEvent, Payment

HEADERS = {"X-API-Key": "change-me", "Idempotency-Key": "same-key"}
BODY = {
    "amount": "10.50",
    "currency": "USD",
    "description": "Test payment",
    "metadata": {"order_id": 42},
    "webhook_url": "https://example.com/webhook",
}


@pytest.mark.asyncio
async def test_rejects_invalid_api_key(client):
    response = await client.get(
        f"/api/v1/payments/{uuid.uuid4()}",
        headers={"X-API-Key": "wrong"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_is_idempotent_and_creates_outbox(client, session_factory):
    first = await client.post("/api/v1/payments", headers=HEADERS, json=BODY)
    second = await client.post("/api/v1/payments", headers=HEADERS, json=BODY)

    assert first.status_code == second.status_code == 202
    assert first.json()["payment_id"] == second.json()["payment_id"]
    async with session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Payment)) == 1
        assert await session.scalar(select(func.count()).select_from(OutboxEvent)) == 1


@pytest.mark.asyncio
async def test_get_payment_and_not_found(client):
    created = await client.post("/api/v1/payments", headers=HEADERS, json=BODY)
    payment_id = created.json()["payment_id"]

    found = await client.get(
        f"/api/v1/payments/{payment_id}",
        headers={"X-API-Key": "change-me"},
    )
    missing = await client.get(
        f"/api/v1/payments/{uuid.uuid4()}",
        headers={"X-API-Key": "change-me"},
    )

    assert found.status_code == 200
    assert found.json()["metadata"] == {"order_id": 42}
    assert missing.status_code == 404
