.PHONY: setup test lint format run run-frontend docker-build docker-run

setup:
	uv sync --project backend --locked
	npm ci --prefix frontend --no-audit --no-fund

test: lint format
	$(MAKE) -C backend test
	npm test --prefix frontend -- --run

lint:
	$(MAKE) -C backend lint
	npm run lint --prefix frontend
	npm run type-check --prefix frontend

format:
	$(MAKE) -C backend format
	npm run format:check --prefix frontend

run:
	$(MAKE) -C backend run

run-frontend:
	npm run dev --prefix frontend

docker-build:
	docker build --tag insightflow-ai:local .

docker-run:
	docker run --rm --publish 8000:8000 insightflow-ai:local
