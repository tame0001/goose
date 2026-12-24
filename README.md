# Goose 🪿

**Goose** is a financial management, dividend investing, and stock analysis platform. It uses an API-first monorepo to track stock fundamentals, daily OHLCV prices, dividend distributions, and portfolio analysis across US and Thai markets.

---

## Features

### Current Features
* **Multi-Market Stock Tracking (US & Thailand):** Register and manage stocks across US and Thai markets.
* **Automated Price & Dividend Sync:** Automatically fetches historical daily prices and dividend payouts from Yahoo Finance with market-hours awareness.
* **Web Interface (Early Stage):** Add new stocks through the Angular web app with automatic historical data backfill.

### Planned Features
* **Stock Detail Views:** Dedicated pages for each stock with price history, dividends, earnings, guidance, and analyst ratings.
* **Personal Finance & Cash Flow Projection:** Track recurring income and expenses to project income-to-expense coverage and monthly liquidity.
* **Personal Wealth Dashboard:** Unified overview bridging personal finance (cash & liabilities) and investments (equities & dividends).
* **Passive Income Coverage (FI Tracker):** Measure what percentage of recurring living expenses is covered by projected dividend income.
* **Dividend & Financial Report Calendar:** Timeline of upcoming ex-dividend dates, dividend payouts, and earnings release dates.
* **Valuation Signals & Quantitative Optimizer:** Highlight attractive entry valuations and optimize portfolio allocation under risk constraints.
* **Investment Decision Journal & Benchmarks:** Record buy/sell decisions with your thesis and compare performance against index benchmarks (e.g., S&P 500, SET) to separate **skill from luck**.
* **Multi-Currency FX Tracking (USD ↔ THB):** View net worth in a unified base currency while separating investment returns from FX fluctuations.
* **Portfolio Rebalancing Guide:** Set target allocations (market/sector weights) and see where to deploy new savings to stay balanced.
* **Tax Calculation (US & Thailand):** Estimate and track investment tax obligations across US and Thai rules (dividend withholding, tax credits, capital gains).
* **Frontend Redesign (Google Stitch):** Redesign the Angular web interface (`web/`) using Google Stitch.
* **Automated OpenAPI Contract Generation:** Export `openapi.json` from FastAPI to auto-generate TypeScript interfaces for Angular (`openapi-typescript`) and Kotlin/Retrofit models for a future Android app.
* **Test Scheme Redesign (Backend & Frontend):** Review and redesign the test suites across `backend/` (e.g., migrating from `unittest` to `pytest`) and `web/` (Vitest).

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
* **Personal Accounting Specification:** [`docs/PERSONAL_ACCOUNTING_SPECIFICATION.md`](docs/PERSONAL_ACCOUNTING_SPECIFICATION.md)
* **Codebase Audit Report:** [`docs/CODE_AUDIT_REPORT.md`](docs/CODE_AUDIT_REPORT.md)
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
