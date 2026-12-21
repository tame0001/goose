# REST API Specification: Goose

This document defines the REST API contract for the **Goose** platform. The API serves as the single source of truth for client applications, including the Angular Web App (`web/`).

---

## 1. Architectural Principles

1. **API-First Decoupling**: Clients never access the database directly. All read and write operations flow through FastAPI endpoints under `/api/v1`.
2. **Shared Contract (`goose-shared`)**: All request and response structures are defined via Pydantic models in [`shared/shared/schemas/`](../shared/shared/schemas). Python services import these models directly; web clients mirror them as TypeScript interfaces.
3. **Identifier Flexibility**: Stock lookup endpoints accept either the Yahoo Finance ticker (`yf_ticker`, e.g., `PTT.BK`, `AAPL`) or the local market ticker (`ticker`, e.g., `PTT`, `AAPL`) with automatic uppercase normalization.
4. **Automated Onboarding**: Adding a stock immediately triggers a 1-year historical backfill of daily OHLCV prices and cash dividend events before returning.
5. **Settled History vs. Intraday Quotes**: The `stock_price` table strictly stores finalized, settled OHLCV daily bars after the market close. If a sync is executed while a market is actively trading, the partial intraday candle is excluded from `stock_price`; only `Stock.latest_price` and `Stock.latest_price_update_at` are refreshed.

---

## 2. Global Conventions

* **Base URL**: `http://localhost:8000/api/v1`
* **Content-Type**: `application/json`
* **Date Format**: ISO 8601 extended calendar date (`YYYY-MM-DD`).
* **Timestamp Format**: ISO 8601 UTC string (`YYYY-MM-DDTHH:MM:SSZ`).
* **Price / Monetary Values**: Serialized as numbers or exact 2-decimal strings to preserve financial precision.
* **Error Response Format**: Standard FastAPI error structure:
  ```json
  {
    "detail": "Error message describing the issue"
  }
  ```

---

## 3. Endpoints Summary

### 3A. Stock Tracking (`/api/v1/stocks`)

| Method | Path | Summary | Response Model |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/stocks` | List all tracked stocks with latest cached price & changes | `list[StockResponse]` |
| `POST` | `/api/v1/stocks` | Register a new stock (triggers 1-yr historical backfill) | `StockResponse` (201) |
| `GET` | `/api/v1/stocks/{identifier}` | Retrieve single stock details by symbol | `StockResponse` |
| `POST` | `/api/v1/stocks/sync` | Incrementally sync daily prices & dividends | `StockSyncSummary` |
| `GET` | `/api/v1/stocks/{identifier}/prices` | Retrieve daily historical OHLCV prices | `list[StockPriceResponse]` |
| `GET` | `/api/v1/stocks/{identifier}/dividends` | Retrieve discrete cash dividend payouts | `list[StockDividendResponse]` |

### 3B. Personal Accounting (`/api/v1/accounting`)

Detailed domain rules and specifications live in [**Personal Accounting Specification (`docs/PERSONAL_ACCOUNTING_SPECIFICATION.md`)**](PERSONAL_ACCOUNTING_SPECIFICATION.md).

| Domain | Method | Path | Summary | Response Model |
| :--- | :--- | :--- | :--- | :--- |
| Accounts | `GET` | `/api/v1/accounting/accounts` | List accounts (`include_inactive`, `account_type`, `currency`) | `list[AccountResponse]` |
| Accounts | `POST` | `/api/v1/accounting/accounts` | Create an account | `AccountResponse` (201) |
| Accounts | `GET` | `/api/v1/accounting/accounts/{account_id}` | Get account with computed `available_balance` and card profile | `AccountResponse` |
| Accounts | `PATCH` | `/api/v1/accounting/accounts/{account_id}` | Update name, institution, last4, `safety_buffer`, or active flag | `AccountResponse` |
| Accounts | `DELETE` | `/api/v1/accounting/accounts/{account_id}` | Soft-deactivate an account | `AccountResponse` |
| Accounts | `PUT` | `/api/v1/accounting/accounts/{account_id}/credit-card-profile` | Create or update billing-cycle & payment strategy profile | `CreditCardProfileResponse` |
| Categories | `GET` | `/api/v1/accounting/categories` | List categories as 2-level tree or flat list | `list[CategoryResponse]` |
| Categories | `POST` | `/api/v1/accounting/categories` | Create a category or subcategory | `CategoryResponse` (201) |
| Categories | `POST` | `/api/v1/accounting/categories/seed-defaults` | Idempotently seed 8 default category groups | `list[CategoryResponse]` |
| Categories | `PATCH` | `/api/v1/accounting/categories/{category_id}` | Update category metadata or `monthly_budget` | `CategoryResponse` |
| Categories | `DELETE` | `/api/v1/accounting/categories/{category_id}` | Delete non-system, unreferenced leaf category | `204 No Content` |
| Transactions | `GET` | `/api/v1/accounting/transactions` | List/filter ledger entries (`search`, date, account, category, paging) | `list[TransactionResponse]` |
| Transactions | `POST` | `/api/v1/accounting/transactions` | Record transaction & atomically update cleared balance(s) | `TransactionResponse` (201) |
| Transactions | `GET` | `/api/v1/accounting/transactions/{transaction_id}` | Retrieve transaction by UUID | `TransactionResponse` |
| Transactions | `PATCH` | `/api/v1/accounting/transactions/{transaction_id}` | Update transaction & atomically reconcile balance deltas | `TransactionResponse` |
| Transactions | `DELETE` | `/api/v1/accounting/transactions/{transaction_id}` | Delete transaction & revert cleared balance delta | `204 No Content` |
| Analytics | `GET` | `/api/v1/accounting/analytics/category-summary` | Per-currency spend/income breakdown with optional parent rollup | `list[CategorySummaryResponse]` |
| Analytics | `GET` | `/api/v1/accounting/analytics/monthly-breakdown` | Continuous monthly income, expense, net cash flow, savings rate | `list[MonthlyBreakdownResponse]` |
| Analytics | `GET` | `/api/v1/accounting/analytics/budget-status` | Monthly budget utilization & alert thresholds (`ok`/`warning`/`high`/`exceeded`) | `BudgetStatusResponse` |
| Analytics | `GET` | `/api/v1/accounting/analytics/pacing` | Current- vs. prior-month cumulative spend pacing (month-end clamped) | `list[PacingResponse]` |
| Recurring | `GET` | `/api/v1/accounting/recurring` | List recurring rules & subscriptions with MEC and annual cost | `list[RecurringResponse]` |
| Recurring | `POST` | `/api/v1/accounting/recurring` | Create recurring rule or subscription | `RecurringResponse` (201) |
| Recurring | `PATCH` | `/api/v1/accounting/recurring/{rule_id}` | Partially update recurring rule | `RecurringResponse` |
| Recurring | `DELETE` | `/api/v1/accounting/recurring/{rule_id}` | Soft-deactivate recurring rule | `RecurringResponse` |
| Recurring | `POST` | `/api/v1/accounting/recurring/{rule_id}/post-now` | Idempotently post one occurrence with optional overrides | `TransactionResponse` (201) |
| Recurring | `POST` | `/api/v1/accounting/recurring/sync-due` | Idempotently auto-post all due `auto_post=True` occurrences | `RecurringSyncSummary` |
| Recurring | `GET` | `/api/v1/accounting/recurring/upcoming` | Upcoming scheduled occurrences & 7-day renewal alerts | `list[UpcomingOccurrence]` |
| Projections | `GET` | `/api/v1/accounting/projections/credit-card-bills` | Closed unpaid & open-cycle projected card payments + utilization | `list[CreditCardBillProjection]` |
| Projections | `GET` | `/api/v1/accounting/projections/cash-flow` | Daily checking/depository balance simulation (`days` 1–180) | `CashFlowForecastResponse` |
| Projections | `GET` | `/api/v1/accounting/projections/liquidity-summary` | Per-currency liquid cash, card debt, 30d trough, safe-to-spend, risk counts | `LiquiditySummaryResponse` |

#### Personal Accounting API Highlights
* **Atomic Ledger & Pending Balances:** Only `cleared` and `reconciled` entries mutate persisted `Account.current_balance`. `pending` entries are reflected dynamically in `AccountResponse.available_balance` and used as the starting balance for cash-flow forecasts.
* **Domain Guards:** Inactive accounts cannot accept new transactions (`422`), transfers require matching currencies, `category_type` must match `transaction_type` (`expense` or `income`), and categories referenced by transactions or subcategories return `409 Conflict` on delete.
* **Idempotent Recurrence:** Posting via `/post-now` or `/sync-due` enforces uniqueness on `(recurring_rule_id, scheduled_date)`, with month-end clamping for billing/due days `29–31`.
* **Double-Count Prevention:** Closed credit card statements subtract post-close transfer payments; checking cash-flow simulation skips outgoing recurring transfers targeting credit cards linked via `CreditCardProfile.payment_account_id`.

---

## 4. Endpoint Specifications

### A. List Tracked Stocks
* **Route**: `GET /api/v1/stocks`
* **Description**: Returns all registered stocks in the watchlist, including current market price, performance percentage changes over trailing intervals (week, month, quarter, year), and fundamental tags.
* **Status Codes**:
  * `200 OK`: Success.

**Example Response**:
```json
[
  {
    "id": 1,
    "ticker": "AAPL",
    "name": "Apple Inc.",
    "yf_ticker": "AAPL",
    "country": "USA",
    "exchange": "NASDAQ",
    "currency": "USD",
    "sector": "Technology",
    "industry": "Consumer Electronics",
    "is_active": true,
    "created_at": "2026-10-22T14:00:00Z",
    "latest_price": "235.50",
    "latest_price_update_at": "2026-10-22T14:05:00Z",
    "change": {
      "week": 1.25,
      "month": -0.80,
      "quarter": 4.50,
      "year": 18.20
    },
    "earning": null
  }
]
```

---

### B. Add New Stock
* **Route**: `POST /api/v1/stocks`
* **Description**: Adds a new stock to tracking. Validates uniqueness across `yf_ticker` and `(ticker, country)`, checks market compatibility across `country`, `exchange`, and `yf_ticker`, derives `currency` automatically (`THB` for Thai/SET stocks, `USD` by default), and performs a 1-year historical data backfill (daily OHLCV prices + dividend payouts) via Yahoo Finance before returning the populated entity.
* **Status Codes**:
  * `201 Created`: Stock successfully added and history backfilled.
  * `400 Bad Request`: `yf_ticker` or `(ticker, country)` already registered.
  * `409 Conflict`: Concurrent creation conflict.
  * `422 Unprocessable Entity`: Validation error or incompatible `country` / `exchange` / `yf_ticker` market combination.

**Request Body** (`StockCreateRequest`):
```json
{
  "ticker": "PTT",
  "name": "PTT Public Company Limited",
  "yf_ticker": "PTT.BK",
  "country": "THAILAND",
  "exchange": "SET",
  "sector": "Energy",
  "industry": "Oil & Gas Integrated",
  "is_active": true
}
```

**Example Response** (`StockResponse`, 201 Created):
```json
{
  "id": 2,
  "ticker": "PTT",
  "name": "PTT Public Company Limited",
  "yf_ticker": "PTT.BK",
  "country": "THAILAND",
  "exchange": "SET",
  "currency": "THB",
  "sector": "Energy",
  "industry": "Oil & Gas Integrated",
  "is_active": true,
  "created_at": "2026-10-22T15:30:00Z",
  "latest_price": "32.50",
  "latest_price_update_at": "2026-10-22T15:30:02Z",
  "change": {
    "week": 0.50,
    "month": 2.10,
    "quarter": -1.20,
    "year": 5.40
  },
  "earning": null
}
```

---

### C. Get Stock Details
* **Route**: `GET /api/v1/stocks/{identifier}`
* **Path Parameters**:
  * `identifier` (`str`): The Yahoo Finance ticker (`PTT.BK`) or local symbol (`PTT`).
* **Description**: Fetches the company details, latest cached price, and trailing performance metrics for a single stock.
* **Status Codes**:
  * `200 OK`: Stock found.
  * `404 Not Found`: No stock matches the provided symbol.

---

### D. Sync Daily Prices & Dividends (Incremental)
* **Route**: `POST /api/v1/stocks/sync`
* **Query Parameters**:
  * `yf_ticker` (`str`, optional): Sync only this specific stock. If omitted, syncs all active stocks.
* **Description**: Routine incremental batch synchronization with intelligent market hours routing:
  * Evaluates each stock against its local exchange schedule (`Asia/Bangkok` or `America/New_York`).
  * **Stocks with missing historical days**: Calculates `start_date = latest_date + 1`. In **1 single batch call**, downloads all missing days *and* today's live quote. Historical days are committed to `StockPrice`; today's live quote updates `Stock.latest_price`.
  * **Stocks up to date during market session**: Fetches today's live quote (`start_date = today`) in 1 batch call, refreshing `Stock.latest_price` without writing to `StockPrice`.
  * **Stocks closed and up to date**: **Skipped with 0 API calls**.
  * Out-of-date stocks are grouped by date and market, and fetched in a single multi-ticker call using `yf.download(tickers=[...], actions=True)`.
  * Data is extracted via fast vectorized array operations and committed into SQLite.
* **Status Codes**:
  * `200 OK`: Sync completed.
  * `404 Not Found`: Specific `yf_ticker` not found.

**Example Response** (`StockSyncSummary`):
```json
{
  "message": "Incremental sync completed: 2 updated, 1 skipped, 0 errors",
  "total_checked": 3,
  "updated_count": 2,
  "skipped_count": 1,
  "error_count": 0,
  "results": [
    {
      "yf_ticker": "AAPL",
      "status": "updated",
      "new_price_records": 1,
      "new_dividend_records": 0,
      "latest_date": "2026-10-22",
      "reason": "Added 1 prices, 0 dividends, quote 235.50"
    },
    {
      "yf_ticker": "MSFT",
      "status": "skipped",
      "new_price_records": 0,
      "new_dividend_records": 0,
      "latest_date": "2026-10-22",
      "reason": "Market closed and latest settled closing price already recorded"
    },
    {
      "yf_ticker": "PTT.BK",
      "status": "updated",
      "new_price_records": 1,
      "new_dividend_records": 0,
      "latest_date": "2026-10-22",
      "reason": "Added 1 prices, 0 dividends, quote 32.50"
    }
  ]
}
```

---

### E. Get Historical Prices (OHLCV)
* **Route**: `GET /api/v1/stocks/{identifier}/prices`
* **Path Parameters**:
  * `identifier` (`str`): Yahoo Finance symbol (`AAPL`) or local symbol.
* **Query Parameters**:
  * `start_date` (`date`, optional): Filter records on or after this date (`YYYY-MM-DD`).
  * `end_date` (`date`, optional): Filter records on or before this date (`YYYY-MM-DD`).
* **Description**: Returns daily trading session records sorted descending by date.
* **Status Codes**:
  * `200 OK`: Success.
  * `404 Not Found`: Stock not found.

**Example Response** (`list[StockPriceResponse]`):
```json
[
  {
    "date": "2026-10-22",
    "open": "234.10",
    "high": "236.00",
    "low": "233.50",
    "close": "235.50",
    "adj_close": "235.50",
    "volume": 48201500
  },
  {
    "date": "2026-10-21",
    "open": "232.00",
    "high": "234.50",
    "low": "231.80",
    "close": "233.80",
    "adj_close": "233.80",
    "volume": 41205300
  }
]
```

---

### F. Get Dividend Payouts
* **Route**: `GET /api/v1/stocks/{identifier}/dividends`
* **Path Parameters**:
  * `identifier` (`str`): Stock symbol.
* **Description**: Returns all recorded historical cash dividend events sorted descending by `ex_date`.
* **Status Codes**:
  * `200 OK`: Success.
  * `404 Not Found`: Stock not found.

**Example Response** (`list[StockDividendResponse]`):
```json
[
  {
    "id": 15,
    "stock_id": 2,
    "ex_date": "2026-09-04",
    "payment_date": "2026-09-20",
    "record_date": "2026-09-05",
    "amount": "0.80"
  }
]
```
*(Note: Currency is governed globally by the parent `Stock.currency` attribute).*

---

## 5. Schema Reference

All request and response models are maintained in the [`shared/shared/schemas/`](../shared/shared/schemas) package:

```
shared/shared/schemas/
├── accounting/
│   ├── account.py     # Account* and CreditCardProfile* schemas
│   ├── analytics.py   # CategorySummary*, MonthlyBreakdown*, BudgetStatus*, Pacing*
│   ├── category.py    # Category* schemas
│   ├── projection.py  # CreditCardBillProjection, CashFlowForecast*, LiquiditySummary*
│   ├── recurring.py   # Recurring*, UpcomingOccurrence
│   └── transaction.py # Transaction* schemas
├── stock.py           # StockBaseSchema, StockCreateRequest, StockResponse
├── price.py           # StockPriceResponse, StockChangeResponse, StockEarningResponse
├── dividend.py        # StockDividendResponse, StockDividendCreate
└── sync.py            # StockSyncResult, StockSyncSummary
```

---

## 6. Planned Future Endpoints

The following endpoints are scheduled for subsequent implementation phases:

1. **Portfolio Optimization (`/api/v1/portfolio`)**:
   * `POST /api/v1/portfolio/optimize`: Execute dividend yield and upside potential mathematical weighting models.
2. **Analyst Price Targets (`/api/v1/stocks/{identifier}/targets`)**:
   * `GET /api/v1/stocks/{identifier}/targets`: Retrieve high/mean/low consensus price targets.
3. **Dividend Analytics (`/api/v1/stocks/{identifier}/dividends/summary`)**:
   * Trailing 12-month yield, 5-year compound annual dividend growth rate (CAGR), and payout frequency.
