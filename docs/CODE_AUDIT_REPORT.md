# Goose Codebase Audit Report

**Audit Date:** 2026-12-08  
**Codebase Version:** `0.1.0`  
**Scope:** `backend/`, `shared/`, `web/`, `scripts/`, `docs/`, `backend/db.sql`  
**Static Check Baseline (Observed):**
- `uv run --offline --no-sync ruff check backend shared` → **Passed** (0 errors)
- `uv run --offline --no-sync ruff format --check backend shared` → **Passed** (20 files formatted)
- `uv run --offline --no-sync pyright` → **Passed** (0 errors, 0 warnings)
- `make check-web` (`prettier`, `ng lint`, `tsc`) → **Not executable in current environment** (`web/node_modules/.bin` is unpopulated; requires `npm --prefix web install`)

---

## 1. Executive Summary & Severity Counts

| Priority | Severity | Count | Summary |
| :--- | :--- | :---: | :--- |
| **P0** | Critical | 4 | Data-integrity blockers, schema drift, and unhandled runtime crashes during stock sync |
| **P1** | High | 7 | Enforced-FK gap, timezone/adj-close calculation bugs, and frontend–backend contract mismatches |
| **P2** | Medium | 7 | Broken test suite, permissive CORS, N+1 queries, SSR/URL config, and sync edge cases |
| **P3** | Low | 4 | Existing DB data anomaly, legacy directory clutter, model precision parity, and layering |
| **Total** | | **22** | |

---

## 2. Quick-Reference Index (Ranked by Priority)

| ID | Priority | Area | Title | Primary Location |
| :--- | :--- | :--- | :--- | :--- |
| [BUG-01](#bug-01) | **P0** | Database / Migrations | Unmigrated schema drift (`StockGuidance` & `StockEarning`) | [models.py](file:///home/tam/github/goose/backend/models.py#L207-L376) |
| [BUG-02](#bug-02) | **P0** | Sync Service | Non-idempotent inserts crash with `IntegrityError` | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L145-L183) |
| [BUG-03](#bug-03) | **P0** | Sync Service | Unhandled `NaN` values crash `Volume` cast / corrupt `Decimal` | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L114-L140) |
| [BUG-04](#bug-04) | **P0** | Sync Service | `_extract_ticker_df` MultiIndex fallback causes `KeyError` | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L81-L101) |
| [BUG-05](#bug-05) | **P1** | Database Core | SQLite `PRAGMA foreign_keys=ON` is missing | [database.py](file:///home/tam/github/goose/backend/app/core/database.py#L23-L29) |
| [BUG-06](#bug-06) | **P1** | Sync & Analytics | Host `date.today()` used instead of market local date | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L255-L284) |
| [BUG-07](#bug-07) | **P1** | Analytics / CRUD | Return changes use raw `close` instead of `adj_close` | [stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L27-L37) |
| [BUG-08](#bug-08) | **P1** | Sync Service | `has_updates` falsely reports `"updated"` on empty data | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L230-L336) |
| [BUG-09](#bug-09) | **P1** | CRUD Lookup | `get_stock_by_symbol` is non-deterministic across markets | [stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L9-L14) |
| [BUG-10](#bug-10) | **P1** | Web / API Contract | Trailing-slash 307 redirect, `Decimal` vs `number`, validation mismatch | [stock.service.ts](file:///home/tam/github/goose/web/src/app/core/services/stock.service.ts#L11) |
| [BUG-11](#bug-11) | **P1** | API Endpoints | `add_stock` commits before sync, swallows sync errors & races | [stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L126-L192) |
| [BUG-12](#bug-12) | **P2** | Testing | Broken Angular unit test & zero backend/shared tests | [app.spec.ts](file:///home/tam/github/goose/web/src/app/app.spec.ts#L4-L23) |
| [BUG-13](#bug-13) | **P2** | Security | Permissive CORS `allow_origins=["*"]` with credentials | [main.py](file:///home/tam/github/goose/backend/app/main.py#L26-L32) |
| [BUG-14](#bug-14) | **P2** | Performance / CRUD | N+1 queries in `get_all_stocks` & discarded `price_current` | [stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L87-L116) |
| [BUG-15](#bug-15) | **P2** | Web Config / SSR | Hardcoded `localhost:8000` URL & blanket SSR `Prerender` | [app.routes.server.ts](file:///home/tam/github/goose/web/src/app/app.routes.server.ts#L3-L8) |
| [BUG-16](#bug-16) | **P2** | Market Hours | Exact `close_time` boundary overlap & missing holiday logic | [market.py](file:///home/tam/github/goose/backend/app/core/market.py#L71-L98) |
| [BUG-17](#bug-17) | **P2** | Sync Transactions | No per-ticker savepoint; queries before `session.commit()` | [stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L330-L354) |
| [BUG-18](#bug-18) | **P2** | Web UI / Routing | Missing `maxlength` error messages & eager route import | [stock-create.component.html](file:///home/tam/github/goose/web/src/app/features/stocks/stock-create/stock-create.component.html#L32-L63) |
| [BUG-19](#bug-19) | **P3** | Database Data | Existing DB row `UTP.BK` (`THAILAND`) has `currency='USD'` | [db.sql](file:///home/tam/github/goose/backend/db.sql) |
| [BUG-20](#bug-20) | **P3** | Repo Hygiene | Legacy `budget/`, empty `tui/`, stale `backend/uv.lock`, `<title>Web</title>` | [index.html](file:///home/tam/github/goose/web/src/index.html#L5) |
| [BUG-21](#bug-21) | **P3** | Schema / UI Icons | Missing `max_digits` on price/dividend; Material Symbols icon check | [models.py](file:///home/tam/github/goose/backend/models.py#L102-L150) |
| [BUG-22](#bug-22) | **P3** | Architecture | Raw SQLModel queries in endpoint handlers & `assert` checks | [stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L99-L176) |

---

## 3. Detailed Findings

### P0 — Critical (Data Integrity & Runtime Crashes)

#### <a id="bug-01"></a>BUG-01: Unmigrated Schema Drift (`StockGuidance` and `StockEarning` Columns)
* **Files**: [backend/models.py](file:///home/tam/github/goose/backend/models.py#L207-L376), [feff48c4a0e5_update_analyst_target_add_earnings_and_.py](file:///home/tam/github/goose/backend/migrations/versions/feff48c4a0e5_update_analyst_target_add_earnings_and_.py#L57-L84), [backend/migrations/env.py](file:///home/tam/github/goose/backend/migrations/env.py#L9-L16)
* **Root Cause**: `backend/models.py` defines the `StockGuidance` table (`stock_guidance`) and 5 columns on `StockEarning` (`rev_estimate`, `rev_reported`, `rev_surprise_pct`, `data_source`, `is_verified`), but `backend/db.sql` is at Alembic revision `feff48c4a0e5`, which neither creates `stock_guidance` nor includes those 5 `stock_earning` columns.
* **Impact**: Any query, insert, or relationship traversal touching `StockEarning` or `StockGuidance` fails at runtime with `sqlite3.OperationalError: no such column / no such table`. Furthermore, generating a new migration for Personal Accounting would mix pending investment table changes into the accounting migration unless resolved first.
* **Recommended Fix**: Developer backs up the database (`make backup`), generates and inspects the pending investment migration (`uv run alembic revision --autogenerate -m "add_stock_guidance_and_earning_revenue"`), and applies `uv run alembic upgrade head`.

#### <a id="bug-02"></a>BUG-02: Non-Idempotent Inserts in `_save_ticker_history` Cause `IntegrityError`
* **File**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L145-L183) (and callers at [L226-L227](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L226-L227), [L330-L354](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L330-L354))
* **Root Cause**: `_save_ticker_history` blindly constructs new `StockPrice` and `StockDividend` ORM rows and calls `session.add(...)` without checking existing `(stock_id, date)` / `(stock_id, ex_date)` rows or using `INSERT OR IGNORE` / upsert.
* **Impact**: Re-running `sync_stock_data(..., force_full_year=True)`, overlapping date windows returned by `yfinance`, or re-syncing after partial updates triggers `sqlalchemy.exc.IntegrityError` on `uq_stock_price_stock_date` or `uq_stock_dividend_stock_date` and rolls back the entire commit (including other tickers in the same batch).
* **Recommended Fix**: Pre-query existing dates for `[min_date, max_date]` (or use SQLite `sqlite.insert(...).on_conflict_do_nothing(...)`) for both `StockPrice` and `StockDividend`.

#### <a id="bug-03"></a>BUG-03: Unhandled `NaN` Values Crash `Volume.astype(int)` and Corrupt `Decimal`
* **File**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L114-L140)
* **Root Cause**: Line 114 only calls `history.dropna(subset=["Close"])`. If `yfinance` returns rows where `Close` is present (or forward-filled) while `Open`, `High`, `Low`, `Adj Close`, `Volume`, or `Dividends` is `NaN`, line 138 (`valid_df["Volume"].astype(int)`) raises `pandas.errors.IntCastingNaNError`, and `Decimal(f"{v:.2f}")` produces `Decimal('NaN')` for OHLC/Dividends.
* **Impact**: Crashes stock syncs on thinly traded tickers, holidays/half-days, or partial Yahoo Finance feeds, or inserts `NaN` values into SQLite numeric columns.
* **Recommended Fix**: Drop rows with `NaN` in required OHLC columns (`["Open", "High", "Low", "Close"]`), fallback `Adj Close` per-row where missing, fill `Volume` `NaN`s with `0` before `.astype(int)`, and fill `Dividends` `NaN`s with `0.0`.

#### <a id="bug-04"></a>BUG-04: `_extract_ticker_df` Falls Back to Full MultiIndex DataFrame
* **File**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L81-L101)
* **Root Cause**: When `batch_df` has a `MultiIndex` (from `yf.download`) and `ticker` is missing from both level 0 and level 1 (e.g., an invalid or failed symbol in a multi-ticker download), `_extract_ticker_df` falls through to `return df` on line 101.
* **Impact**: `_save_ticker_history` receives a MultiIndex DataFrame whose columns are `(ticker, field)` rather than `"Close"`, raising `KeyError: ['Close']` and aborting the entire batch loop.
* **Recommended Fix**: Inside the `isinstance(df.columns, pd.MultiIndex)` branch, return `pd.DataFrame()` when `ticker` is not found instead of falling through to `return df`.

---

### P1 — High (Correctness, Integrity & Contract Bugs)

#### <a id="bug-05"></a>BUG-05: SQLite Foreign Key Enforcement (`PRAGMA foreign_keys=ON`) Is Missing
* **File**: [backend/app/core/database.py](file:///home/tam/github/goose/backend/app/core/database.py#L23-L29)
* **Root Cause**: `set_sqlite_pragma` sets `journal_mode=WAL`, `synchronous=NORMAL`, and `busy_timeout=30000`, but omits `PRAGMA foreign_keys=ON;`. SQLite disables foreign key checks by default on every connection.
* **Impact**: Orphaned child records or invalid `stock_id` / `account_id` / `category_id` references succeed silently. This is a critical prerequisite before implementing Personal Accounting tables.
* **Recommended Fix**: Add `cursor.execute("PRAGMA foreign_keys=ON;")` inside `set_sqlite_pragma`.

#### <a id="bug-06"></a>BUG-06: Host `datetime.date.today()` Used Instead of Market Local Date
* **Files**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L255-L284), [backend/app/crud/stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L64)
* **Root Cause**: `sync_all_active_stocks` uses `today = datetime.date.today()` (host OS date) to compute `end_date = today + timedelta(days=1)` while `_evaluate_sync_need` computes `start_date` in the market's local timezone (`Asia/Bangkok` or `America/New_York`). Similarly, `calculate_stock_changes` uses host `datetime.date.today()`.
* **Impact**: When running on a US host in the evening (e.g., 19:00 EST, which is already the next morning in Bangkok), `start_date` for a Thai SET stock can equal `end_date`, causing `yf.download` to fail or return empty data for that day.
* **Recommended Fix**: Compute `end_date` from the maximum `local_today` across stocks in each batch (or per market timezone), and use market-local date in `calculate_stock_changes`.

#### <a id="bug-07"></a>BUG-07: Return Percentage Calculations Use Raw `close` Instead of `adj_close`
* **File**: [backend/app/crud/stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L27-L37)
* **Root Cause**: `get_close_price_on_date` selects `StockPrice.close` rather than `StockPrice.adj_close`, directly contradicting the design decision documented in [docs/DATABASE_DESIGN.md](file:///home/tam/github/goose/docs/DATABASE_DESIGN.md#L204-L206).
* **Impact**: Any stock split (e.g., 10-for-1) or major special dividend causes false -90% drop readings in weekly/monthly/quarterly/yearly percentage changes.
* **Recommended Fix**: Update `get_close_price_on_date` (and the fallback in `calculate_stock_changes`) to use `adj_close` for historical comparison, or consistently compare adjusted vs. unadjusted prices appropriately.

#### <a id="bug-08"></a>BUG-08: `has_updates` Falsely Reports `"updated"` on Empty Sync Results
* **File**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L230), [L334-L336](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L334-L336)
* **Root Cause**: `has_updates = new_prices > 0 or new_divs > 0 or (stock.latest_price is not None)` evaluates `True` for any stock that already had a `latest_price` in the DB, even when `history` was completely empty (e.g., on a market holiday or failed ticker extraction).
* **Impact**: `StockSyncSummary.updated_count` is inflated with false positives (`Added 0 prices, 0 dividends`).
* **Recommended Fix**: Track an explicit `quote_updated: bool` return flag from `_save_ticker_history` (true only when `valid_df` is non-empty and `latest_price` was actually refreshed) and evaluate `new_prices > 0 or new_divs > 0 or quote_updated`.

#### <a id="bug-09"></a>BUG-09: `get_stock_by_symbol` Lookup Is Non-Deterministic Across Countries
* **File**: [backend/app/crud/stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L9-L14)
* **Root Cause**: `select(Stock).where(or_(Stock.yf_ticker == target, Stock.ticker == target)).first()` matches either `yf_ticker` or `ticker` in arbitrary DB order.
* **Impact**: If both `A` (USA, `yf_ticker='A'`) and `A` (THAILAND, `yf_ticker='A.BK'`) exist, querying `/api/v1/stocks/A` could return `A.BK` instead of `A`.
* **Recommended Fix**: Check exact `Stock.yf_ticker == target` first; only fall back to `Stock.ticker == target` (with optional `country` query param) if no `yf_ticker` matches.

#### <a id="bug-10"></a>BUG-10: Frontend–Backend Contract, Trailing Slash & Validation Mismatches
* **Files**:
  * [web/src/app/core/services/stock.service.ts](file:///home/tam/github/goose/web/src/app/core/services/stock.service.ts#L11)
  * [web/src/app/core/models/stock.model.ts](file:///home/tam/github/goose/web/src/app/core/models/stock.model.ts#L13-L27)
  * [web/src/app/features/stocks/stock-create/stock-create.component.ts](file:///home/tam/github/goose/web/src/app/features/stocks/stock-create/stock-create.component.ts#L49-L58)
  * [shared/shared/schemas/stock.py](file:///home/tam/github/goose/shared/shared/schemas/stock.py#L9-L22)
* **Root Cause**:
  1. `StockService.apiUrl` has no trailing slash (`.../stocks`), whereas FastAPI defines `@router.get("/")` and `@router.post("/")` ([stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L20)), causing `307 Temporary Redirect` on every `GET`/`POST` (which can break CORS preflight or strip bodies on some clients).
  2. `StockResponse.latest_price` in TypeScript is typed `number | null`, while Pydantic v2 serializes `Decimal` as a `string` (e.g. `"235.50"`); `change` and `earning` fields from `shared/shared/schemas/stock.py` are also omitted from `stock.model.ts`.
  3. Form limits mismatch DB constraints (`ticker`: Angular `maxLength(15)` vs DB `max_length=10`; `name`: Angular `maxLength(100)` vs DB `max_length=255`).
  4. `StockCreateRequest` in `shared/shared/schemas/stock.py` has no `min_length` or whitespace validation—submitting `"   "` passes `Validators.required` in Angular and `str` in Pydantic, saving an empty string `""` after `.strip()` in `add_stock`.
* **Recommended Fix**: Use `@router.get("")` / `@router.post("")` in FastAPI; align TS interfaces (`latest_price?: string | null`, add `change` & `earning`); add Pydantic `field_validator` / `min_length=1` / `max_length` constraints in `StockBaseSchema`; match Angular validators to schema constraints and reject whitespace-only inputs.

#### <a id="bug-11"></a>BUG-11: `add_stock` Commits Before Sync, Swallows Sync Errors & Lacks Race Handling
* **File**: [backend/app/api/endpoints/stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L126-L192)
* **Root Cause**:
  1. `add_stock` commits `Stock` to SQLite (`L167`) before calling `sync_stock_data(db, stock, force_full_year=True)` (`L171`), and never inspects the returned `StockSyncResult.status`. If `yf_ticker` is invalid or `yfinance` fails, the API still returns `201 Created` and the UI displays `"✅ Stock ... added! 1-year history synced."`.
  2. Duplicate checks (`L134-L153`) are vulnerable to concurrent race conditions (raising an unhandled `IntegrityError` -> HTTP 500 instead of 400/409).
  3. `sector` and `industry` (`L162-L163`) are not stripped, unlike `ticker` and `name`.
* **Recommended Fix**: Catch `IntegrityError` and return HTTP `409 Conflict`; strip optional string fields; surface sync warnings/errors in the response or fail/rollback if the ticker cannot be resolved (or document partial creation clearly).

---

### P2 — Medium (Tests, Security, Performance & Edge Cases)

#### <a id="bug-12"></a>BUG-12: Broken Frontend Unit Test & Zero Backend/Shared Test Coverage
* **File**: [web/src/app/app.spec.ts](file:///home/tam/github/goose/web/src/app/app.spec.ts#L4-L23) (and repository-wide absence of `tests/`)
* **Root Cause**: `app.spec.ts` still checks `expect(compiled.querySelector('h1')?.textContent).toContain('Hello, web')`, which fails against `web/src/app/app.html` (no `<h1>`, uses `RouterLink` without `provideRouter([])`). Meanwhile, `backend/` and `shared/` have zero `pytest` unit or integration tests.
* **Impact**: Regressions in sync logic, market hours, API contracts, and UI components go undetected.
* **Recommended Fix**: Update `app.spec.ts` to test actual `App` markup with `provideRouter([])`, add `StockCreateComponent` tests, and set up `pytest` + `httpx` TestClient in `backend/tests/`.

#### <a id="bug-13"></a>BUG-13: Overly Permissive CORS Configuration
* **File**: [backend/app/main.py](file:///home/tam/github/goose/backend/app/main.py#L26-L32)
* **Root Cause**: `allow_origins=["*"]` combined with `allow_credentials=True` allows any arbitrary website visited by the user's browser to make requests to `http://127.0.0.1:8000` (and is also non-standard per CORS spec when credentials are enabled).
* **Impact**: Security exposure once personal financial ledger and cash flow data are stored in Goose.
* **Recommended Fix**: Restrict `allow_origins` via `settings.CORS_ORIGINS` (defaulting to `["http://localhost:4200", "http://127.0.0.1:4200"]`).

#### <a id="bug-14"></a>BUG-14: N+1 Queries in `get_all_stocks` & Discarded `price_current` Fallback
* **Files**: [backend/app/crud/stock.py](file:///home/tam/github/goose/backend/app/crud/stock.py#L87-L116), [backend/app/api/endpoints/stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L64-L80)
* **Root Cause**: `get_all_stocks` loops over every `Stock` and executes 4–5 individual `SELECT` queries per stock inside `calculate_stock_changes` (N+1 pattern). Additionally, `calculate_stock_changes` returns `price_current` (falling back to `StockPrice.close` if `stock.latest_price is None`), but both `get_all_stocks` (`L94, L109`) and `read_stock` (`L64, L77`) ignore `price_current` and assign `latest_price=stock.latest_price`. `read_stock` also omits `earning=None` (present in `get_all_stocks` line 112).
* **Impact**: Latency scales linearly with watchlist size (`O(5N)` queries), and `latest_price` returns `null` if `Stock.latest_price` is unset despite `StockPrice` rows existing.
* **Recommended Fix**: Batch-fetch reference prices in `get_all_stocks`, return `Decimal(str(price_current))` when `stock.latest_price` is `None`, and reuse a shared `StockResponse` mapper helper.

#### <a id="bug-15"></a>BUG-15: Hardcoded `localhost:8000` API URL & Blanket SSR Prerendering
* **Files**: [web/src/app/core/services/stock.service.ts](file:///home/tam/github/goose/web/src/app/core/services/stock.service.ts#L11), [web/src/app/app.routes.server.ts](file:///home/tam/github/goose/web/src/app/app.routes.server.ts#L3-L8)
* **Root Cause**: `StockService` hardcodes `'http://localhost:8000/api/v1/stocks'` instead of using environment config or relative `/api/v1` proxy paths; `app.routes.server.ts` applies `RenderMode.Prerender` to `'**'`.
* **Impact**: Breaks deployments on non-localhost hosts/ports and causes SSR prerender builds to fail or render empty states once data-fetching dashboard views are added.
* **Recommended Fix**: Configure Angular `environments/` or Angular dev proxy (`/api/v1` -> `http://127.0.0.1:8000`), and switch dynamic data routes to `RenderMode.Client`.

#### <a id="bug-16"></a>BUG-16: Exact `close_time` Boundary Overlap & Missing Market Holiday Awareness
* **File**: [backend/app/core/market.py](file:///home/tam/github/goose/backend/app/core/market.py#L60-L98)
* **Root Cause**: Both `is_market_open` (`L71`, `open_time <= local_now.time() <= close_time`) and `is_session_settled` (`L98`, `local_now.time() >= schedule.close_time`) are inclusive at `close_time`, so at exactly 16:00:00 both functions return `True`. Furthermore, `MARKET_SCHEDULES` has no holiday awareness (expected per `DATABASE_DESIGN.md` §4.5, though on weekdays that are market holidays `_evaluate_sync_need` will repeatedly classify the prior day or holiday as missing and hit Yahoo Finance).
* **Impact**: Minor boundary ambiguity at the exact closing second and unnecessary yfinance calls on market holidays.
* **Recommended Fix**: Use half-open interval `schedule.open_time <= local_now.time() < schedule.close_time` in `is_market_open`, and track a `last_sync_attempted_at` or holiday check if needed to avoid repeated holiday retries.

#### <a id="bug-17"></a>BUG-17: Missing Per-Ticker Savepoints & Pre-Commit Read in Batch Sync
* **File**: [backend/app/services/stock_sync.py](file:///home/tam/github/goose/backend/app/services/stock_sync.py#L330-L354)
* **Root Cause**: In `sync_all_active_stocks`, all tickers in a batch share one transaction without `session.begin_nested()` savepoints, and `get_latest_price_date(session, stock.id)` (`L349`) executes before `session.commit()` (`L354`).
* **Impact**: If one ticker fails on commit, all tickers in that date batch roll back even though `results` already appended `"updated"` for earlier tickers. (And with `autoflush=True`, querying inside the loop flushes pending inserts prematurely per ticker.)
* **Recommended Fix**: Wrap each ticker's persistence in `with session.begin_nested():` (savepoint) and catch exceptions per ticker, committing cleanly and building `StockSyncResult` from the in-memory `seen_dates` max or post-commit query.

#### <a id="bug-18"></a>BUG-18: Missing `maxlength` Validation Messages & Eager Route Import
* **Files**: [web/src/app/features/stocks/stock-create/stock-create.component.html](file:///home/tam/github/goose/web/src/app/features/stocks/stock-create/stock-create.component.html#L32-L63), [web/src/app/app.routes.ts](file:///home/tam/github/goose/web/src/app/app.routes.ts#L1-L7)
* **Root Cause**: Template only renders `<mat-error>` for `required`, so when `maxlength` fails, the field turns red with no error text. `app.routes.ts` eagerly imports `StockCreateComponent` instead of lazy-loading (`loadComponent`) as required by `web/AGENTS.md`.
* **Impact**: Poor form UX on length errors and larger initial bundle size as features grow.
* **Recommended Fix**: Add `@if (form.controls.X.hasError('maxlength'))` error hints and convert routes to `loadComponent` / `loadChildren`.

---

### P3 — Low (Data Anomaly, Hygiene & Consistency)

#### <a id="bug-19"></a>BUG-19: Existing Data Anomaly in `backend/db.sql` (`UTP.BK` Currency)
* **Location**: [backend/db.sql](file:///home/tam/github/goose/backend/db.sql) (`stock` table row `id=3`)
* **Evidence**: Direct SQLite inspection shows row `3|UTP|UTP.BK|THAILAND|USD|8.95|2026-10-28 18:25:20.442382` — a Thai SET stock (`UTP.BK`, `country='THAILAND'`) stored with `currency='USD'` instead of `'THB'`.
* **Impact**: Any future currency-aware portfolio value or dividend summary will misclassify `UTP.BK` prices/dividends as USD instead of THB.
* **Recommended Fix**: Developer updates row `id=3` currency to `'THB'` after backing up `db.sql`, and consider validating/suggesting default currency per country in the backend or API.

#### <a id="bug-20"></a>BUG-20: Legacy Artifacts & Environment Hygiene
* **Locations**: `budget/` (old Angular + Tailwind prototype), `tui/` (empty directory), `backend/uv.lock` & `backend/.venv/` (leftover alongside root `uv.lock` & `.venv/`), [web/src/index.html](file:///home/tam/github/goose/web/src/index.html#L5) (`<title>Web</title>`)
* **Impact**: Confuses contributors/agents regarding active directories and workspace environments, and shows generic browser tab title `"Web"`.
* **Recommended Fix**: Archive or remove `budget/`, `tui/`, and duplicate `backend/uv.lock` / `backend/.venv/` if no longer needed; change `<title>Web</title>` to `<title>Goose</title>`.

#### <a id="bug-21"></a>BUG-21: Missing `max_digits` on Price/Dividend `Decimal` Fields & Icon Font Check
* **Files**: [backend/models.py](file:///home/tam/github/goose/backend/models.py#L102-L150), [web/src/index.html](file:///home/tam/github/goose/web/src/index.html#L16)
* **Root Cause**:
  1. `StockPriceBase` (`open`, `high`, `low`, `close`, `adj_close`) and `StockDividendBase` (`amount`) specify `decimal_places=2` without `max_digits` (unlike `Stock.latest_price` or `StockEarning`), and `volume: int` generates SQLite `INTEGER` rather than `BIGINT` documented in `DATABASE_DESIGN.md`.
  2. `web/src/index.html` loads Google Fonts `Material+Symbols+Outlined`, whereas `<mat-icon>` defaults to class `material-icons` unless `MatIconRegistry.setDefaultFontSetClass('material-symbols-outlined')` is configured. *(Needs visual check once `web/` dependencies are installed.)*
* **Recommended Fix**: Add `max_digits=10` (or `12`) when next updating `models.py`, align `DATABASE_DESIGN.md` on `volume` type, and verify/register `material-symbols-outlined` in `app.config.ts` or load `Material+Icons`.

#### <a id="bug-22"></a>BUG-22: Layering & Defensive Assertions in Route Handlers
* **File**: [backend/app/api/endpoints/stocks.py](file:///home/tam/github/goose/backend/app/api/endpoints/stocks.py#L99-L176)
* **Root Cause**: `read_stock_prices`, `read_stock_dividends`, and `add_stock` execute direct SQLModel `select()` queries inside endpoint handlers instead of delegating to `backend/app/crud/stock.py` (contrary to `AGENTS.md`), and rely on `assert stock.id is not None` inside production request handlers (which can raise `AssertionError` -> HTTP 500 or be stripped under `python -O`).
* **Recommended Fix**: Move queries to `backend/app/crud/stock.py` and replace `assert` with explicit `if stock.id is None: raise HTTPException(...)` guards.

---

## 4. Recommended Fix Order Before Starting Personal Accounting

To keep changes small and safe per `AGENTS.md`:

1. **Batch A — Database, Security & Data Hygiene Blockers**:
   - Developer resolves `BUG-01` (backup + pending Alembic migration) and fixes `BUG-19` (`UTP.BK` currency -> `THB`).
   - Enable `PRAGMA foreign_keys=ON;` (`BUG-05`) and tighten CORS (`BUG-13`).
2. **Batch B — Stock Sync & API Correctness**:
   - Fix `_save_ticker_history` idempotency (`BUG-02`), `NaN` handling (`BUG-03`), `_extract_ticker_df` (`BUG-04`), savepoints/commit ordering (`BUG-17`), `has_updates` (`BUG-08`), market-local dates (`BUG-06`), `adj_close` returns (`BUG-07`), `get_stock_by_symbol` (`BUG-09`), `add_stock` error/race handling (`BUG-11`), and `market.py` close boundary (`BUG-16`).
3. **Batch C — Web Contract, Test Harness & Cleanup**:
   - Fix trailing slashes, TS `Decimal` types & Pydantic/Angular validation parity (`BUG-10`), `get_all_stocks` N+1 + fallback (`BUG-14`), broken `app.spec.ts` + add `pytest` suite (`BUG-12`), SSR/API URL config (`BUG-15`), `maxlength` errors & lazy routing (`BUG-18`), and hygiene items (`BUG-20`, `BUG-21`, `BUG-22`).
