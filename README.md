# Goose 🪿

**Goose** is a financial management, dividend investing, and stock analysis platform. It uses an API-first monorepo to track stock fundamentals, daily OHLCV prices, dividend distributions, and portfolio analysis across US and Thai markets.

---

## Architecture Overview

```mermaid
graph TD
    Shared["shared/ (goose-shared)<br>Pydantic schemas & enums"]
    DB[("SQLite (backend/db.sql)")] <--> Backend["FastAPI Backend (backend/)"]
    Shared --> Backend
    Shared -.->|Mirrored as TS interfaces| Web["Angular Web Client (web/)"]
    Backend <-->|HTTP REST| Web
```

---

## Repository Overview

| Path | Description |
| :--- | :--- |
| [`backend/`](backend/README.md) | FastAPI REST API server, SQLModel ORM, Yahoo Finance sync pipeline, and SQLite database (`db.sql`). |
| `shared/` | Shared Pydantic request/response schemas and enums (`goose-shared`). |
| [`web/`](web/README.md) | Angular web application using Angular Material (Material 3) and SCSS. |
| `docs/` | Architecture, REST API, and database design specifications. |

For the full workspace layout and rationale, see [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md).

---

## Key Documentation

* **Project Architecture:** [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md)
* **REST API & Sync Pipeline:** [`docs/API_DESIGN.md`](docs/API_DESIGN.md)
* **Database Schema & SQLite Setup:** [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md)
* **Portfolio Optimization Notes:** [`experiment/portfolio_optimization_idea.md`](experiment/portfolio_optimization_idea.md)

---

## Quick Start

### Prerequisites
* Python `>= 3.12` and [`uv`](https://github.com/astral-sh/uv)
* Node.js and `npm` (for `web/`)

### Setup
```bash
make sync                     # Sync Python uv workspace (backend + shared)
npm --prefix web install      # Install Angular web dependencies
```

### Run Locally
```bash
make backend                  # FastAPI server → http://127.0.0.1:8000 (Swagger: /docs)
make web                      # Angular dev server → http://localhost:4200
```

### Quality Checks & Maintenance
```bash
make check                    # Run all lint, format-check, and typecheck targets
make format                   # Auto-format Python (Ruff) and Angular (Prettier)
make backup                   # Snapshot backend/db.sql into .db_backup/
```
