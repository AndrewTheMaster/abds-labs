#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

tables=(dim_realty dim_gauges dim_tariffs dim_users fact_gauge_bindings fact_invoice)
for table in "${tables[@]}"; do
    if [[ ! -f "data/${table}.csv" ]]; then
        echo "Missing dataset data/${table}.csv; run 'make gen' first" >&2
        exit 1
    fi
done

# Each replicated TRUNCATE is sent once per shard.
for node in 1 3 5; do
    CH_NODE="energosbyt_ch$node" ./scripts/ch.sh --database "${CLICKHOUSE_DATABASE}" \
        --multiquery < sql/truncate.sql
done
load_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
for table in "${tables[@]}"; do
    echo "Loading ${table}_dist..."
    ./scripts/ch.sh --database "${CLICKHOUSE_DATABASE}" --distributed_foreground_insert=1 \
        --query "INSERT INTO ${table}_dist SETTINGS insert_deduplication_token='$load_id' FORMAT CSVWithNames" \
        < "data/${table}.csv"
done

for table in "${tables[@]}"; do
    printf 'SYSTEM SYNC REPLICA ON CLUSTER energosbyt %s.%s LIGHTWEIGHT;\n' \
        "$CLICKHOUSE_DATABASE" "$table"
done | ./scripts/ch.sh --database "${CLICKHOUSE_DATABASE}" --multiquery
