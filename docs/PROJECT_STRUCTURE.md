# Project Structure Specification: Goose

This document details the architecture and repository layout for the Goose application. **FastAPI** serves as the single source of truth for database access and business logic, with the **Angular Web App** (`web/`) acting as the client application consuming backend REST API endpoints.

---

## Workspace Directory Layout

```
goose/
├── docs/                      # Architectural & design specifications
│   ├── API_DESIGN.md          # REST API endpoints, schemas, and sync specifications
│   ├── DATABASE_DESIGN.md     # Relational schema, ER diagram, and SQLite configuration
│   ├── PERSONAL_ACCOUNTING_SPECIFICATION.md # Personal accounting spec & incremental coding plan
│   ├── PROJECT_STRUCTURE.md   # System architecture and workspace layout (this document)
│   └── TODO_EARNINGS_AND_ANALYST_RATINGS.md # Temporary feature backlog for sentiment tracking
│
├── shared/                    # Shared Python package (goose-shared)
│   ├── shared/
│   │   ├── schemas/           # Pydantic response/request models
│   │   │   ├── accounting/    # account.py, category.py, transaction.py, analytics.py, recurring.py, projection.py
│   │   │   ├── stock.py       # StockBaseSchema, StockCreateRequest, StockResponse
│   │   │   ├── price.py       # StockPriceResponse, StockChangeResponse, StockEarningResponse
│   │   │   ├── dividend.py    # StockDividendResponse, StockDividendCreate
│   │   │   └── sync.py        # StockSyncResult, StockSyncSummary
│   │   ├── enums.py           # Shared enums (Currency, AccountType, PaymentStrategy, CategoryType, TransactionType, TransactionStatus, RecurrenceFrequency, BudgetAlertLevel)
│   │   └── __init__.py
│   └── pyproject.toml         # Package definition (name: goose-shared)
│
├── backend/                   # FastAPI REST API & Database server (goose-backend)
│   ├── app/                   # Server codebase
│   │   ├── api/               # API router & endpoint modules (/api/v1)
│   │   │   ├── api.py         # Root /api/v1 router
│   │   │   └── endpoints/     # stocks.py, accounting/{accounts,categories,transactions,analytics,recurring,projections}.py
│   │   ├── core/              # Global configuration & SQLite database engine
│   │   │   ├── config.py      # Env vars & settings (DATABASE_URL, SQL_ECHO, CORS_ORIGINS)
│   │   │   ├── database.py    # Engine (WAL mode, busy timeout, PRAGMA foreign_keys=ON) & get_db generator
│   │   │   └── market.py      # Timezone-aware exchange trading hours & currency derivation
│   │   ├── crud/              # Database queries & persistence (stock.py, accounting_{account,category,transaction}.py)
│   │   ├── services/          # Business logic & integrations
│   │   │   ├── stock_sync.py  # Vectorized incremental yfinance batch pipeline
│   │   │   ├── accounting_ledger.py      # Atomic balance deltas, pending adjustments, validation
│   │   │   ├── accounting_analytics.py   # Category summary, monthly breakdown, budgets, pacing
│   │   │   ├── accounting_recurring.py   # Recurrence clamping, MEC/annual cost, idempotent posting
│   │   │   └── accounting_projections.py # Credit card cycles, cash flow simulation, liquidity summary
│   │   └── main.py            # FastAPI entry point & ASGI config
│   ├── migrations/            # Alembic migration scripts
│   ├── tests/                 # Stdlib unittest suite (stock & accounting coverage)
│   ├── alembic.ini            # Alembic configuration
│   ├── models.py              # SQLModel tables (Stock*, AnalystPriceTarget, Accounting*, CreditCardProfile, RecurringTransaction)
│   ├── dependencies.py        # Re-export compatibility layer
│   ├── db.sql                 # SQLite database file (server-only, not shared at root)
│   ├── pyproject.toml         # Backend deps (fastapi, sqlmodel, yfinance, alembic, goose-shared)
│   └── README.md
│
├── web/                       # Angular Web Application (Material 3 + SCSS)
│   ├── src/
│   │   ├── app/
│   │   │   ├── core/
│   │   │   │   ├── models/    # stock.model.ts, accounting.model.ts (mirroring shared/ schemas)
│   │   │   │   ├── services/  # stock.service.ts, accounting.service.ts (HttpClient)
│   │   │   │   └── tokens/    # api-base-url.token.ts (/api/v1 base URL token)
│   │   │   ├── features/
│   │   │   │   ├── accounting/ # accounting-shell/, overview/, accounts/, transactions/, analytics/, recurring/
│   │   │   │   └── stocks/     # stock-create/
│   │   │   ├── app.config.ts  # App providers (Router, HttpClient, SSR hydration, icon font)
│   │   │   └── app.routes.ts  # Route definitions (default redirect -> /accounting/overview)
│   │   ├── material-theme.scss # Angular Material 3 theme configuration
│   │   ├── _mixins.scss       # Responsive breakpoint mixins
│   │   └── styles.scss        # Global styles & lightweight layout helpers
│   ├── public/                # Static public assets (favicon.svg)
│   ├── proxy.conf.json        # Dev server proxy (/api/v1 -> backend:8000)
│   ├── angular.json           # Angular build & SCSS schematic configuration
│   ├── eslint.config.js       # Angular ESLint + Prettier flat config
│   ├── .prettierrc            # Prettier formatting rules
│   ├── AGENTS.md              # Angular framework coding guidelines
│   ├── package.json           # Node dependencies & scripts
│   └── README.md
│
├── scripts/
│   └── set_version.py         # Sync single SemVer version across all components
├── experiment/                # Research & algorithmic prototyping
├── typings/                   # Local typing stubs for untyped libraries (yfinance)
├── .zed/settings.json         # Zed IDE workspace settings
├── AGENTS.md                  # Project-wide agentic coding guidelines
├── VERSION                    # Single source of truth for application version
├── CHANGELOG.md               # Release history (Keep a Changelog)
├── pyproject.toml             # uv workspace root + unified Ruff & Pyright config
├── uv.lock                    # Single shared lock file for all Python packages
├── Makefile                   # Convenience commands (run, check, format, backup, version)
└── README.md                  # Project overview
```

---

## Architectural Workflow

```mermaid
graph TD
    Shared["shared/ (goose-shared)<br>Pydantic schemas & enums"]
    DB[("SQLite (backend/db.sql)")] <--> Backend["FastAPI Backend Server (goose-backend)"]
    Shared --> Backend
    Shared -.->|Mirrored as TypeScript interfaces| Angular["Angular Web Client (web/)"]
    Backend <-->|HTTP REST / HttpClient| Angular
```

### 1. Shared Package (`shared/`)
- Contains **Pydantic schemas** (API request/response models) and **enums**.
- Managed as a **uv workspace member** (`goose-shared`).
- The backend uses these schemas as FastAPI response models.
- `shared/shared/schemas/` serves as the **source of truth** for matching TypeScript interfaces in `web/src/app/core/models/`.

### 2. Database & Server (`backend/`)
- **FastAPI** is the **exclusive** manager of `db.sql`.
- `db.sql` lives inside `backend/` — it is a server implementation detail; clients never connect directly.
- `core/config.py` reads `DATABASE_URL`, `SQL_ECHO`, and `CORS_ORIGINS` from environment variables.
- `core/database.py` creates the engine with WAL mode, busy timeout, and `PRAGMA foreign_keys=ON`.
- `core/market.py` provides timezone-aware session status and market-currency derivation for Thai and US exchanges.
- `services/stock_sync.py` executes batched, vectorized yfinance downloads to minimize network requests.
- `services/accounting_*.py` implements atomic ledger mutations, analytics/budget pacing, recurrence scheduling, credit card billing projections, and daily checking cash flow forecasting.
- The server runs as an independent process: `uvicorn app.main:app --reload`.

### 3. Angular Web Client (`web/`)
- Built with **Angular** (Standalone Components, Signals), **Angular Material (Material 3)**, and **SCSS** (no Tailwind CSS).
- Communicates with the backend via `HttpClient` services in `src/app/core/services/`.
- TypeScript interfaces in `src/app/core/models/` mirror `shared/shared/schemas/` for end-to-end type safety.
- CORS is configured on the FastAPI server to allow requests from the Angular development server.

---

## uv Workspace Setup

A single `pyproject.toml` at the root declares all Python packages as workspace members and holds the unified `[tool.pyright]` and `[tool.ruff]` configurations. `uv` handles dependency resolution across all members with one shared `uv.lock` file.

```toml
# goose/pyproject.toml  (root)
[tool.uv.workspace]
members = ["shared", "backend"]

[tool.pyright]
include = ["backend", "shared"]
extraPaths = ["shared", "backend"]

[tool.ruff]
line-length = 88
target-version = "py312"
```

```toml
# goose/shared/pyproject.toml
[project]
name = "goose-shared"
version = "0.2.0"
requires-python = ">=3.12"
```

```toml
# goose/backend/pyproject.toml
[project]
name = "goose-backend"
dependencies = [
    "goose-shared",   # resolved from workspace automatically
    "fastapi[standard]",
    "sqlmodel",
    "yfinance",
    "alembic",
]
```

---

## Root `Makefile`

The root [`Makefile`](../Makefile) provides unified commands across all modules:

* **Run:** `make sync`, `make backend`, `make web`
* **Check & Test:** `make check` (`make check-backend` for Ruff + Pyright; `make check-web` for Prettier + ESLint + TypeScript), `make test-backend` (`unittest` suite)
* **Format:** `make format` (`make format-backend`, `make format-web`)
* **Maintenance:** `make backup`, `make version V=x.y.z`

---

## Advantages of this Structure

| Concern | Approach |
|:---|:---|
| **Single source of truth for DB** | Only `backend/` touches `db.sql`. |
| **Single source of truth for API contract** | Pydantic schemas live in `shared/`, mirrored to TypeScript interfaces in `web/`. |
| **Single version number** | Root `VERSION` synced across `shared/`, `backend/`, and `web/` via `make version V=x.y.z`. |
| **Lean dependencies** | Each package has its own `pyproject.toml` / `package.json`. |
| **One Python lock file** | `uv` workspace manages a single `uv.lock` at the root. |
| **API-first development** | Backend endpoints are defined and tested via OpenAPI/Swagger before frontend integration. |
| **Portability** | `DATABASE_URL` in `core/config.py` makes DB backend swappable (SQLite $\rightarrow$ PostgreSQL). |
| **Developer experience** | `Makefile` provides unified `run`, `check`, `format`, `backup`, and `version` commands. |
