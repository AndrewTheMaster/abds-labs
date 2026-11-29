"""Create and remove the Kafka resources for the three shards."""

import os
import sys
import time

from confluent_kafka import KafkaError, KafkaException
from confluent_kafka.admin import AdminClient, NewTopic

STREAMS = ("gauges", "payments")
TOPICS = [f"{stream}_shard{shard}" for stream in STREAMS for shard in range(1, 4)]
GROUPS = [f"clickhouse_{topic}" for topic in TOPICS]


def broker_address():
    return f'{os.environ["KAFKA_HOST"]}:{os.environ["KAFKA_PORT"]}'


def wait_for(futures, ignore):
    for result in futures.values():
        try:
            result.result()
        except KafkaException as error:
            if error.args[0].code() not in ignore:
                raise


def create(client):
    topics = [NewTopic(name, num_partitions=1, replication_factor=1) for name in TOPICS]
    wait_for(client.create_topics(topics, request_timeout=20), {KafkaError.TOPIC_ALREADY_EXISTS})


def delete(client):
    pending = set(GROUPS)
    for _ in range(30):
        results = client.delete_consumer_groups(list(pending), request_timeout=10)
        for group, result in results.items():
            try:
                result.result()
            except KafkaException as error:
                code = error.args[0].code()
                if code == KafkaError.NON_EMPTY_GROUP:
                    continue
                if code not in {KafkaError.GROUP_ID_NOT_FOUND, KafkaError.COORDINATOR_LOAD_IN_PROGRESS}:
                    raise
                if code == KafkaError.COORDINATOR_LOAD_IN_PROGRESS:
                    continue
            pending.remove(group)
        if not pending:
            break
        time.sleep(2)
    if pending:
        raise RuntimeError(f"Kafka groups were not removed: {sorted(pending)}")

    wait_for(client.delete_topics(TOPICS, operation_timeout=20, request_timeout=25),
             {KafkaError.UNKNOWN_TOPIC_OR_PART})
    for _ in range(20):
        if not set(TOPICS).intersection(client.list_topics(timeout=5).topics):
            return
        time.sleep(1)
    raise RuntimeError("Kafka topics were not removed")


if __name__ == "__main__":
    client = AdminClient({"bootstrap.servers": broker_address()})
    {"create": create, "delete": delete}[sys.argv[1]](client)
