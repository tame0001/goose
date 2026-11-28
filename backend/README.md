# Goose Backend (`goose-backend`)

FastAPI REST API server for Goose. Owns the SQLite database (`db.sql`), SQLModel ORM tables, CRUD queries, and Yahoo Finance market data synchronization.

---

## Folder Structure

```text
backend/
├── app/
│   ├── api/            # FastAPI routers & endpoint handlers (/api/v1)
│   ├── core/           # App config, SQLite WAL engine, & market trading hours
│   ├── crud/           # Database query logic
│   ├── services/       # Yahoo Finance incremental & batch sync pipeline
│   └── main.py         # FastAPI ASGI application & CORS setup
├── migrations/         # Alembic database migration scripts
├── models.py           # SQLModel database table definitions
├── db.sql              # Local SQLite database (WAL mode)
├── alembic.ini         # Alembic configuration
└── pyproject.toml      # Package dependencies (uv workspace member)
```

Public API request/response schemas and enums live in `../shared/` (`goose-shared`).

---

## Running Locally

From the repository root:

```bash
make backend
# or directly:
cd backend && uv run uvicorn app.main:app --reload
```

* API Base URL: `http://127.0.0.1:8000/api/v1`
* Interactive Swagger Docs: `http://127.0.0.1:8000/docs`

---

## Database & Migrations

Always back up `db.sql` before applying schema changes:

```bash
make backup
```

Generate and apply Alembic migrations from `backend/`:

```bash
cd backend
uv run alembic revision --autogenerate -m "describe change"
uv run alembic upgrade head
```

---

## Linting, Formatting & Typechecking

Run from the repository root:

```bash
make check-backend            # Runs ruff check, ruff format --check, and pyright
make format-backend           # Auto-formats backend/ and shared/ with Ruff
```

---

## Related Documentation

* [`../docs/API_DESIGN.md`](../docs/API_DESIGN.md) — Endpoint specifications and sync pipeline behavior
* [`../docs/DATABASE_DESIGN.md`](../docs/DATABASE_DESIGN.md) — Schema design, constraints, and SQLite configuration
