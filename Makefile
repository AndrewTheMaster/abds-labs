.PHONY: run rund services stop clean wait gen load schema kafka-schema setup teardown logs streamer-start streamer-stop

.DEFAULT_GOAL = run

include .env.local
export

COMPOSE = docker compose --env-file .env.local

# Runs all services in detached mode.
run:
	$(COMPOSE) up -d --build --wait

# Runs all services without detached mode (for debugging).
rund:
	$(COMPOSE) up --build

# Shows all service statuses.
services:
	$(COMPOSE) ps

# Stops all running services.
stop:
	$(COMPOSE) --profile streaming down

# Cleans up all resources including volumes.
clean:
	$(COMPOSE) --profile streaming down -v

wait:
	@for node in 1 2 3 4 5 6; do \
		CH_NODE=energosbyt_ch$$node ./scripts/ch.sh --query 'SELECT 1' >/dev/null || exit 1; \
	done
	@for attempt in $$(seq 1 30); do \
		if ./scripts/ch.sh --receive_timeout=3 \
			--query "SELECT count() FROM system.zookeeper WHERE path = '/'" >/dev/null 2>&1; then exit 0; fi; \
		sleep 2; \
	done; \
	echo "ClickHouse Keeper did not become ready" >&2; exit 1

# Generates all CSV datasets in data/.
gen:
	python3 scripts/generate.py

# Creates the database and tables.
schema: wait
	./scripts/ch.sh --multiquery < sql/schema.sql

kafka-schema:
	bash scripts/kafka-schema.sh

# Loads the CSV datasets into ClickHouse.
load: wait
	./scripts/load.sh

setup:
	$(MAKE) schema
	$(MAKE) kafka-schema
	$(MAKE) gen
	$(MAKE) load

teardown: streamer-stop
	bash scripts/teardown.sh

streamer-start:
	$(COMPOSE) up -d --no-deps streamer

streamer-stop:
	$(COMPOSE) stop -t 10 streamer

# Shows service logs.
logs:
	$(COMPOSE) logs
