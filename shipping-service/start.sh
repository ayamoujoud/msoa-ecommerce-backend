#!/bin/sh
python -m app.rabbitmq_consumer &
exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8085}