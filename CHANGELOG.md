# Changelog

All notable changes to **Goose** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Web & Tooling (`web/`, `scripts/`):** Added a version badge next to the Goose brand in the top bar (`web/src/app/core/version.ts`, automatically synced by `scripts/set_version.py`).
- **Full Stack (`shared/`, `backend/`, `web/`):** Added the 60-day Liquid Cash Trend & Projection endpoint (`GET /api/v1/accounting/projections/liquid-cash-trend`, `-30d` actuals to `+30d` projected with itemized daily events), installed Apache ECharts (`echarts/core`) with a reusable SSR-safe `<app-echart>` wrapper, and added a full-width blue Liquid Cash chart on `/accounting/overview` with green inflow / red outflow markers and rich hover tooltips.
- **Web (`web/`):** Added a dedicated **Settings** tab (`/accounting/settings`) housing the Transaction Categories manager with expandable Level 2 groups (collapsed by default), Level 3 subcategory CRUD, and live Material icon preview.
- **Full Stack (`shared/`, `backend/`, `web/`):** Added account interest rate history (`AccountInterestRate` table, `InterestPayoutCycle` enum, `GET/POST/DELETE /api/v1/accounting/accounts/{id}/interest-rates`), payout/payment schedule fields (`interest_payout_cycle`, `interest_payout_day`), projected interest inflows in the 60-day liquid cash trend, the **Interest** schedule & rate-history dialog (APY for checking/savings, APR for debt), a 14-day due-window inline **Record** link on checking/savings cards, and the pre-filled **Record Interest** flow (plus a manual **Record Interest** button inside the dialog).
- **Full Stack (`shared/`, `backend/`, `web/`):** Added `notes`, Savings `target_balance` (with goal progress bar), and Credit Card `warning_threshold` columns on `AccountingAccount`, wired across shared schemas, CRUD, the tailored per-type Add/Edit Account dialog, and account cards.
- **Full Stack (`shared/`, `backend/`, `web/`):** Added optional **fee or interest expense** pairing on Transfer creation in **Add Transaction**, and editable `initial_balance` on `PATCH /api/v1/accounting/accounts/{id}` (locked by default with an explicit Unlock toggle in **Edit Account**).

### Changed
- **Web (`web/`):** Updated `web/public/favicon.svg` to render the navbar's `🪿` goose emoji.
- **Full Stack (`shared/`, `backend/`, `web/`):** Replaced **30d Safe-to-Spend**, **Lowest 30d Balance**, and posted-only **Credit Card Debt** KPIs with **90d Total Liability** and a consolidated **Cash Ratio** card (`30d` / `90d` / `365d` horizons) on `/accounting/overview` (`GET /projections/liquidity-summary`), backed by unified horizon-based liability and cash-ratio helpers.
- **Full Stack (`backend/`, `web/`):** Standardized the **Liquid Cash** definition (`LIQUID_CASH_ACCOUNT_TYPES`: `checking`, `savings`, `cash`), excluding `investment_cash` from liquidity KPIs, the 60-day chart, and the `/accounting/accounts` Cash summary.
- **Web (`web/`):** Updated `/accounting/accounts` currency summary cards to show **Cash** (incl. pending), **Short-Term Debt (90d)**, and **Total Liability**, added an account-group filter bar with grouped account-type sections, merged credit card bill projections & utilization directly into each credit card's card, and moved **Deactivate** / **Reactivate** buttons into the **Edit Account** dialog.
- **Backend (`backend/`):** Allowed deleting default seeded categories in `delete_category` as long as they have no subcategories, transactions, or recurring rules; split default income seeds into **Active Income** (`work`), **Investment Income** (`trending_up`), and **Rewards & Other Income** (`redeem`).
- **Web (`web/`):** Set the Dashboard 60-day Liquid Cash chart Y-axis to start at `$0`, updated the **Total Liquid Cash** KPI subtitle to show the checking subtotal (`$X.XX from checking`), renamed UI account labels (`Investment Cash` → `Investment`, `Loan` → `Debt`), hid `EUR` from `CURRENCY_OPTIONS` (`USD`, `THB`), and removed the subtitle and **Seed Defaults** button from the Settings Transaction Categories card.
- **Web (`web/`):** Upgraded the **Add/Edit Transaction** dialog with Angular Material Datepicker (`provideNativeDateAdapter()`), full-width searchable Account / To Account autocomplete (blank default on create), dynamic currency symbol prefixes on Account and Transaction amount inputs, and split **Category** (Level 2) + **Subcategory** (Level 3) dropdowns filtered by type and parent; upgraded recurring category dropdowns to grouped `<mat-optgroup>` menus.
- **Full Stack (`backend/`, `web/`):** Included pending transactions in credit card utilization (`project_credit_card_bills`), removed redundant debt and warning threshold rows on credit card cards when the utilization bar is shown, and overlaid the warning threshold marker directly on the utilization bar.

### Removed
- **Full Stack (`shared/`, `backend/`, `web/`):** Removed `_discretionary_estimate`, `CreditCardCycleBill.discretionary_estimate`, `include_discretionary_*` projection query parameters, and both discretionary-estimate UI toggles so credit card and cash-flow projections strictly reflect logged transactions and scheduled recurring rules.
- **Web (`web/`):** Replaced the per-account cash-flow table, summary/buffer strip, safety-buffer chart line, and **Upcoming Obligations** panel on `/accounting/overview` with the full-width 60-day Liquid Cash chart.

### Fixed
- **Backend (`backend/`):** Updated `project_credit_card_bills` so unpaid prior/opening credit card balances (including `initial_balance`) project as the **Closed Statement** payment due (or carry into the open cycle if past due) and clear automatically as transfer payments are posted.

## [0.2.0] - 2026-12-20

### Added
- **Full Stack (`shared/`, `backend/`):** Added Personal Accounting Iteration 1 enums, shared `Account` and `Category` Pydantic schemas (`shared/shared/schemas/accounting/`), `AccountingAccount` and `AccountingCategory` SQLModel tables registered in Alembic `env.py`, and unit tests.
- **Backend (`backend/`):** Added Personal Accounting Iteration 2 CRUD modules, hierarchy/uniqueness validation, idempotent default category seeder, `/api/v1/accounting/accounts` and `/api/v1/accounting/categories` endpoints, and API tests.
- **Full Stack (`shared/`, `backend/`):** Added Personal Accounting Iteration 3 `AccountingTransaction` model, shared transaction schemas, atomic balance ledger service (Asset/Liability signs, `PENDING` `available_balance`, strict `category_type` matching, inactive account guards), `/api/v1/accounting/transactions` endpoints, category delete protection, and unit/API tests.
- **Full Stack (`shared/`, `backend/`):** Added Personal Accounting Iteration 4 `BudgetAlertLevel` enum, analytics Pydantic schemas, `accounting_analytics` service (category summary with parent rollup, monthly breakdown, budget status, and month-end clamped pacing), `/api/v1/accounting/analytics` endpoints, and tests.
- **Web (`web/`):** Added Personal Accounting Iteration 5a TypeScript models, `AccountingService`, lazy-loaded `/accounting` shell with navbar link, Accounts view (per-currency summaries, add/edit/deactivate dialog, default category seeding), and unit tests.
- **Web (`web/`):** Added Personal Accounting Iteration 5b Transactions ledger view (filter bar, accessible Material table, edit/delete actions), dynamic Expense/Income/Transfer dialog, and unit tests.
- **Web (`web/`):** Added Personal Accounting Iteration 6 Analytics & Budgets view (`/accounting/analytics` with pacing cards, category breakdown bars, monthly budget targets dialog with threshold badges, income vs. expense trend table), and unit tests.
- **Full Stack (`shared/`, `backend/`):** Added Personal Accounting Iteration 7a `RecurringTransaction` model, transaction recurrence FK/uniqueness, shared recurring schemas, recurrence engine (month-end clamping, MEC/annual cost, idempotent `post-now`/`sync-due`, renewal alerts), `/api/v1/accounting/recurring` endpoints, and tests.
- **Web (`web/`):** Added Personal Accounting Iteration 7b Recurring & Subscriptions hub (`/accounting/recurring` with per-currency run-rate cards, 7-day renewal alerts, upcoming list, `Post Now` override dialog, `Sync Due`, add/edit rule dialog), service methods, and unit tests.
- **Full Stack (`shared/`, `backend/`):** Added Personal Accounting Iteration 8a `CreditCardProfile` model, profile upsert endpoint (`PUT /accounts/{id}/credit-card-profile`), credit card billing-cycle projection engine (`GET /projections/credit-card-bills` with payment subtraction, open-cycle recurring, opt-in discretionary run-rate, strategies, and utilization warning), and tests.
- **Web (`web/`):** Added Personal Accounting Iteration 8b `CreditCardProfileDialogComponent` and Credit Card Bill Projections section (utilization bars, high-utilization badge, discretionary toggle, closed/open cycle bills) in `/accounting/accounts`, service methods, and unit tests.
- **Full Stack (`shared/`, `backend/`, `web/`):** Added Personal Accounting Iteration 9 cash flow forecast & liquidity summary schemas, daily checking cash flow simulation (`GET /projections/cash-flow` combining recurring rules and credit card bills without double counting), per-currency liquidity summary (`GET /projections/liquidity-summary` with safe-to-spend and overdraft/buffer risk flags), `/accounting/overview` default command center dashboard (hero KPI cards, cash flow timeline with horizon/event toggles, upcoming obligations with `Post Now`), and backend/frontend tests.
- **Web (`web/`):** Set `/accounting/overview` (labeled **Dashboard**) as the default app landing page, linked the top-bar brand to `/`, reordered navigation with **Accounting** first, and replaced the stock Angular icon with a custom Goose SVG favicon (`web/public/favicon.svg`).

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
