# Convenience wrappers around docker compose. `docker compose up` works on its own.

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	docker compose run --rm --no-deps --entrypoint python web -m pytest

# Copy .env.dev to .env if not exists
env:
	@test -f .env && echo ".env already exists, skipping." || cp .env.dev .env

.PHONY: up down logs test env
