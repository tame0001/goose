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
    "historical_income",
    "historical_expense",
    "historical_transfer_in",
    "historical_transfer_out",
    "pending_income",
    "pending_expense",
    "pending_transfer_in",
    "pending_transfer_out",
    "projected_interest",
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
    timeline: list[DailyCashFlowPoint]


class AccountLiquiditySnapshot(BaseModel):
    account_id: int
    account_name: str
    account_type: AccountType
    currency: Currency
    current_balance: Decimal
    available_balance: Decimal
    safety_buffer: Decimal


class CurrencyLiquiditySummary(BaseModel):
    currency: Currency
    total_liquid_cash: Decimal
    total_credit_card_debt: Decimal
    liability_30d: Decimal
    liability_90d: Decimal
    liability_365d: Decimal
    cash_ratio_30d: float | None
    cash_ratio_90d: float | None
    cash_ratio_365d: float | None
    accounts: list[AccountLiquiditySnapshot]


class LiquiditySummaryResponse(BaseModel):
    as_of_date: datetime.date
    currencies: list[CurrencyLiquiditySummary]


class LiquidCashTrendEvent(BaseModel):
    label: str
    event_type: CashFlowEventType
    amount: Decimal
    signed_delta: Decimal
    account_name: str | None = None


class LiquidCashTrendPoint(BaseModel):
    date: datetime.date
    ending_balance: Decimal
    inflows: Decimal
    outflows: Decimal
    net_delta: Decimal
    is_projected: bool
    below_safety_buffer: bool
    below_zero: bool
    events: list[LiquidCashTrendEvent]


class LiquidCashTrendResponse(BaseModel):
    currency: Currency
    as_of_date: datetime.date
    start_date: datetime.date
    end_date: datetime.date
    past_days: int
    future_days: int
    current_liquid_cash: Decimal
    total_safety_buffer: Decimal
    min_projected_balance: Decimal
    min_projected_date: datetime.date
    has_overdraft_risk: bool
    has_low_balance_risk: bool
    timeline: list[LiquidCashTrendPoint]
