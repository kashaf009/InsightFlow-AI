.PHONY: setup test check-migrations check-local-api lint format run run-stable run-frontend docker-build docker-run

setup:
	uv sync --project backend --locked
	npm ci --prefix frontend --no-audit --no-fund

test: lint format
	$(MAKE) check-migrations
	$(MAKE) -C backend test
	npm test --prefix frontend -- --run

check-migrations:
	python3 scripts/check_migration.py

check-local-api:
	python3 scripts/check_local_api.py

lint:
	$(MAKE) -C backend lint
	npm run lint --prefix frontend
	npm run type-check --prefix frontend

format:
	$(MAKE) -C backend format
	npm run format:check --prefix frontend

run:
	$(MAKE) -C backend run

# Use this for browser QA: reloads drop in-flight requests and look like NETWORK_ERROR.
run-stable:
	$(MAKE) -C backend run-stable

run-frontend:
	npm run dev --prefix frontend

docker-build:
	docker build --tag insightflow-ai:local .

docker-run:
	docker run --rm --publish 8000:8000 insightflow-ai:local
