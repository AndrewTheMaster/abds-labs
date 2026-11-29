"""Publish the simulated daily meter and payment streams in date order."""

import csv
import json
import signal
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from threading import Event

from confluent_kafka import Producer

from .generate import READINGS_FROM, READINGS_TO, date_range, reading_usage
from .kafka_admin import broker_address

DATA = Path(__file__).resolve().parents[1] / "data"


def dataset(table):
    with (DATA / f"{table}.csv").open(encoding="utf-8", newline="") as source:
        yield from csv.DictReader(source)


def gauges_by_realty():
    gauges = defaultdict(list)
    for binding in dataset("fact_gauge_bindings"):
        if binding["sign"] == "1":
            realty_id = int(binding["realty_id"])
            gauges[realty_id].append((
                date.fromisoformat(binding["created_at"][:10]), int(binding["gauge_id"]),
            ))
    return {realty_id: sorted(versions) for realty_id, versions in gauges.items()}


def readings(day, day_index, realties, gauges):
    for realty_id in realties:
        gauge_id = next(gauge for since, gauge in reversed(gauges[realty_id]) if since <= day)
        for version, (day_kw, night_kw) in enumerate(reading_usage(realty_id, day_index)):
            yield {
                "realty_id": realty_id, "user_id": realty_id, "tariff_id": 1,
                "gauge_id": gauge_id, "reading_date": day.isoformat(),
                "day_kw": day_kw, "night_kw": night_kw,
                "created_at": f"{day} {20 + version}:00:00",
            }


def payments_by_date():
    by_date = defaultdict(list)
    for invoice in dataset("fact_invoice"):
        realty_id = int(invoice["realty_id"])
        deadline = date.fromisoformat(invoice["deadline"])
        bucket = (realty_id + deadline.month) % 10
        if bucket == 0:
            continue
        amount = int(invoice["price"])
        amounts = (amount // 2, amount // 4) if bucket == 1 else (amount,)
        for index, paid in enumerate(amounts):
            paid_on = deadline - timedelta(days=5 - index * 3)
            by_date[paid_on].append({
                "realty_id": realty_id, "user_id": int(invoice["user_id"]),
                "price": paid, "invoice_deadline": deadline.isoformat(),
                "created_at": f"{paid_on} 12:00:00",
            })
    return by_date


class KafkaPublisher:
    def __init__(self):
        self.producer = Producer({
            "bootstrap.servers": broker_address(),
            "enable.idempotence": True,
            "compression.type": "lz4",
            "linger.ms": 15,
            "batch.num.messages": 10000,
            "message.timeout.ms": 30000,
        })
        self.error = None

    def on_delivery(self, error, _message):
        if error is not None:
            self.error = error

    def publish(self, stream, rows):
        batches = defaultdict(list)
        for row in rows:
            shard = (row["realty_id"] - 1) % 3 + 1
            value = json.dumps(row, separators=(",", ":")).encode()
            batches[shard].append({"value": value})

        for shard, messages in batches.items():
            topic = f"{stream}_shard{shard}"
            count = self.producer.produce_batch(
                topic, messages, partition=0, on_delivery=self.on_delivery,
            )
            if count != len(messages):
                raise RuntimeError(f"Only {count} of {len(messages)} messages queued for {topic}")

    def flush(self):
        pending = self.producer.flush(8)
        if self.error is not None:
            raise RuntimeError(f"Kafka delivery failed: {self.error}")
        if pending:
            raise RuntimeError(f"{pending} messages were not delivered")


def main():
    stopping = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())

    realties = [int(row["id"]) for row in dataset("dim_realty")]
    gauges = gauges_by_realty()
    payments = payments_by_date()
    publisher = KafkaPublisher()

    last_day = max(READINGS_TO, max(payments, default=READINGS_TO))
    for index, day in enumerate(date_range(READINGS_FROM, last_day)):
        if stopping.is_set():
            break
        if day <= READINGS_TO:
            publisher.publish("gauges", readings(day, index, realties, gauges))
        publisher.publish("payments", payments.get(day, ()))
        # Bound the pending messages by waiting for Kafka after each simulated week.
        if (index + 1) % 7 == 0:
            publisher.flush()

    publisher.flush()
    print("Streaming stopped." if stopping.is_set() else "Full period published.")


if __name__ == "__main__":
    main()
