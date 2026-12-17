#!/usr/bin/env bash
set -euo pipefail

compose=(docker compose --env-file .env.local)
keeper() {
    "${compose[@]}" exec -T energosbyt_ch1 clickhouse keeper-client \
        --host energosbyt_keeper1 --port 9181 --query "$1" --no-confirmation
}

./scripts/ch.sh --multiquery < sql/teardown.sql
"${compose[@]}" exec -T app python -m scripts.kafka_admin delete

# Keep the queue parent so active DDL workers retain the sequence of task IDs.
queue=/clickhouse/task_queue/ddl
tasks=$(./scripts/ch.sh --query \
    "SELECT name FROM system.zookeeper WHERE path = '$queue' AND startsWith(name, 'query-')")
while IFS= read -r task; do
    if [[ -n "$task" ]]; then
        keeper "rmr $queue/$task"
    fi
done <<< "$tasks"

if [[ $(./scripts/ch.sh --query \
    "SELECT count() FROM system.zookeeper WHERE path = '/clickhouse' AND name = 'tables'") == 1 ]]; then
    keeper 'rmr /clickhouse/tables'
fi
