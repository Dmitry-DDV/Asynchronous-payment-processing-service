# Асинхронный платежный сервис

Минимальная реализация тестового задания с использованием FastAPI, асинхронного
SQLAlchemy, PostgreSQL, RabbitMQ/FastStream, транзакционного outbox, повторных попыток
отправки вебхуков, Alembic и Docker Compose.

**Осознанные ограничения объема задания**: отсутствуют слои repository/service, гарантии
доставки строго один раз, стек наблюдаемости, CI/CD и конфигурация для развертывания
в production-среде.

## Запуск

Требования: Docker и Docker Compose.

```bash
docker compose up --build
```

API доступен по адресу `http://localhost:8000`, Swagger — по адресу
`http://localhost:8000/docs`, интерфейс RabbitMQ — по адресу `http://localhost:15672`
(`guest` / `guest`).

Создать платеж:

```bash
curl -i -X POST http://localhost:8000/api/v1/payments \
  -H "Content-Type: application/json" \
  -H "X-API-Key: change-me" \
  -H "Idempotency-Key: order-123" \
  -d '{"amount":"10.50","currency":"USD","description":"Order 123","metadata":{"order_id":123},"webhook_url":"https://webhook.site/your-id"}'
```

Получить платеж:

```bash
curl -H "X-API-Key: change-me" http://localhost:8000/api/v1/payments/PAYMENT_ID
```

Остановить сервисы и удалить сохраненные данные:

```bash
docker compose down -v
```

## Устройство

`POST /api/v1/payments` записывает платеж и строку outbox в рамках одной транзакции
базы данных. Фоновый цикл в API публикует ожидающие строки в устойчивую очередь
`payments.new` и отмечает их опубликованными только после того, как RabbitMQ примет
сообщение. Это обеспечивает доставку как минимум один раз.

Один потребитель имитирует обработку платежным шлюзом в течение 2–5 секунд, сохраняет
итоговый статус и отправляет вебхук. Доставка вебхука выполняется до трех раз с
экспоненциально увеличивающимися задержками. Если все попытки исчерпаны, сообщение
публикуется в устойчивую очередь `payments.dlq`.

При повторном использовании значения `Idempotency-Key` возвращается существующий
платеж, а новая строка outbox не создается. Потребитель также игнорирует платежи,
которые больше не находятся в статусе `pending`.

## Локальные проверки

```bash
poetry install
poetry run ruff check .
poetry run pytest
docker compose config
```



