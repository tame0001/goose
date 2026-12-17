# Changelog

All notable changes to **Goose** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- **Backend (`backend/`):** Applied Alembic migration (`70e474035c46`) to add `stock_guidance` and missing `stock_earning` columns.
- **Backend (`backend/`):** Made `_save_ticker_history` inserts idempotent for `StockPrice` and `StockDividend` (`BUG-02`).
- **Backend (`backend/`):** Sanitized `NaN` values across OHLCV, adjusted close, and dividend columns in `_save_ticker_history` (`BUG-03`).
- **Backend (`backend/`):** Returned an empty DataFrame from `_extract_ticker_df` when a ticker is absent from MultiIndex download results (`BUG-04`).
- **Backend (`backend/`):** Enabled `PRAGMA foreign_keys=ON` on SQLite connections in `set_sqlite_pragma` (`BUG-05`).
- **Backend (`backend/`):** Used market local dates instead of host `date.today()` in `sync_all_active_stocks` and `calculate_stock_changes` (`BUG-06`).
- **Backend (`backend/`):** Switched `get_close_price_on_date` and fallback latest-price lookups to `adj_close` for split/dividend-adjusted return calculations (`BUG-07`).
- **Backend (`backend/`):** Tracked explicit `quote_updated` flag in `_save_ticker_history` so empty sync responses report `skipped` instead of `updated` (`BUG-08`).
- **Backend (`backend/`):** Made `get_stock_by_symbol` deterministic (`yf_ticker` first, then unique local `ticker`) and returned `409 Conflict` on ambiguous local tickers (`BUG-09`).
- **Full Stack (`backend/`, `shared/`, `web/`):** Removed `/api/v1/stocks` trailing-slash `307` redirects, aligned `StockResponse` TypeScript types (`latest_price` as `string`, added `change`/`earning`), and synchronized length/non-blank validation across Pydantic and Angular (`BUG-10`).
- **Full Stack (`backend/`, `shared/`, `web/`):** Caught concurrent `IntegrityError` (`409 Conflict`) and surfaced non-blocking `sync_warning` on `StockResponse` and Angular toast notifications in `add_stock` (`BUG-11`).
- **Testing (`backend/`, `web/`):** Fixed stale Angular `app.spec.ts` assertion and added a 13-test stdlib `unittest` suite under `backend/tests/` (`make test-backend`) covering sync, CRUD, database pragmas, and API endpoints (`BUG-12`).
- **Security (`backend/`):** Restricted CORS `allow_origins` via configurable `CORS_ORIGINS` setting defaulting to local Angular dev origins (`BUG-13`).
- **Backend (`backend/`):** Eliminated N+1 queries in `get_all_stocks` (now 2 queries total), unified `StockResponse` mapping, and fixed `latest_price` fallback when `Stock.latest_price` is unset (`BUG-14`).
- **Web (`web/`):** Replaced hardcoded `localhost:8000` API URL with `API_BASE_URL` injection token (`/api/v1`) + dev `proxy.conf.json`, and switched SSR fallback route to `RenderMode.Client` (`BUG-15`).
- **Backend (`backend/`):** Updated `is_market_open` to a half-open `[open_time, close_time)` check so market open and session settled states never overlap (`BUG-16`).
- **Backend (`backend/`):** Added per-ticker SQLite savepoints (`session.begin_nested()`) and error isolation inside `sync_all_active_stocks` (`BUG-17`).
- **Web (`web/`):** Added `maxlength` validation error messages on `StockCreateComponent` fields and converted `'stock/new'` route to lazy-load via `loadComponent` (`BUG-18`).
- **Full Stack (`backend/`, `shared/`, `web/`):** Fixed `UTP.BK` currency data anomaly (`THB`), derived stock currency from market/country on the backend with market-compatibility validation (`422`), and removed `currency` from `StockCreateRequest` (`BUG-19`).
- **Workspace & Web (`web/`, repo root):** Updated `<title>` to `Goose` and removed legacy `budget/`, empty `tui/`, duplicate `backend/uv.lock`, and duplicate `backend/.venv/` (`BUG-20`).
- **Backend & Web (`backend/`, `web/`, `docs/`):** Added `max_digits=10` to `StockPriceBase` and `StockDividendBase` `Decimal` fields, aligned `volume` docs with SQLite `INTEGER`, and registered `material-symbols-outlined` default icon font in `appConfig` (`BUG-21`).
- **Backend (`backend/`):** Moved remaining stock/price/dividend queries and persistence into `app/crud/stock.py` and replaced route/CRUD `assert` checks with explicit error guards (`BUG-22`).

## [0.1.0] - 2026-12-01

### Added
- **Backend (`backend/`):** FastAPI REST API server (`/api/v1/stocks`), SQLModel ORM tables, SQLite WAL database, and Yahoo Finance incremental/batch sync pipeline.
- **Shared (`shared/`):** Shared Pydantic request/response schemas and enums (`goose-shared`).
- **Web (`web/`):** Angular application with Angular Material (Material 3), SCSS styling, and the `/stock/new` stock creation page.
- **Tooling & Workflow:** Unified `uv` workspace, Ruff + Pyright checks, Prettier + Angular ESLint + TypeScript checks, `Makefile` commands, `AGENTS.md`, and single-version sync (`VERSION` + `make version V=x.y.z`).
