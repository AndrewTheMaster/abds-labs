#!/usr/bin/env bash
set -euo pipefail

docker compose --env-file .env.local exec -T app python -m scripts.kafka_admin create

for shard in 1 2 3; do
    sed "s/{shard}/${shard}/g" sql/kafka.sql | \
        CH_NODE="energosbyt_ch$((2 * shard - 1))" ./scripts/ch.sh \
        --database "${CLICKHOUSE_DATABASE}" --multiquery
done
