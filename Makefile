# ============================================================
# Notes App: developer commands
#
# Usage: make <command>
#
# First time on a new machine (or after a fresh clone):
#   1. make setup    create backend/.venv, install packages, enable git hooks
#
# Every locally working session:
#   1. make db       start the PostgreSQL container
#   2. make run      start the API on http://127.0.0.1:8000 (Ctrl+C to stop)
#
# Whole stack in Docker (Nginx, app, PostgreSQL, Redis, Graphite, Grafana):
#   make build       build and start it, then open http://localhost
#   make demo        the same plus imitated users, so the dashboard has traffic
#   make demo-stop   stop only the imitated users
#   make errors      the same plus the error tracker (GlitchTip, http://localhost:8001)
#
# Demo of failures (the story and the expected result: docs/demo.md):
#   make load            heavy read load with ApacheBench
#   make chaos-redis     stop Redis        (cache falls back to the database)
#   make chaos-graphite  stop Graphite     (metrics stop, the API goes on)
#   make chaos-db        stop PostgreSQL   (5xx answers)
#   make chaos-app       starve the app of memory so it is killed and restarted in a loop
#   make restore         bring everything back to normal
#
# Database:
#   make migrate     apply the migrations that are not applied yet (needs make db first)
#
# Before committing:
#   make fix         fix what ruff can fix and format the code
#   make lint        fast check (ruff only), the pre-commit hook runs it
#
# Before pushing:
#   make test        run the tests only
#   make check       full check: lint, format check, tests
#                    (the pre-push hook and CI run the same scripts/check.sh)
#
# Notes:
#   - No manual venv activation needed: make puts backend/.venv/bin first in PATH.
#   - Commands inside a target must start with a Tab character, not spaces.
#   - Skip the hooks in an emergency: git commit --no-verify / git push --no-verify
# ============================================================

# Put the project venv first in PATH for every command that make runs,
# so python3 is the venv's python3 and no manual activation is needed
export PATH := $(CURDIR)/backend/.venv/bin:$(PATH)

# The short hash of the current commit: the app reports it as the version of the code (release).
# Every command below that runs docker compose or the app inherits it
export SENTRY_RELEASE := $(shell git rev-parse --short HEAD 2>/dev/null)

# One-time preparation: venv, packages, git hooks
setup:
	python3 -m venv backend/.venv
	python3 -m pip install -r backend/requirements-dev.txt
	git config core.hooksPath .githooks

# Start the PostgreSQL container
db:
	docker compose up -d --wait db

# Start whole docker compose network:
build:
	docker compose up -d --build --wait

# Put demo notes into an EMPTY database (a new machine); N=how many, 140 by default. A database that already has
# notes is left alone: to add anyway, run: docker compose run --rm seed python -m app.seed --count 50 --always
seed:
	docker compose run --build --rm -e SEED_NOTES_COUNT=$(or $(N),140) seed

# Start the whole stack plus the demo users and sentry(imitated traffic for the dashboard)
demo:
	docker compose --profile demo --profile errors up -d --build --wait

# Stop only the demo users; the rest of the stack keeps running
demo-stop:
	docker compose --profile demo stop simulator

# Start the whole stack plus the error tracker (GlitchTip on http://localhost:8001)
errors:
	docker compose --profile errors up -d --build --wait

# Heavy read load: 20000 requests, 20 at a time (needs ApacheBench: the ab command)
load:
	ab -n 20000 -c 20 http://localhost/api/notes

# Failure demo: stop Redis. The API must keep answering 200 (the cache is optional)
chaos-redis:
	docker compose stop redis

# Failure demo: stop Graphite. The API must keep answering 200 (metrics are optional)
chaos-graphite:
	docker compose stop graphite

# Failure demo: stop PostgreSQL. The app stays up and answers with errors
chaos-db:
	docker compose stop db

# Failure demo: a memory limit far below what the app needs. The kernel kills the process
# (not a manual stop), so the restart policy brings it back, again and again
# $$(...) is the shell's: the id of the app container
chaos-app:
	docker update --memory 40m --memory-swap 40m $$(docker compose ps -q app)

# Undo every chaos-* command: start the stopped services, recreate the app with its real limit
restore:
	docker compose start db redis graphite
	docker compose up -d --force-recreate --wait app

# Apply the database migrations that are not applied yet (the database must be running: make db)
migrate:
	cd backend && python3 -m app.repositories.db.migrate

# Run the API with auto-reload on http://127.0.0.1:8000
run:
	cd backend && python3 -m uvicorn app.main:app --reload

# Fix what ruff can fix and format the code
fix:
	./scripts/fix.sh

# Fast check without tests (used by the pre-commit hook)
lint:
	cd backend && python3 -m ruff check . && python3 -m ruff format --check .

# Run the tests only
test:
	cd backend && python3 -m pytest -q

# Full check: lint, format check and tests (pre-push hook and CI)
check:
	./scripts/check.sh

# Targets are commands, not files: always run them
.PHONY: setup build db run fix lint test check migrate seed demo demo-stop errors load chaos-redis chaos-graphite chaos-db chaos-app restore