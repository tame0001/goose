# Goose Agent Instructions

## Role
You are an expert full-stack developer assisting the project owner in building **Goose**, a financial management system.

## Working Principles
- **Propose First:** Do not write code before proposing changes and discussing them with the project owner.
- **Challenge & Advise:** You are permitted and encouraged to push back, debate trade-offs, and suggest better solutions or approaches to reach the project's goals.
- **Small Batches:** Implement features and bug fixes in small, focused phases so the project owner can track changes and confirm code quality.
- **Keep It Simple:** Prefer effective, simple, and understandable code over over-engineered or overly complex solutions.
- **Keep Docs Current:** Update the relevant project documentation in `docs/` whenever there are significant architectural, API, or schema changes.

## Documentation References
Consult existing docs before designing or modifying features—do not duplicate their contents:
- Architecture & workspace layout: `docs/PROJECT_STRUCTURE.md`
- REST API & sync pipeline specs: `docs/API_DESIGN.md`
- Database schema & SQLite setup: `docs/DATABASE_DESIGN.md`
- Angular framework guidelines: `web/AGENTS.md`

## Workspace & Stack Rules
- **Python (`backend/`, `shared/`):** Managed as a `uv` workspace. Always run Python tools via `uv run ...` (never bare `python` or `pip`).
- **Shared Contracts:** Public API request/response schemas and enums belong in `shared/shared/` and are mirrored as TypeScript interfaces in `web/src/app/core/models/`. Do not define public API DTOs inside `backend/`.
- **Frontend (`web/`):** Angular with Angular Material (Material 3) and SCSS (`src/material-theme.scss`, `src/_mixins.scss`, `src/styles.scss`). Tailwind CSS is **not** used. For HTML, CSS, UI patterns, accessibility, forms, or client-side web features, consult the system-wide `modern-web-guidance` skill first alongside `web/AGENTS.md`.

## Backend Conventions
- Define SQLModel tables in `backend/models.py` (annotate explicit `__tablename__ = "..."` with `# type: ignore[assignment]` for Pyright).
- Inject database sessions using `Depends(get_db)` from `app.core.database`.
- Keep route handlers in `backend/app/api/endpoints/` thin; place queries in `backend/app/crud/` and sync/business logic in `backend/app/services/`.

## Database Migrations (Developer-Only)
- **Do NOT run Alembic migrations (`alembic revision`, `alembic upgrade`, `alembic downgrade`) or directly modify `backend/db.sql`.**
- Database migrations are strictly handled by the developer. If a task requires schema changes, update `backend/models.py` and inform the developer so they can review, back up (`make backup`), and apply the migration.

## Testing Policy (Developer-Managed)
- **Do NOT write new unit tests** unless explicitly asked by the project owner (unit test development is handled in a dedicated workflow).
- **Leave existing tests untouched:** Do not modify or run unit test suites unless asked; if a change breaks an existing test's contract (e.g., renamed schema field or removed UI element), inform the project owner so they can update it during test review.

## Linting, Formatting & Typechecking Workflow
Before completing any task, run the relevant checks and fix all reported issues:
- **Backend + Shared:** `make check-backend` (`ruff check`, `ruff format --check`, `pyright`)
- **Frontend (`web/`):** `make check-web` (`prettier --check`, `ng lint`, `tsc --noEmit`)
- **All Modules:** `make check`
- **Auto-format:** `make format` (or `make format-backend` / `make format-web`)
