FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    RABBITMQ_HOST=rabbitmq \
    RABBITMQ_PORT=5672 \
    ORDERS_URL=http://orders-service:8084 \
    KAFKA_BOOTSTRAP_SERVERS=kafka:9092 \
    DATABASE_URL=postgresql://payments:payments_pwd@payments-db:5432/payments_db

COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

COPY . .

EXPOSE 8085

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8085"]