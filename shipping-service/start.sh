#!/bin/sh
python -m app.rabbitmq_consumer &
exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8086}
  --ssl-keyfile /app/certs/shipping.key \
  --ssl-certfile /app/certs/shipping.crt \
  --ssl-ca-certs /app/certs/ca.crt \
  --ssl-cert-reqs 2