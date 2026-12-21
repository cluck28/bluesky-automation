# Convenience wrappers around docker compose. `docker compose up` works on its own.

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	docker build --target test -t bluesky-automation-test .
	docker run --rm bluesky-automation-test

# Regenerate the pinned requirements from the .in files, with the newest versions
requirements:
	docker run --rm -u $$(id -u):$$(id -g) -e HOME=/tmp -v "$(CURDIR)":/w -w /w python:3.12-slim sh docker/compile-requirements.sh

# Copy .env.example to .env if not exists
env:
	@test -f .env && echo ".env already exists, skipping." || cp .env.example .env

.PHONY: up down logs test requirements env
