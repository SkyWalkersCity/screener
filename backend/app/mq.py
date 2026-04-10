"""RabbitMQ helpers. Deliberately tiny — publish + consume, both durable."""

import json
import time
from typing import Callable, Optional

import pika
from pika.exceptions import AMQPConnectionError

from app.config import settings

# Queue names (single source of truth)
Q_INGEST = "resumes.ingest"
Q_LLM = "resumes.llm"
Q_SOCIAL = "resumes.social"
Q_SCORE = "resumes.score"

ALL_QUEUES = [Q_INGEST, Q_LLM, Q_SOCIAL, Q_SCORE]


def _params() -> pika.ConnectionParameters:
    return pika.ConnectionParameters(
        host=settings.rabbitmq_host,
        port=settings.rabbitmq_port,
        credentials=pika.PlainCredentials(settings.rabbitmq_user, settings.rabbitmq_password),
        heartbeat=600,
        blocked_connection_timeout=300,
    )


def connect(retries: int = 30, delay: float = 2.0) -> pika.BlockingConnection:
    """Retries connection — workers can boot before rabbit is ready."""
    last_err: Optional[Exception] = None
    for _ in range(retries):
        try:
            return pika.BlockingConnection(_params())
        except AMQPConnectionError as e:
            last_err = e
            time.sleep(delay)
    raise RuntimeError(f"could not connect to rabbitmq: {last_err}")


def declare_all(channel: pika.channel.Channel) -> None:
    for q in ALL_QUEUES:
        channel.queue_declare(queue=q, durable=True)


def publish(queue: str, payload: dict) -> None:
    conn = connect()
    try:
        ch = conn.channel()
        ch.queue_declare(queue=queue, durable=True)
        ch.basic_publish(
            exchange="",
            routing_key=queue,
            body=json.dumps(payload).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),  # persistent
        )
    finally:
        conn.close()


def consume(queue: str, handler: Callable[[dict], None], prefetch: int = 1) -> None:
    """Blocks. Handler gets the decoded payload and must raise on failure."""
    conn = connect()
    ch = conn.channel()
    ch.queue_declare(queue=queue, durable=True)
    ch.basic_qos(prefetch_count=prefetch)

    def _on_msg(channel, method, properties, body):
        try:
            payload = json.loads(body.decode("utf-8"))
            handler(payload)
            channel.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            print(f"[{queue}] handler error: {e}")
            # requeue once; circuit breaker / DLQ handled elsewhere in a real prod setup
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            time.sleep(2)

    ch.basic_consume(queue=queue, on_message_callback=_on_msg)
    print(f"[{queue}] consuming...")
    ch.start_consuming()
