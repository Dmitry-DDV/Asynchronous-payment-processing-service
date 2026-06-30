import asyncio
import random
import uuid
from datetime import datetime, timezone

import httpx
from faststream import FastStream

from app.db import SessionLocal
from app.models import Payment
from app.rabbit import (
    broker,
    dead_letter_exchange,
    dead_letter_queue,
    payments_exchange,
    payments_queue,
)

app = FastStream(broker)


@app.after_startup
async def declare_dead_letter_queue() -> None:
    exchange = await broker.declare_exchange(dead_letter_exchange)
    queue = await broker.declare_queue(dead_letter_queue)
    await queue.bind(exchange, routing_key="payment.failed")


async def send_webhook(url: str, payload: dict, client: httpx.AsyncClient) -> None:
    last_error: Exception | None = None
    for attempt, delay in enumerate((1, 2, 4), start=1):
        try:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return
        except (httpx.HTTPError, httpx.TimeoutException) as error:
            last_error = error
            if attempt < 3:
                await asyncio.sleep(delay)
    assert last_error is not None
    raise last_error


async def deliver_webhook(
    url: str, payload: dict, event: dict, client: httpx.AsyncClient
) -> None:
    try:
        await send_webhook(url, payload, client)
    except httpx.HTTPError as error:
        await broker.publish(
            {"event": event, "error": str(error)},
            exchange=dead_letter_exchange,
            routing_key="payment.failed",
        )


async def process_payment(
    message: dict, client: httpx.AsyncClient | None = None
) -> None:
    payment_id = uuid.UUID(message["payment_id"])
    await asyncio.sleep(random.uniform(2, 5))

    async with SessionLocal() as session:
        payment = await session.get(Payment, payment_id)
        if payment is None:
            return
        if payment.status != "pending":
            return

        payment.status = "succeeded" if random.random() < 0.9 else "failed"
        payment.processed_at = datetime.now(timezone.utc)
        await session.commit()
        webhook_url = payment.webhook_url
        payload = {
            "payment_id": str(payment.id),
            "status": payment.status,
            "processed_at": payment.processed_at.isoformat(),
        }

    owns_client = client is None
    client = client or httpx.AsyncClient()
    try:
        await deliver_webhook(webhook_url, payload, message, client)
    finally:
        if owns_client:
            await client.aclose()


@broker.subscriber(payments_queue, payments_exchange)
async def payment_created(message: dict) -> None:
    await process_payment(message)
