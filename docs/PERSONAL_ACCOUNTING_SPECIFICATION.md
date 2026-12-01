# Personal Accounting Module: Specification Document

**Project:** Goose Personal Finance & Investment App  
**Component:** Personal Accounting (Separated from Investment Module)  
**Status:** Approved Specification / Ready for Implementation  
**Target Architecture:** FastAPI Backend (SQLModel), Shared Pydantic Schemas, Textual TUI & Angular Frontend

---

## 1. Executive Summary & Architecture Strategy

### 1.1 Goal
Provide a robust, privacy-first personal accounting and cash flow forecasting engine inside the Goose platform. It gives users immediate visibility into their day-to-day spending, categorizes expenses, tracks recurring subscriptions, projects monthly credit card obligations, and models checking account cash flow to eliminate overdraft risks and plan future liquidity.

### 1.2 Separation of Concerns: Accounting vs. Investment

To maintain clean architecture and code maintainability, the **Personal Accounting** module is strictly decoupled from the **Investment** module:

```
┌────────────────────────────────────────────────────────────────────────┐
│                               GOOSE APP                                │
├───────────────────────────────────┬────────────────────────────────────┤
│   Personal Accounting Domain      │         Investment Domain          │
│   (Liquid Cash & Debt Engine)     │    (Equities & Wealth Growth)      │
├───────────────────────────────────┼────────────────────────────────────┤
│ • Checking & Savings Accounts     │ • Brokerage / Custodial Accounts   │
│ • Credit Cards & Liabilities      │ • Stocks, ETFs, Options            │
│ • Income & Expense Recording      │ • Price Feeds (yfinance)           │
│ • Category Summaries & Budgets    │ • Analyst Targets & Valuations     │
│ • Subscriptions & Recurring Bills │ • Portfolio Allocation & Rebalance │
│ • Cash Flow & Bill Projections    │ • Dividend & Yield Analysis        │
└─────────────────┬─────────────────┴──────────────────┬─────────────────┘
                  │                                    │
                  └─────────────► [Bridge] ◄───────────┘
                       • Transfer transactions
                       • Dividend cash deposit sync
                       • Total Net Worth aggregation
```

#### Principles of Separation:
1. **Isolated Data Models**: Accounting tables (`accounts`, `categories`, `transactions`, `recurring_rules`, `credit_card_profiles`) have no direct hard foreign-key constraints to investment tables (`stocks`, `prices`, `analyst_targets`).
2. **The "Brokerage Cash Bridge"**: A Brokerage account can be registered as an `Account` in the accounting ledger (type: `INVESTMENT_CASH`). A transfer from Checking to Brokerage is recorded as a standard transfer transaction in accounting, without polluting portfolio holding records.
3. **Unified Net Worth Metric**: A high-level service combines `Liquid Net Worth` (Accounting: Assets − Liabilities) with `Invested Portfolio Value` (Investment: Holdings × Latest Prices) at the dashboard level only.

---

## 2. Core Functional Requirements

### 2.1 Feature 1: Account & Ledger Management
- **Supported Account Types**:
  - `CHECKING`: Primary depository account for income, direct debits, and bill payments.
  - `SAVINGS`: High-yield or emergency funds; tracks interest credits and transfers.
  - `CREDIT_CARD`: Revolving liability; charges increase balance, payments reduce balance.
  - `CASH`: Physical cash wallet for untracked point-of-sale expenses.
  - `INVESTMENT_CASH`: Cash component of investment accounts (bridge to investment module).
  - `LOAN`: Fixed installment liabilities (mortgage, auto, student loans).
- **Multi-Currency Support**: Base currency (default: USD) with decimal precision (avoid floating-point errors; use integer cents or `Decimal(12, 2)`).
- **Balance Tracking**:
  - `Current / Cleared Balance`: Posted transactions already cleared by financial institutions.
  - `Available Balance`: Cleared balance minus pending authorizations.

### 2.2 Feature 2: Transaction Recording (Expenses, Income, Transfers)
- **Transaction Types**:
  - `EXPENSE`: Decreases an asset account or increases a liability account; assigned to an expense category.
  - `INCOME`: Increases an asset account; assigned to an income category (e.g., Salary, Dividend, Bonus).
  - `TRANSFER`: Two-legged movement between two user accounts (e.g., Checking $\rightarrow$ Credit Card, Checking $\rightarrow$ Savings). **Critical**: Transfers are neutral to net spending and must never be double-counted as an expense.
- **Transaction Attributes**:
  - Date and optional execution time.
  - Amount (strictly positive; signed behavior determined by `type`).
  - Account ID (source) and Destination Account ID (for transfers).
  - Category ID (hierarchical: parent category + subcategory).
  - Payee / Merchant name.
  - Status: `PENDING`, `CLEARED`, `RECONCILED`.
  - Notes / Memo / Tags (e.g., `#tax-deductible`, `#vacation2026`).
  - Recurring Link ID (optional foreign key if generated by a recurring schedule).
- **Split Transactions**: Ability to split a single transaction receipt into multiple categories (e.g., a \$120 Costco receipt split into \$80 Groceries, \$25 Household Goods, and \$15 Clothing).

### 2.3 Feature 3: Expense Summarization & Category Analytics
- **Category Hierarchy**: Two-tier system (e.g., Parent: `Food & Dining`, Subcategories: `Groceries`, `Restaurants`, `Coffee`).
- **Standard Default Categories**:
  - *Housing*: Rent/Mortgage, Utilities, Internet, Home Maintenance.
  - *Food & Dining*: Groceries, Dining Out, Delivery, Coffee.
  - *Transportation*: Fuel, Public Transit, Rideshare, Auto Insurance, Maintenance.
  - *Subscriptions & Services*: Streaming, Cloud Software, Gym, Mobile Phone.
  - *Health & Wellness*: Medical, Pharmacy, Fitness.
  - *Personal & Shopping*: Clothing, Electronics, Personal Care, Hobbies.
  - *Financial & Fees*: Bank Fees, Credit Card Interest, Loan Interest.
  - *Income*: Primary Salary, Side Income, Investment Distribution, Refunds.
- **Analytics & Reporting**:
  - **Period Filtering**: Current month, previous month, Year-To-Date (YTD), last 30/60/90 days, or custom date range.
  - **Category Breakdown**: Total spend per category, percentage of total monthly outflow, visual donut/bar charts.
  - **Pacing & Comparison**: Current period vs. prior period spend velocity (e.g., "On day 15, spending is 12% lower than last month").
  - **Monthly Budget Targets**: Optional budget ceiling per category with visual progress bar and threshold indicators (75%, 90%, 100%+).

### 2.4 Feature 4: Recurring Expenses & Subscription Management
- **Recurrence Engine**:
  - Frequencies: `DAILY`, `WEEKLY`, `BI_WEEKLY`, `MONTHLY`, `QUARTERLY`, `SEMI_ANNUALLY`, `ANNUALLY`.
  - Recurrence Anchor:
    - Specific day of month (e.g., 1st, 15th, or last day of month).
    - Specific day of week (e.g., every other Friday for paychecks).
  - Generation Modes:
    - `AUTO_POST`: Automatically creates transaction on due date.
    - `REMINDER_ONLY`: Notifies user to approve/post transaction with exact final amount (ideal for variable bills like electric or water).
- **Subscription Registry**:
  - Name (e.g., "Netflix", "GitHub Pro", "Gym Membership").
  - Billing Account (e.g., "Chase Sapphire Preferred").
  - Status: `ACTIVE`, `PAUSED`, `CANCELLED`.
  - Cost tracking: Monthly equivalent cost ($MEC$) calculated for all frequencies (e.g., an annual \$120 fee = \$10/month).
  - Renewal alerting: Warn user 3–7 days prior to annual or quarterly renewal.
- **Future Expense Projection**:
  - Forward-looking schedule of all scheduled recurring expenses for the next 1 to 12 months.

### 2.5 Feature 5: Monthly Credit Card Payment Projection Engine
Credit cards operate on distinct billing cycles and grace periods. Accurately projecting the monthly cash outflow from the checking account requires modeling these cycles:

```
Cycle Start (e.g., Mar 16)
       │
       ▼  Transactions accumulate into "Current Statement Balance"
Cycle Close / Statement Date (e.g., Apr 15)  ────► [Statement Finalized: $1,450.00]
       │
       ▼  Grace Period (typically 21–25 days)
Payment Due Date (e.g., May 10)  ────────────────► Auto-Pay Outflow from Checking
```

- **Credit Card Profile Attributes**:
  - `statement_close_day`: Day of month when billing cycle closes (1–31).
  - `payment_due_day`: Day of month payment is drawn from checking account (1–31).
  - `payment_account_id`: Foreign key to the checking account used for payment.
  - `payment_strategy`: `FULL_STATEMENT_BALANCE` (default), `MINIMUM_PAYMENT`, or `FIXED_AMOUNT`.
- **Projection Logic**:
  1. **Closed Cycles (Pending Payment)**: If the statement has already closed but the due date has not yet arrived, the exact closed statement amount is queued as an upcoming cash outflow on the `payment_due_day`.
  2. **Active In-Progress Cycles**:
     - Current posted charges in this billing window.
     - PLUS upcoming recurring charges (subscriptions) scheduled to hit before `statement_close_day`.
     - PLUS an estimated daily discretionary spending rate based on historical average.
     - The sum forms the **Projected Statement Balance**, scheduled to be debited on the next month's `payment_due_day`.
- **Debt & Utilization Warning**: Alert when card utilization reaches 30% of credit limit.

### 2.6 Feature 6: Checking Account Cash Flow Projection & Liquidity Guard
- **Forecasting Horizon**: User-configurable forward window (30, 60, 90, or 180 days).
- **Daily Cash Flow Simulation Algorithm**:
  For each future day $t$ from $Today$ to $Today + N$:
  $$\text{Balance}(t) = \text{Balance}(t-1) + \sum \text{Projected Inflows}(t) - \sum \text{Projected Outflows}(t)$$
  Where:
  - **Inflows($t$)**:
    - Scheduled salary / paycheck deposits.
    - Recurring side income or pension.
    - Expected one-off incoming transfers.
  - **Outflows($t$)**:
    - Direct debits / ACH recurring charges (Rent, Mortgage, Utilities).
    - Projected Credit Card payments landing on their respective `payment_due_day`.
    - Recurring subscription charges routed directly to checking.
    - One-off scheduled future payments.
- **Liquidity Health Indicators**:
  - **Minimum Projected Balance**: The lowest trough the checking account will hit over the forecast window.
  - **Overdraft Risk Warning**: Triggered if projected balance drops below \$0 (or user-defined safety threshold, e.g., \$500).
  - **Safe-to-Spend ("Discretionary Cushion")**:
    $$\text{Safe-to-Spend} = \text{Current Balance} + \sum \text{Income before next major bills} - \sum \text{Obligations before next income} - \text{Safety Buffer}$$

---

## 3. Data Schema Specification (SQLModel / Database Entities)

The data model is implemented with `SQLModel` (compatible with FastAPI and Alembic). All tables will reside in `backend/app/models/accounting.py` (or individual model files).

```mermaid
erDiagram
    ACCOUNT ||--o{ TRANSACTION : "records"
    ACCOUNT ||--o| CREDIT_CARD_PROFILE : "has configuration"
    ACCOUNT ||--o{ RECURRING_TRANSACTION : "draws from"
    CATEGORY ||--o{ TRANSACTION : "classifies"
    CATEGORY ||--o{ RECURRING_TRANSACTION : "classifies"
    CATEGORY ||--o{ CATEGORY : "parent-of"
    TRANSACTION ||--o{ TRANSACTION_SPLIT : "splits into"
    RECURRING_TRANSACTION ||--o{ TRANSACTION : "generates"

    ACCOUNT {
        int id PK
        string name
        string account_type
        decimal current_balance
        string currency
        boolean is_active
    }
    CREDIT_CARD_PROFILE {
        int id PK
        int account_id FK
        int payment_account_id FK
        int statement_close_day
        int payment_due_day
        decimal credit_limit
        string payment_strategy
    }
    CATEGORY {
        int id PK
        int parent_id FK
        string name
        string category_type
        string icon
        decimal monthly_budget
    }
    TRANSACTION {
        uuid id PK
        int account_id FK
        int destination_account_id FK
        int category_id FK
        date transaction_date
        decimal amount
        string transaction_type
        string payee
        string status
        int recurring_rule_id FK
    }
    RECURRING_TRANSACTION {
        int id PK
        int account_id FK
        int category_id FK
        string name
        decimal expected_amount
        string frequency
        date start_date
        date next_due_date
        boolean is_subscription
        boolean auto_post
        boolean is_active
    }
```

### 3.1 Entity Definitions (Python / SQLModel)

#### `Account`
```python
from decimal import Decimal
import datetime
from enum import StrEnum
from sqlmodel import SQLModel, Field, Relationship
import uuid

class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    CASH = "cash"
    INVESTMENT_CASH = "investment_cash"
    LOAN = "loan"

class Account(SQLModel, table=True):
    __tablename__ = "accounting_accounts"
    
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, max_length=100)
    account_type: AccountType = Field(index=True)
    institution_name: str | None = Field(default=None, max_length=100)
    account_number_last4: str | None = Field(default=None, max_length=4)
    current_balance: Decimal = Field(default=Decimal("0.00"), decimal_places=2)
    currency: str = Field(default="USD", max_length=3)
    is_active: bool = Field(default=True)
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
```

#### `CreditCardProfile`
```python
class PaymentStrategy(StrEnum):
    FULL_STATEMENT_BALANCE = "full_statement"
    MINIMUM_PAYMENT = "minimum_payment"
    FIXED_AMOUNT = "fixed_amount"

class CreditCardProfile(SQLModel, table=True):
    __tablename__ = "accounting_credit_card_profiles"
    
    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id", unique=True)
    payment_account_id: int | None = Field(foreign_key="accounting_accounts.id", default=None)
    statement_close_day: int = Field(ge=1, le=31)  # Day of month billing period ends
    payment_due_day: int = Field(ge=1, le=31)      # Day of month payment is debited
    credit_limit: Decimal | None = Field(default=None, decimal_places=2)
    apr_percentage: Decimal | None = Field(default=None, decimal_places=2)
    payment_strategy: PaymentStrategy = Field(default=PaymentStrategy.FULL_STATEMENT_BALANCE)
    fixed_payment_amount: Decimal | None = Field(default=None, decimal_places=2)
```

#### `Category`
```python
class CategoryType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"

class Category(SQLModel, table=True):
    __tablename__ = "accounting_categories"
    
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    parent_id: int | None = Field(foreign_key="accounting_categories.id", default=None)
    category_type: CategoryType = Field(default=CategoryType.EXPENSE)
    icon: str | None = Field(default=None, max_length=50)
    monthly_budget: Decimal | None = Field(default=None, decimal_places=2)
    is_system: bool = Field(default=False)
```

#### `Transaction`
```python
class TransactionType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"

class TransactionStatus(StrEnum):
    PENDING = "pending"
    CLEARED = "cleared"
    RECONCILED = "reconciled"

class Transaction(SQLModel, table=True):
    __tablename__ = "accounting_transactions"
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id", index=True)
    destination_account_id: int | None = Field(foreign_key="accounting_accounts.id", default=None) # For transfers
    category_id: int | None = Field(foreign_key="accounting_categories.id", index=True, default=None)
    
    transaction_date: datetime.date = Field(index=True)
    amount: Decimal = Field(decimal_places=2, ge=Decimal("0.01"))
    transaction_type: TransactionType = Field(index=True)
    status: TransactionStatus = Field(default=TransactionStatus.CLEARED, index=True)
    
    payee: str = Field(index=True, max_length=150)
    notes: str | None = Field(default=None, max_length=500)
    recurring_rule_id: int | None = Field(foreign_key="accounting_recurring_transactions.id", default=None)
    
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
```

#### `RecurringTransaction` (Subscriptions & Scheduled Income/Bills)
```python
class RecurrenceFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BI_WEEKLY = "bi_weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"

class RecurringTransaction(SQLModel, table=True):
    __tablename__ = "accounting_recurring_transactions"
    
    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="accounting_accounts.id")
    destination_account_id: int | None = Field(foreign_key="accounting_accounts.id", default=None)
    category_id: int | None = Field(foreign_key="accounting_categories.id", default=None)
    
    name: str = Field(max_length=150) # e.g. "Netflix", "Paycheck - Acme Corp"
    expected_amount: Decimal = Field(decimal_places=2, ge=Decimal("0.01"))
    transaction_type: TransactionType = Field(default=TransactionType.EXPENSE)
    frequency: RecurrenceFrequency = Field(default=RecurrenceFrequency.MONTHLY)
    
    start_date: datetime.date
    end_date: datetime.date | None = Field(default=None)
    next_due_date: datetime.date = Field(index=True)
    
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    day_of_week: int | None = Field(default=None, ge=0, le=6) # 0=Monday, 6=Sunday
    
    is_subscription: bool = Field(default=False)
    auto_post: bool = Field(default=False)
    is_active: bool = Field(default=True)
```

---

## 4. Business Logic & Algorithms

### 4.1 Credit Card Monthly Payment Projection

Given a Credit Card account $C$ and a target projection month $M$:

1. **Identify the Statement Window for Month $M$**:
   - `close_day` = $C.\text{profile}.\text{statement\_close\_day}$
   - `due_day` = $C.\text{profile}.\text{payment\_due\_day}$
   - If `due_day` < `close_day`, the payment for a statement is due in the *following calendar month* (e.g., Close = Mar 20, Due = Apr 15).
   - Let $StatementEnd$ be the cycle close date corresponding to due date $D$.
   - Let $StatementStart$ be $StatementEnd - 1\text{ month} + 1\text{ day}$.

2. **Compute Statement Balance**:
   - Case A: **Statement already closed ($Today > StatementEnd$)**:
     $$\text{Balance Due} = \sum_{\substack{t \in \text{Transactions}(C) \\ StatementStart \le t.date \le StatementEnd}} t.\text{amount} - \sum \text{Payments/Credits}$$
   - Case B: **Statement still open ($Today \le StatementEnd$)**:
     $$\text{Projected Balance} = \text{Current Posted Charges} + \sum_{\substack{r \in \text{Recurring}(C) \\ Today < r.date \le StatementEnd}} r.\text{expected\_amount} + \text{Estimated Discretionary Run-Rate}$$
3. **Queue Outflow Event**:
   - Create a projected `TRANSFER` outflow event on $C.\text{payment\_account\_id}$ (Checking) on date $D$ with amount = $\text{Projected Balance}$.

### 4.2 Checking Account Cash Flow Simulation (Forward Projection)

Inputs:
- Account ID: Target checking account.
- Forecast Horizon: $N$ days (e.g., 60 days).
- Initial Balance: Current cleared balance $B_0$.

Algorithm:
1. Initialize a timeline dictionary `daily_events[date] = []`.
2. **Collect Recurring Rules**:
   - For each active `RecurringTransaction` associated with this account (or destination account for income transfers):
     - Generate all projected occurrence dates $t$ within $[Today, Today + N]$.
     - Insert into `daily_events[t]` as positive (income) or negative (expense/outflow).
3. **Collect Credit Card Projected Payments**:
   - Query all credit card profiles where `payment_account_id == checking_account.id`.
   - Calculate projected payment dates and amounts via Section 4.1 falling within $[Today, Today + N]$.
   - Insert into `daily_events[payment_date]` as negative outflows.
4. **Compute Daily Running Balances**:
   ```python
   timeline = []
   current = initial_balance
   min_balance = initial_balance
   min_date = today

   for day_offset in range(N):
       d = today + timedelta(days=day_offset)
       day_inflows = sum(e.amount for e in daily_events[d] if e.amount > 0)
       day_outflows = sum(abs(e.amount) for e in daily_events[d] if e.amount < 0)
       current = current + day_inflows - day_outflows
       
       if current < min_balance:
           min_balance = current
           min_date = d
           
       timeline.append(DailyProjection(
           date=d,
           inflows=day_inflows,
           outflows=day_outflows,
           projected_balance=current,
           is_negative=current < 0
       ))
   ```
5. **Compute Status & Alerts**:
   - `overdraft_warning`: True if `min_balance < 0` (or below configurable minimum buffer, e.g., \$200).
   - `lowest_point_date`: `min_date`.

---

## 5. REST API Endpoints Specification

All endpoints are registered under `/api/accounting` and return responses validated against `goose-shared` Pydantic schemas.

### 5.1 Accounts (`/api/accounting/accounts`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | List all accounts with current balances and account types |
| `POST` | `/` | Create a new account |
| `GET` | `/{account_id}` | Retrieve single account details with recent transactions |
| `PATCH` | `/{account_id}` | Update account details (name, is_active, credit profile) |
| `DELETE` | `/{account_id}` | Soft-delete / deactivate account |

### 5.2 Transactions (`/api/accounting/transactions`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Search/filter transactions (query params: `account_id`, `category_id`, `start_date`, `end_date`, `type`, `limit`, `offset`) |
| `POST` | `/` | Record a new transaction (Expense, Income, or Transfer) |
| `GET` | `/{transaction_id}` | Get transaction details |
| `PATCH` | `/{transaction_id}` | Edit an existing transaction |
| `DELETE` | `/{transaction_id}` | Delete transaction (reverts account balance mutation) |

### 5.3 Summaries & Category Analytics (`/api/accounting/analytics`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/category-summary` | Aggregated spend grouped by category for a date range (sum, count, percentage) |
| `GET` | `/monthly-breakdown` | Month-over-month trend comparison of income vs. expenses |
| `GET` | `/budget-status` | Actual spend vs. monthly budget caps per category |

### 5.4 Recurring Rules & Subscriptions (`/api/accounting/recurring`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | List all active recurring transactions and subscriptions |
| `POST` | `/` | Create a new recurring schedule / subscription |
| `PATCH` | `/{rule_id}` | Update recurrence parameters (amount, frequency, active status) |
| `POST` | `/{rule_id}/post-now` | Manually post an occurrence of a reminder-only recurring rule |
| `GET` | `/upcoming` | Schedule of upcoming occurrences for next N days |

### 5.5 Projections & Cash Flow (`/api/accounting/projections`)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/credit-card-bills` | Projected statement balances and upcoming payment due dates for all credit cards |
| `GET` | `/cash-flow` | Forward daily cash flow timeline for a given checking account (query params: `account_id`, `days=60`) |
| `GET` | `/liquidity-summary` | High-level summary: current cash, lowest projected balance in 30 days, safe-to-spend cushion |

---

## 6. Shared Pydantic Schemas (`shared/schemas/accounting/`)

Following the Goose project structure, data contracts shared between FastAPI backend and frontend/TUI live in `shared/schemas/`:

```
shared/schemas/accounting/
├── __init__.py
├── account.py       # AccountCreate, AccountRead, AccountUpdate, CreditCardProfile
├── category.py      # CategoryCreate, CategoryRead, CategorySummary
├── transaction.py   # TransactionCreate, TransactionRead, TransactionFilter
├── recurring.py     # RecurringRuleCreate, RecurringRuleRead, SubscriptionItem
└── projection.py    # CashFlowForecast, DailyCashFlowPoint, CreditCardBillProjection
```

### Key Schema Snippets

```python
# shared/schemas/accounting/projection.py
from pydantic import BaseModel
from decimal import Decimal
import datetime

class DailyCashFlowPoint(BaseModel):
    date: datetime.date
    inflows: Decimal
    outflows: Decimal
    projected_balance: Decimal
    events: list[str]  # e.g., ["Paycheck: $2,500.00", "Amex Payment: -$840.00"]
    is_negative: bool

class CashFlowForecast(BaseModel):
    account_id: int
    account_name: str
    starting_balance: Decimal
    forecast_days: int
    min_projected_balance: Decimal
    min_projected_date: datetime.date
    safe_to_spend_amount: Decimal
    has_overdraft_risk: bool
    timeline: list[DailyCashFlowPoint]

class CreditCardBillProjection(BaseModel):
    card_account_id: int
    card_name: str
    statement_close_date: datetime.date
    payment_due_date: datetime.date
    projected_payment_amount: Decimal
    is_statement_closed: bool
    payment_account_id: int
    payment_account_name: str
```

---

## 7. User Interface Specifications

### 7.1 Angular Web Client (`budget/` or `web/`)
1. **Cash Flow Command Center (Primary Dashboard)**:
   - **Hero Cards**: Total Liquid Cash, Total Credit Card Debt, 30-Day Safe-to-Spend Cushion, Lowest Projected Balance.
   - **Interactive Cash Flow Chart**: Area/line chart showing projected checking balance day-by-day for next 60 days, with clear red alert shading if dipping below threshold.
   - **Upcoming Obligations List**: Collapsible list of upcoming credit card auto-pays, subscriptions, and paychecks with due countdowns.
2. **Transaction Ledger & Quick-Add**:
   - Quick expense recording modal with auto-complete payee and smart category suggestions.
   - Tagging, category dropdown with icons, and account selection.
3. **Category Breakdown**:
   - Interactive donut chart + sorted table with % of monthly spend.
   - Progress bars against monthly budgets.
4. **Subscription Hub**:
   - Monthly and annual total cost banner.
   - Grid cards of subscriptions with renewal frequency and next billing date.

### 7.2 Textual TUI Client (`tui/`)
- Screen: `screens/accounting_dashboard.py`
  - Top summary widget: Cleared Balance | 30-day Low | CC Due.
  - Middle widget: ASCII sparkline or table of 30-day projected balance.
  - Bottom split: Recent Transactions Table (left) and Category Spending (right).
- Keyboard shortcuts: `a` (Add expense), `t` (Record transfer), `c` (View Cash Flow).

---

## 8. Implementation Roadmap

```mermaid
flowchart LR
    P1[Phase 1: Foundation & Ledger] --> P2[Phase 2: Analytics & Categories]
    P2 --> P3[Phase 3: Recurring & Subscriptions]
    P3 --> P4[Phase 4: CC & Cash Flow Projections]
    P4 --> P5[Phase 5: Investment Module Bridge]
```

### Phase 1: Foundation & Ledger (Data & Core CRUD)
- [ ] Create `shared/schemas/accounting/` (accounts, transactions, categories).
- [ ] Add SQLModel models in `backend/app/models/accounting.py`.
- [ ] Run Alembic migration to create tables in `backend/db.sql`.
- [ ] Implement CRUD and REST endpoints for Accounts and Transactions.
- [ ] Verify transfer logic (balance debit from source, credit to destination, zero category impact).

### Phase 2: Category Taxonomy & Analytics Engine
- [ ] Pre-populate default category hierarchy with standard personal finance categories.
- [ ] Implement analytics router (`/api/accounting/analytics/category-summary`).
- [ ] Add period aggregation logic (Current Month, YTD, Custom Range).
- [ ] Implement monthly budget comparison endpoint.

### Phase 3: Recurring Transaction & Subscription Engine
- [ ] Create recurring transaction SQLModel table and schemas.
- [ ] Implement recurrence generator (calculate `next_due_date` across all frequencies).
- [ ] Add auto-post worker / endpoint hook for due recurring expenses.
- [ ] Build subscription management endpoints and monthly equivalent cost ($MEC$) calculator.

### Phase 4: Credit Card & Cash Flow Projection Engine
- [ ] Create credit card profile configuration table.
- [ ] Implement credit card statement cycle calculation logic.
- [ ] Implement forward cash flow simulation algorithm (0–180 days) for checking accounts.
- [ ] Add liquidity risk and overdraft warning detection.
- [ ] Expose `/api/accounting/projections/cash-flow` and `/credit-card-bills`.

### Phase 5: Investment Module Bridge
- [ ] Support `INVESTMENT_CASH` account type for brokerage cash balances.
- [ ] Provide dashboard-level Net Worth aggregation combining liquid accounting accounts with stock portfolio market value.
- [ ] Support dividend deposit linking from investment portfolio into accounting cash ledger.
