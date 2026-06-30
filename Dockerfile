FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_VIRTUALENVS_CREATE=false

WORKDIR /service

RUN pip install --no-cache-dir poetry==2.1.2

COPY pyproject.toml poetry.lock* ./
RUN poetry install --only main --no-root

COPY . .

