.PHONY: backend web sync backup version \
	lint format test-backend \
	lint-backend format-backend format-check-backend typecheck-backend check-backend \
	lint-web format-web format-check-web typecheck-web check-web \
	check

sync:
	uv sync

backend:
	cd backend && uv run uvicorn app.main:app --reload

web:
	cd web && ng serve

# --- Python (backend + shared) ---
lint-backend:
	uv run ruff check backend shared

format-backend:
	uv run ruff format backend shared

format-check-backend:
	uv run ruff format --check backend shared

typecheck-backend:
	uv run pyright

check-backend: lint-backend format-check-backend typecheck-backend

test-backend:
	PYTHONPATH=backend:shared uv run python -m unittest discover -s backend/tests -v

# --- Angular (web) ---
lint-web:
	npm --prefix web run lint

format-web:
	npm --prefix web run format

format-check-web:
	npm --prefix web run format:check

typecheck-web:
	npm --prefix web run typecheck

check-web: format-check-web lint-web typecheck-web

# --- Combined shortcuts ---
lint: lint-backend lint-web

format: format-backend format-web

check: check-backend check-web

backup:
	@mkdir -p .db_backup
	@sqlite3 backend/db.sql ".backup '.db_backup/goose_backup.db'"
	@sqlite3 backend/db.sql ".dump" > ".db_backup/goose_backup.sql"
	@echo "✅ Backup updated in .db_backup/ (goose_backup.db & goose_backup.sql)"

version:
	@test -n "$(V)" || (echo "Usage: make version V=0.2.0" && exit 1)
	uv run python scripts/set_version.py $(V)
