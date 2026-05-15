.PHONY: run test lint typecheck docker-up docker-down migrate

run:
	uvicorn order_platform.api.app:app --reload --host 0.0.0.0 --port 8000

migrate:
	alembic upgrade head

test:
	pytest

lint:
	ruff check .
	ruff format --check .

typecheck:
	mypy

docker-up:
	docker compose up --build

docker-down:
	docker compose down
