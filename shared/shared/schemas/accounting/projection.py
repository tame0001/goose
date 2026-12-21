import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from shared.enums import AccountType, Currency, PaymentStrategy

CashFlowEventType = Literal[
    "recurring_income",
    "recurring_expense",
    "recurring_transfer_in",
    "recurring_transfer_out",
    "credit_card_payment",
]


class CreditCardCycleBill(BaseModel):
    cycle_status: Literal["closed", "open"]
    statement_start_date: datetime.date
    statement_close_date: datetime.date
    payment_due_date: datetime.date
    posted_charges: Decimal
    refunds_and_credits: Decimal
    payments_applied: Decimal
    upcoming_recurring_charges: Decimal
    discretionary_estimate: Decimal
    statement_balance: Decimal
    projected_payment_amount: Decimal


class CreditCardBillProjection(BaseModel):
    account_id: int
    account_name: str
    currency: Currency
    payment_account_id: int | None = None
    payment_account_name: str | None = None
    payment_strategy: PaymentStrategy
    current_balance: Decimal
    credit_limit: Decimal | None = None
    utilization_pct: float | None = None
    is_high_utilization: bool
    bills: list[CreditCardCycleBill]


class CashFlowEventItem(BaseModel):
    label: str
    event_type: CashFlowEventType
    amount: Decimal
    signed_delta: Decimal
    source_id: int


class DailyCashFlowPoint(BaseModel):
    date: datetime.date
    starting_balance: Decimal
    inflows: Decimal
    outflows: Decimal
    ending_balance: Decimal
    below_safety_buffer: bool
    below_zero: bool
    events: list[CashFlowEventItem]


class CashFlowForecastResponse(BaseModel):
    account_id: int
    account_name: str
    currency: Currency
    start_date: datetime.date
    end_date: datetime.date
    days: int
    starting_available_balance: Decimal
    safety_buffer: Decimal
    min_projected_balance: Decimal
    min_projected_date: datetime.date
    has_overdraft_risk: bool
    has_low_balance_risk: bool
    safe_to_spend_amount: Decimal
    timeline: list[DailyCashFlowPoint]


class AccountLiquiditySnapshot(BaseModel):
    account_id: int
    account_name: str
    account_type: AccountType
    currency: Currency
    current_balance: Decimal
    available_balance: Decimal
    safety_buffer: Decimal
    min_projected_balance_30d: Decimal
    min_projected_date_30d: datetime.date
    safe_to_spend_amount: Decimal
    has_overdraft_risk: bool
    has_low_balance_risk: bool


class CurrencyLiquiditySummary(BaseModel):
    currency: Currency
    total_liquid_cash: Decimal
    total_credit_card_debt: Decimal
    lowest_projected_balance_30d: Decimal | None
    total_safe_to_spend_30d: Decimal
    accounts_at_overdraft_risk: int
    accounts_below_buffer: int
    accounts: list[AccountLiquiditySnapshot]


class LiquiditySummaryResponse(BaseModel):
    as_of_date: datetime.date
    currencies: list[CurrencyLiquiditySummary]
