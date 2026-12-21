# Database Design Specification: Goose

This document details the database schema, relational structure, design rationale, and SQLite storage configuration for the **Goose** financial platform.

For the HTTP endpoints, request/response models, and sync pipeline details, see [**API Design Specification (`docs/API_DESIGN.md`)**](API_DESIGN.md).

---

## 1. Architectural Strategy: Database vs. API Schemas

In accordance with our multi-client architecture:
* **Database Models (`backend/models.py`)**: Defined via **SQLModel** (`table=True`). Owned strictly by the backend to manage SQLite persistence, indexing, migrations (Alembic), and relational integrity.
* **API Schemas (`shared/shared/schemas/`)**: Defined via **Pydantic** (`BaseModel`). Owned by the shared package and serving as the blueprint for Angular TypeScript interfaces (`.ts`).
* **Clients never connect directly to the database**. All client interaction flows through the FastAPI REST server. See [API_DESIGN.md](API_DESIGN.md).

---

## 2. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    STOCK ||--o{ STOCK_PRICE : "has daily historical OHLCV prices"
    STOCK ||--o{ STOCK_DIVIDEND : "has cash dividend payouts"
    STOCK ||--o{ ANALYST_PRICE_TARGET : "has weekly consensus targets & ratings"
    STOCK ||--o{ STOCK_EARNING : "has quarterly consensus expectations & results"
    STOCK ||--o{ STOCK_GUIDANCE : "issues forward management outlook ranges"

    STOCK {
        string description "Master company registry & live price quote"
    }
    STOCK_PRICE {
        string description "Settled daily historical OHLCV price bars"
    }
    STOCK_DIVIDEND {
        string description "Discrete cash dividend distributions"
    }
    ANALYST_PRICE_TARGET {
        string description "Weekly price targets & recommendation breakdown"
    }
    STOCK_EARNING {
        string description "Quarterly EPS & Revenue forecasts and actual beat/miss"
    }
    STOCK_GUIDANCE {
        string description "Management forward-looking ranges for Next Quarter & FY"
    }
```

### Personal Accounting

```mermaid
erDiagram
    ACCOUNTING_ACCOUNTS ||--o| ACCOUNTING_CREDIT_CARD_PROFILES : "has billing cycle profile"
    ACCOUNTING_ACCOUNTS ||--o{ ACCOUNTING_CREDIT_CARD_PROFILES : "payment_account_id"
    ACCOUNTING_CATEGORIES ||--o{ ACCOUNTING_CATEGORIES : "parent_id (2-level hierarchy)"
    ACCOUNTING_ACCOUNTS ||--o{ ACCOUNTING_RECURRING_TRANSACTIONS : "source / destination account"
    ACCOUNTING_CATEGORIES ||--o{ ACCOUNTING_RECURRING_TRANSACTIONS : "optional category"
    ACCOUNTING_ACCOUNTS ||--o{ ACCOUNTING_TRANSACTIONS : "source / destination account"
    ACCOUNTING_CATEGORIES ||--o{ ACCOUNTING_TRANSACTIONS : "optional category"
    ACCOUNTING_RECURRING_TRANSACTIONS ||--o{ ACCOUNTING_TRANSACTIONS : "posted occurrences"
```

---

## 3. Database Schema Definitions

### A. `Stock` Table
The master registry of tracked companies across US and international markets.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Auto-incrementing internal identifier. |
| `ticker` | `VARCHAR(10)` | `INDEX` | Local market symbol (e.g., `AAPL`, `PTT`, `A`). |
| `country` | `VARCHAR(20)` | `DEFAULT 'USA'` | Country of primary listing (`USA`, `THAILAND`). |
| `yf_ticker` | `VARCHAR(20)` | `UNIQUE, INDEX` | Globally unique Yahoo Finance symbol (`AAPL`, `PTT.BK`, `A.BK`). |
| `name` | `VARCHAR(255)` | `NOT NULL` | Full corporate name. |
| `exchange` | `VARCHAR(50)` | `NULLABLE` | Listing exchange (`NASDAQ`, `NYSE`, `SET`). |
| `currency` | `VARCHAR(10)` | `DEFAULT 'USD'` | Authoritative single source of truth for pricing, dividends, earnings, and analyst targets (`USD`, `THB`). |
| `sector` | `VARCHAR(100)` | `NULLABLE` | GICS economic sector (used for portfolio sector caps). |
| `industry` | `VARCHAR(100)` | `NULLABLE` | GICS industry classification. |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | Allows pausing price syncs without deleting historical data. |
| `latest_price` | `NUMERIC(10, 2)` | `NULLABLE` | Latest recorded price quote or settled closing price. |
| `latest_price_update_at` | `DATETIME` | `NULLABLE` | Timestamp of the latest price quote update. |
| `created_at` | `DATETIME` | `DEFAULT UTC` | Audit timestamp. |

* **Table Constraints**:
  * `UNIQUE (ticker, country)`: Prevents duplicate tickers within the same market, while permitting the same symbol across different countries (e.g., `A` in US vs. `A` in Thailand).
  * `UNIQUE (yf_ticker)`: Guarantees external data sync integrity.

---

### B. `StockPrice` Table
Daily time-series records of price action and market liquidity.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Auto-incrementing record ID. |
| `stock_id` | `INTEGER` | `FOREIGN KEY (stock.id)` | Link to parent company. |
| `date` | `DATE` | `INDEX` | Market trading session date. |
| `open` | `NUMERIC(10, 2)` | `NOT NULL` | Daily opening price. |
| `high` | `NUMERIC(10, 2)` | `NOT NULL` | Session high. |
| `low` | `NUMERIC(10, 2)` | `NOT NULL` | Session low. |
| `close` | `NUMERIC(10, 2)` | `NOT NULL` | Raw unadjusted closing price. |
| `adj_close` | `NUMERIC(10, 2)` | `NOT NULL` | Split- and dividend-adjusted closing price. |
| `volume` | `INTEGER` | `DEFAULT 0` | Total traded shares in session (64-bit signed integer in SQLite). |

* **Table Constraints & Indexes**:
  * `UNIQUE (stock_id, date)`: Enforces idempotency; prevents duplicate rows during re-runs of historical backfills.
  * `INDEX (stock_id, date)`: Optimizes range scans and latest-price lookups.

---

### C. `StockDividend` Table
Discrete corporate cash dividend distributions.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Record ID. |
| `stock_id` | `INTEGER` | `FOREIGN KEY (stock.id)` | Link to parent company. |
| `ex_date` | `DATE` | `INDEX` | Cutoff date for dividend entitlement. |
| `payment_date` | `DATE` | `NULLABLE` | Date cash was distributed to shareholders. |
| `record_date` | `DATE` | `NULLABLE` | Corporate book-close date. |
| `amount` | `NUMERIC(10, 2)` | `NOT NULL` | Cash amount per share (denominated in parent `Stock.currency`). |

* **Table Constraints & Indexes**:
  * `UNIQUE (stock_id, ex_date)`: Guarantees each dividend event is recorded only once per stock.
  * `INDEX (stock_id, ex_date)`: Accelerates multi-year dividend growth and payout ratio calculations.

---

### D. `AnalystPriceTarget` Table
Periodic (weekly) consensus snapshots of Wall Street and SET institutional analyst price targets and recommendation ratings.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Record ID. |
| `stock_id` | `INTEGER` | `FOREIGN KEY (stock.id)` | Link to parent company. |
| `date` | `DATE` | `INDEX` | Snapshot recording date (e.g. weekly). |
| `target_high` | `NUMERIC(10, 2)` | `NULLABLE` | Highest analyst target quote. |
| `target_low` | `NUMERIC(10, 2)` | `NULLABLE` | Lowest analyst target quote. |
| `target_mean` | `NUMERIC(10, 2)` | `NULLABLE` | Consensus arithmetic mean target. |
| `target_median` | `NUMERIC(10, 2)` | `NULLABLE` | Consensus median target. |
| `strong_buy` | `INTEGER` | `DEFAULT 0` | Count of Strong Buy recommendations. |
| `buy` | `INTEGER` | `DEFAULT 0` | Count of Buy recommendations. |
| `hold` | `INTEGER` | `DEFAULT 0` | Count of Hold recommendations. |
| `sell` | `INTEGER` | `DEFAULT 0` | Count of Sell recommendations. |
| `strong_sell` | `INTEGER` | `DEFAULT 0` | Count of Strong Sell recommendations. |
| `total_analysts` | `INTEGER` | `DEFAULT 0` | Total analyst coverage count. |
| `consensus_score` | `NUMERIC(3, 2)` | `NULLABLE` | Weighted score: (5*SB + 4*B + 3*H + 2*S + 1*SS) / total. |

* **Table Constraints & Indexes**:
  * `UNIQUE (stock_id, date)`: Enforces one consensus record per stock per snapshot date.
  * `INDEX (stock_id, date)`: Speeds up historical target revision delta lookups (1w, 1m, 3m).

---

### E. `StockEarning` Table
Quarterly corporate earnings announcement tracking, Wall Street top-line/bottom-line consensus expectations, and realized beat/miss history.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Record ID. |
| `stock_id` | `INTEGER` | `FOREIGN KEY (stock.id)` | Link to parent company. |
| `report_date` | `DATE` | `INDEX` | Earnings release date (or scheduled future date). |
| `fiscal_period` | `VARCHAR(20)` | `NULLABLE` | Quarter label (e.g. `Q3 2026`). |
| `eps_estimate` | `NUMERIC(10, 4)` | `NULLABLE` | Consensus forecasted EPS (denominated in parent `Stock.currency`). |
| `eps_reported` | `NUMERIC(10, 4)` | `NULLABLE` | Actual announced EPS (`NULL` if upcoming; denominated in parent `Stock.currency`). |
| `surprise_pct` | `NUMERIC(6, 2)` | `NULLABLE` | EPS beat or miss percentage (e.g. `+4.52%` or `-1.80%`). |
| `rev_estimate` | `NUMERIC(14, 2)` | `NULLABLE` | Consensus forecasted Revenue (denominated in parent `Stock.currency`). |
| `rev_reported` | `NUMERIC(14, 2)` | `NULLABLE` | Actual announced Revenue (denominated in parent `Stock.currency`). |
| `rev_surprise_pct` | `NUMERIC(6, 2)` | `NULLABLE` | Revenue beat or miss percentage (e.g. `+1.20%` or `-0.85%`). |
| `data_source` | `VARCHAR(20)` | `DEFAULT 'YFINANCE'` | Data provenance indicator (`YFINANCE`, `MANUAL`, `AGENT`). |
| `is_verified` | `BOOLEAN` | `DEFAULT FALSE` | Protection flag: if `TRUE`, automated yfinance background sync will not overwrite row. |

* **Table Constraints & Indexes**:
  * `UNIQUE (stock_id, report_date)`: Enforces idempotency for each earnings release event.
  * `INDEX (stock_id, report_date)`: Optimizes next-earnings countdowns and historical beat-rate queries.

---

### F. `StockGuidance` Table
Forward management guidance ranges and outlook commentary announced during corporate disclosures and earnings calls.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Record ID. |
| `stock_id` | `INTEGER` | `FOREIGN KEY (stock.id)` | Link to parent company. |
| `issue_date` | `DATE` | `INDEX` | Date guidance was announced to the public. |
| `target_period` | `VARCHAR(20)` | `NOT NULL` | Target horizon label (e.g. `Q4 2026` or `FY 2026`). |
| `period_type` | `VARCHAR(20)` | `DEFAULT 'QUARTER'` | Horizon type (`QUARTER` or `FULL_YEAR`). |
| `rev_low` | `NUMERIC(14, 2)` | `NULLABLE` | Management revenue guidance lower bound. |
| `rev_high` | `NUMERIC(14, 2)` | `NULLABLE` | Management revenue guidance upper bound. |
| `rev_mid` | `NUMERIC(14, 2)` | `NULLABLE` | Management revenue guidance midpoint. |
| `eps_low` | `NUMERIC(10, 4)` | `NULLABLE` | Management EPS guidance lower bound. |
| `eps_high` | `NUMERIC(10, 4)` | `NULLABLE` | Management EPS guidance upper bound. |
| `eps_mid` | `NUMERIC(10, 4)` | `NULLABLE` | Management EPS guidance midpoint. |
| `revision_type` | `VARCHAR(20)` | `NULLABLE` | Revision direction (`INITIAL`, `RAISED`, `LOWERED`, `REAFFIRMED`). |
| `notes` | `VARCHAR(500)` | `NULLABLE` | Executive commentary (e.g. gross margins, supply constraints). |
| `data_source` | `VARCHAR(20)` | `DEFAULT 'MANUAL'` | Input origin (`MANUAL`, `AGENT`, `8K_PARSER`). |

* **Table Constraints & Indexes**:
  * `UNIQUE (stock_id, issue_date, target_period)`: Permits distinct guidance records issued on the same day for different targets (e.g. simultaneous Q4 and full-year guidance).
  * `INDEX (stock_id, issue_date)`: Speeds up retrieval of the latest executive guidance package.

---

### G. `accounting_accounts` Table
Personal accounting bank, credit card, cash, investment-cash, or loan accounts.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Auto-incrementing account ID. |
| `name` | `VARCHAR(100)` | `NOT NULL, INDEX` | Account display name. |
| `account_type` | `VARCHAR(20)` | `NOT NULL, INDEX` | Enum (`checking`, `savings`, `credit_card`, `cash`, `investment_cash`, `loan`). |
| `institution_name` | `VARCHAR(100)` | `NULLABLE` | Bank or card issuer name. |
| `account_number_last4` | `VARCHAR(4)` | `NULLABLE` | Optional last 4 digits. |
| `currency` | `VARCHAR(3)` | `DEFAULT 'USD'` | Account currency (`USD`, `THB`, `EUR`). |
| `initial_balance` | `NUMERIC(12, 2)` | `DEFAULT 0.00` | Opening balance (positive debt for liability accounts). |
| `current_balance` | `NUMERIC(12, 2)` | `DEFAULT 0.00` | Persisted cleared/reconciled balance. |
| `safety_buffer` | `NUMERIC(12, 2)` | `DEFAULT 0.00` | Minimum desired cash cushion for low-buffer warnings and safe-to-spend. |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | Soft-deactivation flag. |
| `created_at` | `DATETIME` | `DEFAULT UTC` | Audit timestamp. |

---

### H. `accounting_credit_card_profiles` Table
Billing cycle, utilization, and payment strategy configuration attached 1:1 to credit card accounts.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Record ID. |
| `account_id` | `INTEGER` | `UNIQUE, INDEX, FK (accounting_accounts.id)` | Credit card account reference. |
| `payment_account_id` | `INTEGER` | `NULLABLE, FK (accounting_accounts.id)` | Same-currency checking/savings source for bill projections. |
| `statement_close_day` | `INTEGER` | `NOT NULL (1–31)` | Statement closing day of month (clamped at month-end). |
| `payment_due_day` | `INTEGER` | `NOT NULL (1–31)` | Payment due day of month (clamped at month-end). |
| `credit_limit` | `NUMERIC(12, 2)` | `NULLABLE, >= 0` | Card credit limit for utilization calculation. |
| `apr_percentage` | `NUMERIC(5, 2)` | `NULLABLE, >= 0` | Optional APR percentage. |
| `payment_strategy` | `VARCHAR(20)` | `DEFAULT 'full_statement'` | Enum (`full_statement`, `minimum_payment`, `fixed_amount`). |
| `fixed_payment_amount` | `NUMERIC(12, 2)` | `NULLABLE, >= 0.01` | Target payment when strategy is `fixed_amount`. |
| `min_payment_pct` | `NUMERIC(5, 2)` | `DEFAULT 2.00, >= 0` | Minimum payment percentage of statement balance. |
| `min_payment_floor` | `NUMERIC(12, 2)` | `DEFAULT 25.00, >= 0` | Minimum dollar/currency floor for minimum payment. |

---

### I. `accounting_categories` Table
2-level hierarchical expense and income categories.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Category ID. |
| `name` | `VARCHAR(100)` | `NOT NULL` | Category display name. |
| `parent_id` | `INTEGER` | `NULLABLE, INDEX, FK (accounting_categories.id)` | Optional parent category ID (max depth 2). |
| `category_type` | `VARCHAR(20)` | `DEFAULT 'expense', INDEX` | Enum (`expense`, `income`). |
| `icon` | `VARCHAR(50)` | `NULLABLE` | Material icon name. |
| `monthly_budget` | `NUMERIC(12, 2)` | `NULLABLE` | Optional monthly budget target. |
| `is_system` | `BOOLEAN` | `DEFAULT FALSE` | Protects seeded default categories from deletion. |

* **Table Constraints**:
  * `UNIQUE (name, parent_id)` (`uq_accounting_category_name_parent`): Prevents duplicate sibling names.

---

### J. `accounting_recurring_transactions` Table
Recurring bills, income schedules, transfers, and tracked subscriptions.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY` | Rule ID. |
| `account_id` | `INTEGER` | `NOT NULL, INDEX, FK (accounting_accounts.id)` | Primary/source account. |
| `destination_account_id` | `INTEGER` | `NULLABLE, FK (accounting_accounts.id)` | Destination account for recurring transfers. |
| `category_id` | `INTEGER` | `NULLABLE, FK (accounting_categories.id)` | Optional category. |
| `name` | `VARCHAR(150)` | `NOT NULL` | Rule/subscription label. |
| `expected_amount` | `NUMERIC(12, 2)` | `NOT NULL, >= 0.01` | Expected occurrence amount. |
| `transaction_type` | `VARCHAR(20)` | `DEFAULT 'expense'` | Enum (`expense`, `income`, `transfer`). |
| `frequency` | `VARCHAR(20)` | `DEFAULT 'monthly'` | Enum (`daily`, `weekly`, `bi_weekly`, `monthly`, `quarterly`, `semi_annually`, `annually`). |
| `start_date` | `DATE` | `NOT NULL` | Schedule start date. |
| `end_date` | `DATE` | `NULLABLE` | Optional stop date. |
| `next_due_date` | `DATE` | `NOT NULL, INDEX` | Next unposted occurrence date. |
| `day_of_month` | `INTEGER` | `NULLABLE (1–31)` | Anchor day for month-end clamping. |
| `day_of_week` | `INTEGER` | `NULLABLE (0–6)` | Optional weekday anchor. |
| `is_subscription` | `BOOLEAN` | `DEFAULT FALSE` | Enables subscription filtering & renewal alerts. |
| `auto_post` | `BOOLEAN` | `DEFAULT FALSE` | Included in `/recurring/sync-due` auto-posting. |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | Soft-deactivation flag. |

---

### K. `accounting_transactions` Table
Ledger entries for expenses, income, and same-currency account transfers.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` | Client-safe UUIDv4 identifier. |
| `account_id` | `INTEGER` | `NOT NULL, INDEX, FK (accounting_accounts.id)` | Source account. |
| `destination_account_id` | `INTEGER` | `NULLABLE, INDEX, FK (accounting_accounts.id)` | Destination account for transfers. |
| `category_id` | `INTEGER` | `NULLABLE, INDEX, FK (accounting_categories.id)` | Category (forbidden on transfers). |
| `recurring_rule_id` | `INTEGER` | `NULLABLE, INDEX, FK (accounting_recurring_transactions.id)` | Originating recurring rule, if any. |
| `transaction_date` | `DATE` | `NOT NULL, INDEX` | Effective ledger date. |
| `scheduled_date` | `DATE` | `NULLABLE` | Scheduled due date when generated from a recurring rule. |
| `amount` | `NUMERIC(12, 2)` | `NOT NULL, >= 0.01` | Positive monetary amount. |
| `transaction_type` | `VARCHAR(20)` | `NOT NULL, INDEX` | Enum (`expense`, `income`, `transfer`). |
| `status` | `VARCHAR(20)` | `DEFAULT 'cleared', INDEX` | Enum (`pending`, `cleared`, `reconciled`). |
| `payee` | `VARCHAR(150)` | `NOT NULL, INDEX` | Payee or transfer description. |
| `notes` | `VARCHAR(500)` | `NULLABLE` | Optional notes. |
| `created_at` | `DATETIME` | `DEFAULT UTC` | Audit timestamp. |

* **Table Constraints & Indexes**:
  * `UNIQUE (recurring_rule_id, scheduled_date)` (`uq_acct_tx_recurring_scheduled`): Enforces idempotent recurrence posting.
  * `INDEX (account_id, transaction_date)` (`ix_acct_tx_account_date`) & `INDEX (category_id, transaction_date)` (`ix_acct_tx_category_date`).

---

## 4. Key Design Decisions & Trade-Offs

1. **Why `(ticker, country)` Compound Uniqueness?**
   * Multi-market tracking introduces symbol collision (e.g., ticker `A` is *Agilent Technologies* in the US, but *Areeya Property* in Thailand).
   * Combining `(ticker, country)` allows human users to read simple symbols (`A`) while guaranteeing database integrity.
   * `yf_ticker` remains globally unique (`A` vs `A.BK`) and is used as the external synchronization key.

2. **Why a Dedicated `StockDividend` Table?**
   * Dividends occur 1 to 4 times a year, whereas prices occur ~252 trading days a year.
   * Merging dividend columns into daily prices wastes space and complicates corporate actions (e.g., special dividends, payment dates vs. ex-dates).
   * A separate table makes calculating consecutive years of dividend growth, dividend safety, and yield history straightforward and performant.

3. **Why `adj_close` alongside `close`?**
   * Raw `close` is necessary for reflecting exact historical trading quotes.
   * `adj_close` adjusts backwards for stock splits (e.g., 2-for-1 or 10-for-1 splits) and dividend distributions. Without `adj_close`, historical return calculations and technical indicators produce false drops.

4. **Why `latest_price` on the `Stock` Table (Intraday vs. Settled History)?**
   * The `stock_price` table strictly stores **settled, finalized daily historical bars** after market close. Intraday partial candles (incomplete volumes, evolving highs/lows) are never written to `stock_price`.
   * Storing `latest_price` and `latest_price_update_at` directly on `Stock` enables real-time quote updates during active market hours with a single row update, eliminating database write churn and query joins.

5. **Hardcoded Market Hours & Future Expansion Note**:
   * Currently, Goose focuses exclusively on two markets:
     * **Thailand (SET)**: `Asia/Bangkok` (UTC+7), `10:00 - 16:30` ICT (lunch break ignored).
     * **United States (NYSE / NASDAQ)**: `America/New_York` (UTC-5 / UTC-4), `09:30 - 16:00` EDT/EST.
   * Market schedules and timezone logic are maintained cleanly in code ([`backend/app/core/market.py`](../backend/app/core/market.py)) rather than an `Exchange` database table to keep the schema lightweight and avoid manual holiday maintenance.
   * > [!IMPORTANT]
   * > **Future Expansion Reconsideration**: If Goose expands to support additional countries or stock exchanges in the future, this architectural decision must be reconsidered to introduce dedicated `exchange` and `exchange_holiday` database tables with dynamic scheduling.

6. **Portfolio Concentration & Risk Tracking (Quantitative + Key Dependencies)**:
   * To prevent **"illusory diversification"** (e.g., holding 20 stocks where 18 are secretly tied to the exact same supply chain or macro driver), Goose uses a pragmatic two-pillar approach:
     1. **Quantitative Metrics (Empirical Co-Movement)**:
        * **Rolling Return Correlation Matrix ($\rho$)**: Computed directly from historical settled `stock_price` data across portfolio holdings. Identifies clusters of stocks that move in lockstep ($\rho \ge 0.75$).
        * **Historical Beta ($\beta$)**: Measures systematic market sensitivity relative to national benchmarks (S&P 500 for US, SET Index for Thailand), distinguishing high-beta growth from low-beta defensive cushions (e.g. Walmart, CPALL).
     2. **Qualitative Tracking (Key Dependencies & Bottlenecks)**:
        * Rather than over-engineering complex multi-tier supply chain ontologies across different industries, each stock will track its **primary upstream dependencies and critical bottlenecks** (e.g., `TSMC Foundry`, `Data Center CapEx`, `Crude Oil Feedstock`, `US Consumer Disposable Income`).
        * **Concentration Detection**: Enables the portfolio engine to detect shared single-point-of-failure (SPOF) risks across seemingly unrelated stocks (e.g., flagging that 5 tech holdings all rely on TSMC advanced node packaging).
        * **Planned Schema**: A lightweight relational link (`StockDependency`: `stock_id`, `dependency_name`, `impact_level`) to keep data entry simple while enabling automated concentration checks.

7. **Single Source of Truth for Currency (`Stock.currency`)**:
   * All child time-series tables (`StockPrice`, `StockDividend`, `AnalystPriceTarget`, `StockEarning`, `StockGuidance`) inherit their currency denomination implicitly from `Stock.currency`.
   * Companies report their quotes, historical prices, cash distributions, and earnings in their primary listing currency (`USD` for US, `THB` for Thailand).
   * Storing `currency` solely on the master `Stock` table eliminates redundant columns across time-series records, avoids data inconsistencies, and simplifies child table schemas.

8. **Dual-Source Ingestion & Conflict Resolution Strategy (yfinance vs. Web/Agent/Manual)**:
   * **Domain Separation**: Realized quarterly performance and Wall Street consensus live in `StockEarning`, while executive forward ranges live in `StockGuidance`. Because management guidance is a forward range and never reported by standard yfinance tables, `StockGuidance` is protected from automated feed overwrites.
   * **Non-Destructive Patching in `StockEarning`**: Automated background syncs from `yfinance` only update EPS fields (`eps_estimate`, `eps_reported`, `surprise_pct`) and will never nullify or overwrite top-line revenue fields (`rev_estimate`, `rev_reported`) populated by user entry or MCP agents.
   * **Human/Agent Override Lock (`is_verified`)**: If a record has `is_verified = TRUE`, the automated background synchronization engine skips modifying that record entirely, ensuring user-inspected data remains authoritative.

9. **Personal Accounting Storage & Integrity Conventions**:
   * **SQLite Foreign Keys Enforced**: `set_sqlite_pragma` enables `PRAGMA foreign_keys=ON` on every SQLite connection alongside WAL mode so all relational FKs across stock and accounting tables are actively enforced.
   * **Lowercase Non-Native Enums**: Accounting enum columns use `sa.Enum(..., values_callable=_enum_values, native_enum=False)` to store stable lowercase string values (`"checking"`, `"credit_card"`, `"expense"`) in SQLite.
   * **Positive-Debt Liability Sign Convention**: Liability accounts (`credit_card`, `loan`) store debt owed as positive numbers (`EXPENSE` increases balance, `INCOME` refunds and incoming `TRANSFER` payments decrease it), matching real-world card statements and simplifying utilization calculations.
   * **Cleared vs. Available Balance**: `accounting_accounts.current_balance` persists only `cleared` and `reconciled` mutations atomically; `pending` transactions are summed on read into `available_balance`.
   * **Idempotent Recurrence**: `uq_acct_tx_recurring_scheduled` guarantees a recurring rule cannot double-post the same scheduled occurrence.

---

## 5. REST API Integration

All client operations interact with the database exclusively through the FastAPI backend server. 

For the complete endpoint specifications, JSON payload examples, status codes, and query parameters, see:
👉 [**Goose REST API Specification (`docs/API_DESIGN.md`)**](API_DESIGN.md)

