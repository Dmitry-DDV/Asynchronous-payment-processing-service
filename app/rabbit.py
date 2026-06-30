from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from app.config import settings

broker = RabbitBroker(settings.rabbitmq_url)
payments_exchange = RabbitExchange("payments", type=ExchangeType.DIRECT, durable=True)
payments_queue = RabbitQueue(
    "payments.new", durable=True, routing_key="payment.created"
)
dead_letter_exchange = RabbitExchange(
    "payments.dlx", type=ExchangeType.DIRECT, durable=True
)
dead_letter_queue = RabbitQueue(
    "payments.dlq", durable=True, routing_key="payment.failed"
)
