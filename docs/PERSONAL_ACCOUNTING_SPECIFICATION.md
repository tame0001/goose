# Personal Accounting Module: Specification Document

**Project:** Goose Personal Finance & Investment App  
**Component:** Personal Accounting (Decoupled from Investment Module)  
**Status:** Updated Specification (v2.0) — Aligned with Goose v0.1.0  
**Last Updated:** 2026-12-08  
**Target Architecture:** FastAPI Backend (`backend/`, SQLModel + SQLite WAL), Shared Pydantic Schemas (`shared/shared/`), Angular v22+ Web App (`web/`, Angular Material M3 + SCSS)

---

## 1. Executive Summary & Architecture Strategy

### 1.1 Goal
Provide a robust, privacy-first personal accounting and cash flow forecasting engine inside the Goose platform. It gives users immediate visibility into day-to-day spending, categorizes expenses, tracks recurring subscriptions, projects monthly credit card obligations, and models checking account cash flow to eliminate overdraft risks and plan future liquidity.

### 1.2 Separation of Concerns: Accounting vs. Investment

To maintain clean architecture and code maintainability, the **Personal Accounting** domain is strictly decoupled from the **Investment** domain:

```
┌────────────────────────────────────────────────────────────────────────┐
│                               GOOSE APP                                │
├───────────────────────────────────┬────────────────────────────────────┤
│   Personal Accounting Domain      │         Investment Domain          │
│   (Liquid Cash & Debt Engine)     │    (Equities & Wealth Growth)      │
├───────────────────────────────────┼────────────────────────────────────┤
│ • Checking & Savings Accounts     │ • Tracked Stocks (stock)           │
│ • Credit Cards & Loans            │ • Daily OHLCV (stockprice)         │
│ • Income, Expense & Transfers     │ • Cash Dividends (stockdividend)   │
│ • Category Summaries & Budgets    │ • Targets (analyst_price_target)   │
│ • Subscriptions & Recurring Bills │ • Earnings (stock_earning)         │
│ • Credit Card & Cash Flow Engine  │ • Guidance (stock_guidance)        │
└─────────────────┬─────────────────┴──────────────────┬─────────────────┘
                  │                                    │
                  └─────────────► [Bridge] ◄───────────┘
                       • INVESTMENT_CASH account transfers
                       • Passive Income Coverage (FI Tracker)
                       • Unified Net Worth aggregation
```

#### Principles of Separation:
1. **Isolated Data Models**: Accounting tables (`accounting_accounts`, `accounting_credit_card_profiles`, `accounting_categories`, `accounting_transactions`, `accounting_recurring_transactions`) have no hard foreign-key constraints to investment tables (`stock`, `stockprice`, `stockdividend`, `analyst_price_target`, `stock_earning`, `stock_guidance`).
2. **The "Brokerage Cash Bridge"**: A brokerage cash balance can be registered as an `Account` in the accounting ledger with `account_type = "investment_cash"`. A transfer from Checking to Brokerage is recorded as a standard `TRANSFER` transaction in accounting without polluting equity holding records.
3. **Passive Income Coverage (FI Tracker) & Unified Net Worth**: Dashboard-level aggregation services bridge the two domains in read-only views:
   - **Unified Net Worth**: Combines `Liquid Net Worth` (Accounting: Asset accounts − Liability accounts) with `Invested Portfolio Value` (Investment: Holdings × Latest Prices).
   - **FI Coverage Ratio**: Compares projected annual/monthly `StockDividend` cash distributions against recurring living expenses and subscriptions.

---

## 2. Core Functional Requirements

### 2.1 Feature 1: Account & Ledger Management
- **Supported Account Types**:
  - `CHECKING`: Primary depository asset account for income, direct debits, and credit card payments.
  - `SAVINGS`: High-yield or emergency fund asset account; tracks interest credits and transfers.
  - `CREDIT_CARD`: Revolving liability account; charges increase debt balance, payments reduce it.
  - `CASH`: Physical cash wallet asset account for cash point-of-sale expenses.
  - `INVESTMENT_CASH`: Cash component of brokerage accounts (bridge to investment module).
  - `LOAN`: Fixed installment liability account (mortgage, auto, student loans).
- **Currency & Monetary Precision**:
  - Reuses `Currency` from `shared/shared/enums.py` (`USD`, `THB`, `EUR`).
  - Each account operates in a single currency (`USD`, `THB`, or `EUR`). Cross-currency FX conversion on transfers and aggregated summaries is deferred post-MVP; multi-currency analytics group totals by `currency` (or filter by `currency`) so USD and THB amounts are never summed blindly.
  - Monetary fields use exact `Decimal` with `max_digits=12, decimal_places=2` (no floating-point arithmetic).
- **Balance & Sign Conventions**:
  - **Asset Accounts** (`CHECKING`, `SAVINGS`, `CASH`, `INVESTMENT_CASH`): Positive `current_balance` represents funds owned. `INCOME` increases balance; `EXPENSE` decreases balance.
  - **Liability Accounts** (`CREDIT_CARD`, `LOAN`): Positive `current_balance` represents debt owed. `EXPENSE` (purchases/charges) increases balance; `TRANSFER` into the liability (payments) or refunds decrease balance.
  - **Initial vs. Current Balance**: Accounts store `initial_balance` (set at creation) and `current_balance` (cleared/reconciled running balance). `current_balance` is updated atomically inside the same database transaction whenever a `CLEARED` or `RECONCILED` transaction is created, edited, or deleted.
  - **Available Balance & Safety Buffer**:
    - `PENDING` transactions do not mutate `current_balance`; instead, `available_balance` is computed dynamically as `current_balance` adjusted for `PENDING` transactions.
    - Depository accounts (especially `CHECKING`) support an optional `safety_buffer: Decimal` (default `0.00`) used for low-balance alerts in cash flow projections.

### 2.2 Feature 2: Transaction Recording (Expenses, Income, Transfers)
- **Transaction Types**:
  - `EXPENSE`: Decreases an asset account or increases a liability account; assigned to an expense category.
  - `INCOME`: Increases an asset account (or credits a liability if refund/rebate); assigned to an income category.
  - `TRANSFER`: Two-legged movement between two user accounts (`account_id` $\rightarrow$ `destination_account_id`, e.g., Checking $\rightarrow$ Credit Card payment, Checking $\rightarrow$ Savings). **Critical**: Transfers are neutral to net spending and are excluded from expense/income category totals.
- **Validation Rules**:
  - `amount` must be strictly positive (`>= 0.01`).
  - For `TRANSFER`: `destination_account_id` is **required**, must differ from `account_id`, must share the same `currency` as `account_id` (in MVP), and `category_id` must be `None`.
  - For `EXPENSE` and `INCOME`: `destination_account_id` must be `None`.
- **Transaction Attributes**:
  - `transaction_date` (`YYYY-MM-DD`).
  - `amount` (strictly positive `Decimal(12, 2)`).
  - `account_id` (source account) and `destination_account_id` (transfers only).
  - `category_id` (hierarchical category; optional for uncategorized entry, forbidden for transfers).
  - `payee` (merchant or counterparty name, max 150 chars).
  - `status`: `PENDING`, `CLEARED`, `RECONCILED`.
  - `notes` (optional memo, max 500 chars).
  - `recurring_rule_id` (optional FK if generated by a recurring rule) and `scheduled_date` (for idempotency when posting recurring occurrences).
- **Post-MVP Scope (Iteration 10)**:
  - **Split Transactions** (`accounting_transaction_splits`) and **Freeform Tags** (`#tax-deductible`, etc.) are explicitly deferred to Iteration 10 so the MVP schema and API remain clean and self-consistent.

### 2.3 Feature 3: Expense Summarization & Category Analytics
- **Category Hierarchy**: Two-tier system (`parent_id` self-reference; max depth 2 — Parent $\rightarrow$ Subcategory, preventing cyclic parent chains).
- **Standard Default Categories** (seeded via `POST /api/v1/accounting/categories/seed-defaults` or setup helper):
  - *Housing*: Rent/Mortgage, Utilities, Internet, Home Maintenance.
  - *Food & Dining*: Groceries, Dining Out, Delivery, Coffee.
  - *Transportation*: Fuel, Public Transit, Rideshare, Auto Insurance, Maintenance.
  - *Subscriptions & Services*: Streaming, Cloud Software, Gym, Mobile Phone.
  - *Health & Wellness*: Medical, Pharmacy, Fitness.
  - *Personal & Shopping*: Clothing, Electronics, Personal Care, Hobbies.
  - *Financial & Fees*: Bank Fees, Credit Card Interest, Loan Interest.
  - *Income*: Primary Salary, Side Income, Investment Distribution, Refunds.
- **Analytics & Reporting**:
  - **Period Filtering**: Current month, previous month, Year-To-Date (YTD), last 30/60/90 days, or custom `start_date`/`end_date` range.
  - **Currency Grouping**: Summaries filter by `currency` (defaulting to grouping separately per currency) and strictly exclude `TRANSFER` transactions.
  - **Category Breakdown**: Total spend per category (rolling up subcategories into parents optionally), transaction count, percentage of total outflow, and chart-ready series.
  - **Pacing & Comparison**: Current period vs. prior period spend velocity (e.g., comparing day 1..$k$ of current month against day 1..$k$ of prior month).
  - **Monthly Budget Targets**: Optional `monthly_budget` ceiling per category with utilization percentage and threshold indicators (`< 75%` ok, `75–89%` warning, `90–99%` high, `>= 100%` exceeded).

### 2.4 Feature 4: Recurring Expenses & Subscription Management
- **Recurrence Engine**:
  - Frequencies: `DAILY`, `WEEKLY`, `BI_WEEKLY`, `MONTHLY`, `QUARTERLY`, `SEMI_ANNUALLY`, `ANNUALLY`.
  - Recurrence Anchors & Month-End Clamping:
    - `day_of_month` (1–31): Clamped to the actual last day of the target month via `calendar.monthrange(year, month)[1]` (e.g., `day_of_month = 31` resolves to Feb 28/29 and Apr 30).
    - `day_of_week` (0=Monday .. 6=Sunday) for weekly/bi-weekly schedules.
  - Generation Modes:
    - `auto_post = True`: Automatically eligible for posting on due date (via manual sync trigger or background hook).
    - `auto_post = False` (`REMINDER_ONLY`): Surfaces in `/upcoming` for user approval with exact final amount (ideal for variable utility bills).
  - **Posting Idempotency**: Posting an occurrence records `(recurring_rule_id, scheduled_date)` on the generated `Transaction` (enforced by a unique partial index or service-level check) so the same scheduled date can never be posted twice.
- **Subscription Registry**:
  - Tracked via `is_subscription = True` on `RecurringTransaction`, with `is_active` and optional `end_date`.
  - **Monthly Equivalent Cost ($MEC$)**: Normalized monthly run-rate across all frequencies (e.g., an annual \$120 fee = \$10.00/month; bi-weekly \$50 = $\$50 \times 26 / 12$).
  - **Renewal Alerting**: Flag annual, semi-annual, and quarterly renewals occurring within the next 7 days.
- **Future Expense Projection**:
  - Forward-looking schedule of all scheduled recurring expenses/incomes for any 1–12 month window.

### 2.5 Feature 5: Monthly Credit Card Payment Projection Engine
Credit cards operate on distinct billing cycles and grace periods. Accurately projecting monthly cash outflows from checking accounts requires modeling these cycles:

```
Cycle Start (e.g., Mar 16)
       │
       ▼  Transactions accumulate into "Current Statement Balance"
Cycle Close / Statement Date (e.g., Apr 15)  ────► [Statement Finalized: $1,450.00]
       │
       ▼  Grace Period (typically 21–25 days)
Payment Due Date (e.g., May 10)  ────────────────► Auto-Pay Outflow from Checking
```

- **Credit Card Profile Attributes (`CreditCardProfile`)**:
  - `statement_close_day`: Day of month billing cycle closes (1–31, clamped to month-end).
  - `payment_due_day`: Day of month payment is debited from checking (1–31, clamped to month-end).
  - `payment_account_id`: FK to the depository/checking account used for payment.
  - `credit_limit`: Optional credit limit for utilization tracking.
  - `apr_percentage`: Optional APR (`Decimal(5, 2)`).
  - `payment_strategy`: `FULL_STATEMENT_BALANCE` (default), `MINIMUM_PAYMENT` (with configurable minimum floor/pct, e.g. `max($25, 2% of balance)`), or `FIXED_AMOUNT`.
- **Refined Projection Logic**:
  1. **Closed Cycles (Pending Payment)**:
     - Compute statement charges within `[StatementStart, StatementEnd]` minus refunds/credits in that window AND minus any `TRANSFER` payments already posted to the card after `StatementEnd`.
     - If remaining unpaid balance $> 0$ and `payment_due_date >= Today`, queue it as an upcoming outflow on `payment_due_date` (avoiding double-counting already-paid statements).
  2. **Active In-Progress Cycles (`Today <= StatementEnd`)**:
     - Current posted charges in `[StatementStart, Today]`
     - PLUS upcoming active recurring rules on the card scheduled in `(Today, StatementEnd]`
     - PLUS optional historical discretionary daily run-rate (`include_discretionary_estimate: bool = False`, opt-in so default projections remain deterministic)
     - Apply `payment_strategy` cap/rule to determine `projected_payment_amount` on the corresponding `payment_due_date`.
- **Debt & Utilization Warning**: Flag when card `current_balance / credit_limit >= 0.30` (30% utilization threshold).

### 2.6 Feature 6: Checking Account Cash Flow Projection & Liquidity Guard
- **Forecasting Horizon**: Configurable forward window (default `60` days; supported range `1–180` days).
- **Daily Cash Flow Simulation Algorithm**:
  - Starts from today's `available_balance` (i.e., `current_balance` already adjusted for `PENDING` transactions) so pending items are not missed or double-counted.
  - For each future day $t \in [\text{Today}, \text{Today} + N]$:
    $$\text{Balance}(t) = \text{Balance}(t-1) + \sum \text{Projected Inflows}(t) - \sum \text{Projected Outflows}(t)$$
  - **Inflows($t$)**: Scheduled active recurring `INCOME` and incoming recurring `TRANSFER`s (excluding any occurrence on `Today` already posted for that `recurring_rule_id`).
  - **Outflows($t$)**:
    - Scheduled active recurring `EXPENSE` and outgoing `TRANSFER`s on the checking account (excluding credit card auto-pay rules if modeled via `CreditCardProfile` to avoid double-counting).
    - Projected unpaid Credit Card bill payments landing on their `payment_due_date`.
- **Liquidity Health Indicators**:
  - **Minimum Projected Balance**: Lowest trough over the forecast window and the date it occurs (`min_projected_date`).
  - **Overdraft Risk (`has_overdraft_risk`)**: True if `min_projected_balance < Decimal("0.00")`.
  - **Low-Balance Buffer Warning (`has_low_balance_risk`)**: True if `min_projected_balance < account.safety_buffer`.
  - **Safe-to-Spend ("Discretionary Cushion")**:
    $$\text{Safe-to-Spend} = \max\left(0,\ \text{min\_projected\_balance}(30\text{d}) - \text{safety\_buffer}\right)$$
    Using the 30-day trough minus safety buffer guarantees that spending that cushion today will not cause any projected day in the next 30 days to breach the safety buffer.

---

## 3. Data Schema Specification (SQLModel in `backend/models.py`)

In accordance with `AGENTS.md` and `docs/DATABASE_DESIGN.md`:
- All SQLModel table classes (`table=True`) live in `backend/models.py` (under a clearly delimited `# === Personal Accounting Domain ===` section; if the file becomes unwieldy later, it may be refactored into a `backend/models/` package).
- Every explicit `__tablename__ = "..."` **must** carry `# type: ignore[assignment]` for Pyright compatibility.
- Every `Decimal` column **must** declare both `max_digits` and `decimal_places`.
- Timestamps use `datetime.datetime.now(datetime.timezone.utc)` (never deprecated `datetime.datetime.utcnow`).
- Shared enums live in `shared/shared/enums.py` (`Currency`, `AccountType`, `PaymentStrategy`, `CategoryType`, `TransactionType`, `TransactionStatus`, `RecurrenceFrequency`).
- All new models must be imported in `backend/migrations/env.py` for Alembic autogenerate, and `PRAGMA foreign_keys=ON;` must be enabled in `backend/app/core/database.py` so SQLite enforces foreign key integrity.
- **Developer-Only Migrations**: AI agents update `backend/models.py` only and never run Alembic commands or edit `backend/db.sql` directly. The developer runs `make backup`, `uv run alembic revision --autogenerate`, and `uv run alembic upgrade head`.

```mermaid
erDiagram
    ACCOUNT ||--o{ TRANSACTION : "source account"
    ACCOUNT ||--o{ TRANSACTION : "destination transfer"
    ACCOUNT ||--o| CREDIT_CARD_PROFILE : "credit cycle config"
    ACCOUNT ||--o{ RECURRING_TRANSACTION : "billed account"
    CATEGORY ||--o{ TRANSACTION : "classifies"
    CATEGORY ||--o{ RECURRING_TRANSACTION : "classifies"
    CATEGORY ||--o{ CATEGORY : "parent-of"
    RECURRING_TRANSACTION ||--o{ TRANSACTION : "generates"

    ACCOUNT {
        int id PK
        string name
        string account_type
        string currency
        decimal initial_balance
        decimal current_balance
        decimal safety_buffer
        boolean is_active
    }
    CREDIT_CARD_PROFILE {
        int id PK
        int account_id FK
        int payment_account_id FK
        int statement_close_day
        int payment_due_day
        decimal credit_limit
        decimal apr_percentage
        string payment_strategy
        decimal fixed_payment_amount
    }
    CATEGORY {
        int id PK
        int parent_id FK
        string name
        string category_type
        string icon
        decimal monthly_budget
        boolean is_system
    }
    TRANSACTION {
        uuid id PK
        int account_id FK
        int destination_account_id FK
        int category_id FK
        int recurring_rule_id FK
        date transaction_date
        date scheduled_date
        decimal amount
        string transaction_type
        string status
        string payee
    }
    RECURRING_TRANSACTION {
        int id PK
        int account_id FK
        int destination_account_id FK
        int category_id FK
        string name
        decimal expected_amount
        string transaction_type
        string frequency
        date start_date
        date end_date
        date next_due_date
        boolean is_subscription
        boolean auto_post
        boolean is_active
    }
```

### 3.1 Shared Enums (`shared/shared/enums.py`)

```python
from enum import StrEnum

class Currency(str, Enum):  # Existing enum in shared/shared/enums.py
    USD = "USD"
    THB = "THB"
    EUR = "EUR"

class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    CASH = "cash"
    INVESTMENT_CASH = "investment_cash"
    LOAN = "loan"

class PaymentStrategy(StrEnum):
    FULL_STATEMENT_BALANCE = "full_statement"
    MINIMUM_PAYMENT = "minimum_payment"
    FIXED_AMOUNT = "fixed_amount"

class CategoryType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"

class TransactionType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"

class TransactionStatus(StrEnum):
    PENDING = "pending"
    CLEARED = "cleared"
    RECONCILED = "reconciled"

class RecurrenceFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BI_WEEKLY = "bi_weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"
```

### 3.2 Entity Definitions (`backend/models.py`)

#### `AccountingAccount`
```python
class AccountingAccount(SQLModel, table=True):
    __tablename__ = "accounting_accounts"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, max_length=100)
    account_type: AccountType = Field(index=True)
    institution_name: str | None = Field(default=None, max_length=100)
    account_number_last4: str | None = Field(default=None, max_length=4)
    currency: Currency = Field(default=Currency.USD, max_length=3)
    initial_balance: Decimal = Field(
        default=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    current_balance: Decimal = Field(
        default=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    safety_buffer: Decimal = Field(
        default=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    is_active: bool = Field(default=True)
    created_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
```

#### `CreditCardProfile`
```python
class CreditCardProfile(SQLModel, table=True):
    __tablename__ = "accounting_credit_card_profiles"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id", unique=True)
    payment_account_id: int | None = Field(
        foreign_key="accounting_accounts.id", default=None
    )
    statement_close_day: int = Field(ge=1, le=31)
    payment_due_day: int = Field(ge=1, le=31)
    credit_limit: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    apr_percentage: Decimal | None = Field(
        default=None, max_digits=5, decimal_places=2
    )
    payment_strategy: PaymentStrategy = Field(
        default=PaymentStrategy.FULL_STATEMENT_BALANCE
    )
    fixed_payment_amount: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    min_payment_pct: Decimal = Field(
        default=Decimal("2.00"), max_digits=5, decimal_places=2
    )
    min_payment_floor: Decimal = Field(
        default=Decimal("25.00"), max_digits=12, decimal_places=2
    )
```

#### `AccountingCategory`
```python
class AccountingCategory(SQLModel, table=True):
    __tablename__ = "accounting_categories"  # type: ignore[assignment]
    __table_args__ = (
        UniqueConstraint("name", "parent_id", name="uq_accounting_category_name_parent"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    parent_id: int | None = Field(
        foreign_key="accounting_categories.id", default=None, index=True
    )
    category_type: CategoryType = Field(default=CategoryType.EXPENSE, index=True)
    icon: str | None = Field(default=None, max_length=50)
    monthly_budget: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    is_system: bool = Field(default=False)
```

#### `AccountingTransaction`
```python
class AccountingTransaction(SQLModel, table=True):
    __tablename__ = "accounting_transactions"  # type: ignore[assignment]
    __table_args__ = (
        Index("ix_acct_tx_account_date", "account_id", "transaction_date"),
        Index("ix_acct_tx_category_date", "category_id", "transaction_date"),
        UniqueConstraint(
            "recurring_rule_id",
            "scheduled_date",
            name="uq_acct_tx_recurring_scheduled",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id", index=True)
    destination_account_id: int | None = Field(
        foreign_key="accounting_accounts.id", default=None, index=True
    )
    category_id: int | None = Field(
        foreign_key="accounting_categories.id", index=True, default=None
    )
    recurring_rule_id: int | None = Field(
        foreign_key="accounting_recurring_transactions.id", default=None
    )

    transaction_date: datetime.date = Field(index=True)
    scheduled_date: datetime.date | None = Field(default=None)
    amount: Decimal = Field(max_digits=12, decimal_places=2, ge=Decimal("0.01"))
    transaction_type: TransactionType = Field(index=True)
    status: TransactionStatus = Field(default=TransactionStatus.CLEARED, index=True)

    payee: str = Field(index=True, max_length=150)
    notes: str | None = Field(default=None, max_length=500)
    created_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
```

#### `RecurringTransaction`
```python
class RecurringTransaction(SQLModel, table=True):
    __tablename__ = "accounting_recurring_transactions"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id", index=True)
    destination_account_id: int | None = Field(
        foreign_key="accounting_accounts.id", default=None
    )
    category_id: int | None = Field(
        foreign_key="accounting_categories.id", default=None
    )

    name: str = Field(max_length=150)
    expected_amount: Decimal = Field(
        max_digits=12, decimal_places=2, ge=Decimal("0.01")
    )
    transaction_type: TransactionType = Field(default=TransactionType.EXPENSE)
    frequency: RecurrenceFrequency = Field(default=RecurrenceFrequency.MONTHLY)

    start_date: datetime.date
    end_date: datetime.date | None = Field(default=None)
    next_due_date: datetime.date = Field(index=True)

    day_of_month: int | None = Field(default=None, ge=1, le=31)
    day_of_week: int | None = Field(default=None, ge=0, le=6)  # 0=Mon, 6=Sun

    is_subscription: bool = Field(default=False)
    auto_post: bool = Field(default=False)
    is_active: bool = Field(default=True)
```

---

## 4. Business Logic & Algorithms

### 4.1 Atomic Ledger Balance Mutation
Whenever an `AccountingTransaction` is created, updated, or deleted:
- Only `CLEARED` and `RECONCILED` transactions affect `Account.current_balance`.
- Signed effect helper `_apply_transaction_delta(session, tx, sign: Literal[1, -1])`:
  - `INCOME`: `account.current_balance += sign * tx.amount`
  - `EXPENSE`:
    - If `account.account_type in {CREDIT_CARD, LOAN}`: `account.current_balance += sign * tx.amount` (debt increases)
    - Else (Asset): `account.current_balance -= sign * tx.amount`
  - `TRANSFER`:
    - Source `account`: subtract `sign * tx.amount` if Asset, or add if Liability.
    - Destination `destination_account`: add `sign * tx.amount` if Asset, or **subtract** `sign * tx.amount` if Liability (paying down a credit card or loan!).
- On `PATCH` or `DELETE`, revert the old transaction's delta (`sign = -1`) and, for `PATCH`, apply the updated transaction's delta (`sign = 1`) within the same `session.commit()` transaction.

### 4.2 Credit Card Monthly Payment Projection
Given a Credit Card account $C$ with `CreditCardProfile` and target forecast window $[Today, Today + N]$:
1. **Resolve Clamped Dates**: Helper `clamp_day(year, month, day) -> date` using `calendar.monthrange(year, month)[1]`.
2. **Enumerate Upcoming Due Dates** $D$ falling in $[Today, Today + N]$:
   - If `due_day < close_day`, the due date $D$ in month $M$ pays the statement closing on `close_day` in month $M - 1$.
   - Otherwise, $D$ in month $M$ pays the statement closing on `close_day` in month $M$ (same month, after close).
   - Let $StatementEnd$ be that cycle's close date, and $StatementStart = \text{prev\_month\_close\_date} + 1\text{ day}$.
3. **Compute Statement Balance**:
   - **Closed Cycle (`Today > StatementEnd`)**:
     $$\text{StatementCharges} = \sum_{t \in [StatementStart, StatementEnd]} \text{charges}(t) - \text{credits}(t)$$
     $$\text{PaymentsAfterClose} = \sum_{p \in (StatementEnd, Today]} \text{transfers\_into\_card}(p)$$
     $$\text{UnpaidStatementBalance} = \max\left(0,\ \text{StatementCharges} - \text{PaymentsAfterClose}\right)$$
   - **Open Cycle (`Today <= StatementEnd`)**:
     $$\text{PostedToDate} = \sum_{t \in [StatementStart, Today]} \text{charges}(t) - \text{credits}(t)$$
     $$\text{ScheduledRecurring} = \sum_{\substack{r \in \text{Recurring}(C) \\ Today < r.date \le StatementEnd}} r.\text{expected\_amount}$$
     $$\text{DiscretionaryEst} = \text{avg\_daily\_non\_recurring} \times (StatementEnd - Today).\text{days} \quad (\text{only if opt-in})$$
     $$\text{ProjectedStatementBalance} = \max\left(0,\ \text{PostedToDate} + \text{ScheduledRecurring} + \text{DiscretionaryEst}\right)$$
4. **Apply `payment_strategy`**:
   - `FULL_STATEMENT_BALANCE`: `projected_payment = balance`
   - `FIXED_AMOUNT`: `projected_payment = min(balance, fixed_payment_amount)`
   - `MINIMUM_PAYMENT`: `projected_payment = min(balance, max(min_payment_floor, balance * min_payment_pct / 100))`
5. Queue projected outflow on `payment_account_id` on date $D$ if `projected_payment > 0`.

### 4.3 Checking Account Cash Flow Simulation
Inputs: `account_id`, `days` (default `60`, max `180`), `include_discretionary_cc: bool = False`.
1. Compute `starting_available_balance` = `account.current_balance` adjusted for any `PENDING` transactions on the account.
2. Build `daily_events: dict[datetime.date, list[ProjectedEvent]]` across $[Today, Today + N]$:
   - Add upcoming active `RecurringTransaction` occurrences for this account (skipping any `(rule.id, date)` already posted as an `AccountingTransaction`).
   - Add projected credit card bill payments from §4.2 where `profile.payment_account_id == account.id`.
3. Walk day-by-day from `day_offset = 0` to `days`:
   - Accumulate `inflows`, `outflows`, `projected_balance`, `events` list.
   - Track `min_projected_balance` and `min_projected_date`.
4. Evaluate `has_overdraft_risk = min_projected_balance < Decimal("0.00")`, `has_low_balance_risk = min_projected_balance < account.safety_buffer`, and `safe_to_spend_amount = max(Decimal("0.00"), min_30d_balance - account.safety_buffer)`.

---

## 5. REST API Endpoints Specification

All routes mount under `/api/v1/accounting` via `backend/app/api/api.py`, validating against `goose-shared` Pydantic schemas (`shared/shared/schemas/accounting/`). Collection root decorators use `""` (never `"/"`) to prevent `307 Temporary Redirect` issues with clients.

* **Monetary Serialization**: `Decimal` fields serialize as 2-decimal strings (e.g. `"1450.00"`) per Pydantic v2 and `docs/API_DESIGN.md`.
* **Error Format**: Standard FastAPI `{"detail": "..."}` (`400`, `404`, `409`, `422`).

### 5.1 Accounts (`/api/v1/accounting/accounts`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/accounts` | List all accounts with `current_balance` and computed `available_balance` |
| `POST` | `/api/v1/accounting/accounts` | Create a new account (`201 Created`) |
| `GET` | `/api/v1/accounting/accounts/{account_id}` | Get account details and credit card profile (if applicable) |
| `PATCH` | `/api/v1/accounting/accounts/{account_id}` | Update account metadata, `safety_buffer`, or `is_active` |
| `DELETE` | `/api/v1/accounting/accounts/{account_id}` | Soft-deactivate account (`is_active=False`) |
| `PUT` | `/api/v1/accounting/accounts/{account_id}/credit-card-profile` | Create or update `CreditCardProfile` for a `credit_card` account |

### 5.2 Categories (`/api/v1/accounting/categories`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/categories` | List category hierarchy (tree or flat) |
| `POST` | `/api/v1/accounting/categories` | Create a category or subcategory (`201 Created`) |
| `PATCH` | `/api/v1/accounting/categories/{category_id}` | Rename, update icon, or set `monthly_budget` |
| `DELETE` | `/api/v1/accounting/categories/{category_id}` | Delete non-system category (blocked `409` if referenced by transactions) |
| `POST` | `/api/v1/accounting/categories/seed-defaults` | Idempotently seed default personal finance categories |

### 5.3 Transactions (`/api/v1/accounting/transactions`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/transactions` | Filter transactions (`account_id`, `category_id`, `start_date`, `end_date`, `type`, `status`, `search`, `limit`, `offset`) |
| `POST` | `/api/v1/accounting/transactions` | Record a transaction (`EXPENSE`, `INCOME`, or `TRANSFER`) & atomically update balances (`201 Created`) |
| `GET` | `/api/v1/accounting/transactions/{transaction_id}` | Get single transaction by UUID |
| `PATCH` | `/api/v1/accounting/transactions/{transaction_id}` | Edit transaction & atomically reconcile balance delta |
| `DELETE` | `/api/v1/accounting/transactions/{transaction_id}` | Delete transaction & revert balance mutation |

### 5.4 Analytics & Budgets (`/api/v1/accounting/analytics`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/analytics/category-summary` | Spend grouped by category & currency for `start_date..end_date` |
| `GET` | `/api/v1/accounting/analytics/monthly-breakdown` | Month-over-month income vs. expense series (excludes transfers) |
| `GET` | `/api/v1/accounting/analytics/budget-status` | Actual spend vs. `monthly_budget` per category for a given `YYYY-MM` |
| `GET` | `/api/v1/accounting/analytics/pacing` | Current period vs. prior period cumulative spend comparison |

### 5.5 Recurring Rules & Subscriptions (`/api/v1/accounting/recurring`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/recurring` | List recurring rules and subscriptions (with computed Monthly Equivalent Cost) |
| `POST` | `/api/v1/accounting/recurring` | Create recurring rule / subscription (`201 Created`) |
| `PATCH` | `/api/v1/accounting/recurring/{rule_id}` | Update amount, frequency, anchor, or `is_active` |
| `DELETE` | `/api/v1/accounting/recurring/{rule_id}` | Deactivate or remove recurring rule |
| `POST` | `/api/v1/accounting/recurring/{rule_id}/post-now` | Post an occurrence idempotently (supports overriding amount for variable bills) |
| `POST` | `/api/v1/accounting/recurring/sync-due` | Auto-post all due `auto_post=True` occurrences up to today |
| `GET` | `/api/v1/accounting/recurring/upcoming` | Upcoming scheduled occurrences & renewal alerts for next `N` days |

### 5.6 Projections & Cash Flow (`/api/v1/accounting/projections`)
| Method | Endpoint | Summary |
| :--- | :--- | :--- |
| `GET` | `/api/v1/accounting/projections/credit-card-bills` | Projected statement balances and due dates for all active credit cards |
| `GET` | `/api/v1/accounting/projections/cash-flow` | Daily forward cash flow timeline (`account_id`, `days=60`, `include_discretionary_cc=false`) |
| `GET` | `/api/v1/accounting/projections/liquidity-summary` | Summary across depository accounts: liquid cash, 30d low, overdraft risk, safe-to-spend |

---

## 6. Shared Pydantic Schemas (`shared/shared/schemas/accounting/`) & TypeScript Mirrors

Following Goose's existing `shared/shared/schemas/` convention, public contracts use `*BaseSchema`, `*CreateRequest`, `*UpdateRequest`, and `*Response` (`model_config = ConfigDict(from_attributes=True)`):

```text
shared/shared/
├── enums.py                       # Currency + Accounting enums (AccountType, TransactionType, etc.)
└── schemas/
    ├── __init__.py
    └── accounting/
        ├── __init__.py
        ├── account.py             # AccountCreateRequest, AccountUpdateRequest, AccountResponse, CreditCardProfileUpsert/Response
        ├── category.py            # CategoryCreateRequest, CategoryUpdateRequest, CategoryResponse
        ├── transaction.py         # TransactionCreateRequest, TransactionUpdateRequest, TransactionResponse
        ├── analytics.py           # CategorySummaryResponse, MonthlyBreakdownPoint, BudgetStatusResponse, PacingResponse
        ├── recurring.py           # RecurringCreateRequest, RecurringUpdateRequest, RecurringResponse, UpcomingOccurrence
        └── projection.py          # DailyCashFlowPoint, CashFlowForecastResponse, CreditCardBillProjection, LiquiditySummaryResponse
```

All schemas are mirrored in `web/src/app/core/models/accounting.model.ts`, with `Decimal` fields typed as `string` (matching Pydantic v2 JSON serialization) and parsed cleanly in UI display pipes/formatters.

---

## 7. Angular Web Client UI Specification (`web/` Only)

> **Scope Note**: The legacy `budget/` prototype and `tui/` directory are excluded from this specification. All frontend development targets `web/` using Angular v22+ standalone components, Signals, Angular Material (Material 3), and SCSS per `web/AGENTS.md` and `AGENTS.md`.

### 7.1 Technical Standards (`web/AGENTS.md`)
- **Standalone & Signals**: Do not set `standalone: true` or explicit `ChangeDetectionStrategy.OnPush` (both are defaults in Angular v22+). Use `signal()`, `computed()`, `input()`, `output()`, and `inject()`.
- **Forms & Templates**: Prefer Signal Forms (`@angular/forms/signals`) or Reactive Forms; use native control flow (`@if`, `@for`, `@switch`); avoid `CommonModule`, `ngClass`, and `ngStyle`.
- **Styling & Accessibility**: Use `src/material-theme.scss`, `src/_mixins.scss`, and `src/styles.scss` (no Tailwind CSS). Pass WCAG AA contrast, keyboard navigation, and AXE checks.
- **Routing & SSR**: Register `/accounting` as a lazy-loaded feature route (`loadChildren`) in `web/src/app/app.routes.ts`, and configure `/accounting/**` with `RenderMode.Client` in `web/src/app/app.routes.server.ts` so dynamic API data is fetched client-side without SSR prerender failures.

### 7.2 Feature Views (`web/src/app/features/accounting/`)
1. **Cash Flow Command Center (`/accounting` / `/accounting/overview`)**:
   - **Hero Cards**: Total Liquid Cash, Total Credit Card Debt, 30-Day Safe-to-Spend Cushion, Lowest Projected Balance.
   - **Cash Flow Timeline**: Interactive 30/60/90-day checking balance projection chart/table highlighting days below `safety_buffer` or `$0`.
   - **Upcoming Obligations**: Actionable list of upcoming credit card auto-pays, subscriptions, and reminder bills (`Post Now` button).
2. **Transaction Ledger & Quick-Add (`/accounting/transactions`)**:
   - Filterable Material table (Account, Category, Type, Date Range, Search).
   - Quick-Add dialog/drawer supporting Expense, Income, and Transfer (hiding Category and showing Destination Account when `TRANSFER` is selected).
3. **Category Analytics & Budgets (`/accounting/analytics`)**:
   - Period selector (This Month, Last Month, YTD, Custom) and currency filter.
   - Category spend breakdown table + visual bars, monthly pacing indicator, and budget progress bars with 75%/90%/100% status badges.
4. **Subscriptions & Credit Cards Hub (`/accounting/recurring` & `/accounting/accounts`)**:
   - Subscription grid showing Monthly Equivalent Cost ($MEC$) and Annual Cost totals + 7-day renewal alerts.
   - Account management cards and Credit Card cycle configurator (`statement_close_day`, `payment_due_day`, `payment_account_id`, `payment_strategy`).

---

## 8. Small-Iteration Incremental Coding Plan

Each iteration is designed as a small, reviewable batch per `AGENTS.md`. **No implementation code should be written without proposing the iteration's changes first.** Developer migration checkpoints are explicitly marked (remember: agents do not run Alembic or edit `backend/db.sql`).

### Iteration 0: Prerequisites & Backend Test Harness (Fix Blockers First)
- **Scope**: Enable `PRAGMA foreign_keys=ON;` in `backend/app/core/database.py`, tighten CORS origins in `backend/app/main.py`, add `pytest` + `httpx` dev dependencies and in-memory SQLite test fixture in `backend/tests/conftest.py`.
- **Developer Action**: Resolve `BUG-01` (pending investment migration for `StockGuidance` / `StockEarning`) via `make backup` + Alembic before adding accounting tables.
- **Verification**: `make check-backend`, `uv run pytest`.

### Iteration 1: Accounting Enums, Accounts & Categories Models + Shared Schemas
- **Scope**:
  - Add `AccountType`, `PaymentStrategy`, `CategoryType`, `TransactionType`, `TransactionStatus`, `RecurrenceFrequency` to `shared/shared/enums.py`.
  - Add `shared/shared/schemas/accounting/account.py` and `category.py`.
  - Add `AccountingAccount` and `AccountingCategory` to `backend/models.py` and import them in `backend/migrations/env.py`.
- **Developer Migration Checkpoint #1**: Run `make backup`, generate & review Alembic migration for `accounting_accounts` and `accounting_categories`, and run `uv run alembic upgrade head`.
- **Verification**: `make check-backend`.

### Iteration 2: Accounts & Categories CRUD, Seeder & REST Endpoints
- **Scope**:
  - Implement `backend/app/crud/accounting_account.py` and `accounting_category.py` (including parent depth <= 2 & cycle validation, and idempotent default category seeder).
  - Add routers `backend/app/api/endpoints/accounting/accounts.py` and `categories.py`, mounted under `/api/v1/accounting/...`.
  - Unit & API integration tests for account CRUD, category hierarchy validation, and seeder idempotency.
- **Verification**: `make check-backend`, `uv run pytest`.

### Iteration 3: Transaction Ledger, Atomic Balance Service & Transfer Logic
- **Scope**:
  - Add `AccountingTransaction` to `backend/models.py` and `shared/shared/schemas/accounting/transaction.py`.
  - **Developer Migration Checkpoint #2**: `make backup` + Alembic migration for `accounting_transactions`.
  - Implement `backend/app/services/accounting_ledger.py` (atomic balance mutation for Asset vs. Liability, `PENDING` vs. `CLEARED` handling, transfer validation, update/delete reversal) and `crud/accounting_transaction.py`.
  - Add `/api/v1/accounting/transactions` endpoints + thorough unit/API tests (expenses on checking vs. credit card, transfers paying down credit card, edit/delete reversals, pending transactions).
- **Verification**: `make check-backend`, `uv run pytest`.

### Iteration 4: Category Analytics, Pacing & Budget Status Engine
- **Scope**:
  - Add `shared/shared/schemas/accounting/analytics.py`.
  - Implement `backend/app/services/accounting_analytics.py` (category aggregation excluding transfers, currency grouping, period pacing, monthly budget utilization).
  - Add `/api/v1/accounting/analytics` endpoints + tests verifying transfer exclusion and multi-currency separation.
- **Verification**: `make check-backend`, `uv run pytest`.

### Iteration 5: Angular Web Foundation — Accounting Shell, Accounts & Ledger UI
- **Scope**:
  - Add `web/src/app/core/models/accounting.model.ts` and `web/src/app/core/services/accounting.service.ts` (using configurable base URL).
  - Add lazy-loaded `/accounting` routes (`web/src/app/app.routes.ts`) + `RenderMode.Client` in `app.routes.server.ts`, plus navbar link in `app.html`.
  - Build Accounts list/create view and Transaction Ledger + Quick-Add Expense/Income/Transfer dialog.
- **Verification**: `make check-web`, `npm --prefix web test`, `npm --prefix web run build`.

### Iteration 6: Angular Web Category Analytics & Budget Tracking UI
- **Scope**:
  - Build Category Breakdown & Budget Status view under `web/src/app/features/accounting/analytics/`.
  - Support period filters, currency selector, budget target editing, and WCAG AA accessible progress indicators.
- **Verification**: `make check-web`, `npm --prefix web test`.

### Iteration 7: Recurring Transactions & Subscription Engine (Backend + Web)
- **Scope**:
  - Add `RecurringTransaction` to `backend/models.py` and `shared/shared/schemas/accounting/recurring.py`.
  - **Developer Migration Checkpoint #3**: `make backup` + Alembic migration for `accounting_recurring_transactions` and `accounting_transactions.recurring_rule_id` FK.
  - Implement `backend/app/services/accounting_recurring.py` (month-end clamping, `next_due_date` advancement, MEC calculator, idempotent `post-now` and `sync-due`, renewal alerts).
  - Add `/api/v1/accounting/recurring` endpoints, pytest suite (leap years, 31st-of-month clamping, idempotency), and Web Subscription Hub UI.
- **Verification**: `make check`, `uv run pytest`, `npm --prefix web test`.

### Iteration 8: Credit Card Profile & Monthly Payment Projection Engine (Backend + Web)
- **Scope**:
  - Add `CreditCardProfile` to `backend/models.py` and profile schemas in `shared/shared/schemas/accounting/`.
  - **Developer Migration Checkpoint #4**: `make backup` + Alembic migration for `accounting_credit_card_profiles`.
  - Implement `backend/app/services/accounting_projections.py` (closed-statement unpaid balance minus post-close payments, open-cycle charges + scheduled recurring + opt-in discretionary run-rate, payment strategies).
  - Add `/api/v1/accounting/accounts/{id}/credit-card-profile` and `/api/v1/accounting/projections/credit-card-bills` endpoints, edge-case tests, and Credit Card Settings/Projection UI.
- **Verification**: `make check`, `uv run pytest`, `npm --prefix web test`.

### Iteration 9: Checking Cash Flow Simulation & Command Center Dashboard (Backend + Web)
- **Scope**:
  - Extend `accounting_projections.py` with daily simulation (`0..180` days), overdraft & `safety_buffer` checks, and `safe_to_spend_amount`.
  - Expose `/api/v1/accounting/projections/cash-flow` and `/liquidity-summary` + thorough simulation tests.
  - Build Cash Flow Command Center dashboard in `web/` (hero liquidity cards, interactive projection timeline, upcoming bills & obligations feed).
- **Verification**: `make check`, `uv run pytest`, `npm --prefix web test`, `npm --prefix web run build`.

### Iteration 10: Post-MVP Enhancements & Investment Bridge
- **Scope**:
  - Optional: Split Transactions (`accounting_transaction_splits`) and Tags.
  - Investment Bridge service (`backend/app/services/wealth_bridge.py`) + `/api/v1/wealth/summary` combining liquid net worth, investment portfolio value, and **Passive Income Coverage (FI Tracker)** using `StockDividend` projections vs. recurring living expenses.
- **Verification**: `make check`, `uv run pytest`, `npm --prefix web test`.

---

## 9. Specification Change Log (v1.0 → v2.0)

| Area | v1.0 (2 Months Ago) | v2.0 (Aligned with Goose v0.1.0) |
| :--- | :--- | :--- |
| **Client Scope** | Referenced Textual TUI (`tui/`) and legacy `budget/` | Aligned exclusively to Angular v22+ Web App (`web/`, Material 3 + SCSS + Signals) per `docs/PROJECT_STRUCTURE.md` and `web/AGENTS.md` |
| **Package Paths** | `shared/schemas/accounting/`, `backend/app/models/accounting.py` | Aligned to `shared/shared/schemas/accounting/`, `shared/shared/enums.py`, and `backend/models.py` (`# type: ignore[assignment]`, `max_digits` + `decimal_places`) |
| **API Prefix & Routes** | `/api/accounting/...` | Mounted under `/api/v1/accounting/...` matching `backend/app/main.py`; collection roots use `""` to avoid 307 redirects |
| **Schema & ER Consistency** | Mentioned `TRANSACTION_SPLIT` in ER diagram without table spec; used `datetime.utcnow` | Deferred splits/tags cleanly to Iteration 10; switched to `datetime.now(datetime.timezone.utc)`; added `safety_buffer`, `initial_balance`, `scheduled_date` idempotency, and `PRAGMA foreign_keys=ON` |
| **Currency & Sign Rules** | Multi-currency & liability sign conventions ambiguous | Reused `Currency` enum (`USD`, `THB`, `EUR`); defined Asset vs. Liability sign rules, `PENDING` vs. `CLEARED` handling, and per-currency grouping |
| **Projection Edge Cases** | Credit card closed statements risked double-counting payments; month-end day 31 unspecified | Subtracts post-close payments from closed statements; clamps days via `calendar.monthrange`; makes discretionary run-rate opt-in; ties `Safe-to-Spend` to 30-day trough minus `safety_buffer` |
| **Coding Plan** | Coarse 5-phase checklist | Granular 11-step small-iteration plan (Iterations 0–10) with explicit Developer Migration Checkpoints and verification gates |
