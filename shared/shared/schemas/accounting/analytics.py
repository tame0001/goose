import datetime
from decimal import Decimal

from pydantic import BaseModel

from shared.enums import BudgetAlertLevel, Currency, TransactionType


class CategorySummaryItem(BaseModel):
    category_id: int | None
    category_name: str
    parent_id: int | None = None
    parent_name: str | None = None
    icon: str | None = None
    total_amount: Decimal
    transaction_count: int
    share_pct: float


class CategorySummaryResponse(BaseModel):
    currency: Currency
    start_date: datetime.date
    end_date: datetime.date
    transaction_type: TransactionType
    total_amount: Decimal
    transaction_count: int
    items: list[CategorySummaryItem]


class MonthlyBreakdownPoint(BaseModel):
    month: str
    total_income: Decimal
    total_expense: Decimal
    net_cash_flow: Decimal
    savings_rate_pct: float | None = None


class MonthlyBreakdownResponse(BaseModel):
    currency: Currency
    start_date: datetime.date
    end_date: datetime.date
    months: list[MonthlyBreakdownPoint]


class CategoryBudgetStatusItem(BaseModel):
    category_id: int
    category_name: str
    parent_id: int | None = None
    icon: str | None = None
    monthly_budget: Decimal
    actual_spent: Decimal
    remaining: Decimal
    utilization_pct: float | None
    status: BudgetAlertLevel


class BudgetStatusResponse(BaseModel):
    month: str
    currency: Currency
    total_budget: Decimal
    total_spent: Decimal
    total_remaining: Decimal
    items: list[CategoryBudgetStatusItem]


class PacingDayPoint(BaseModel):
    day: int
    current_cumulative: Decimal
    prior_cumulative: Decimal


class PacingResponse(BaseModel):
    currency: Currency
    current_period_start: datetime.date
    current_period_end: datetime.date
    prior_period_start: datetime.date
    prior_period_end: datetime.date
    current_spend: Decimal
    prior_spend: Decimal
    delta_amount: Decimal
    delta_pct: float | None
    daily_average_current: Decimal
    projected_month_end_spend: Decimal
    daily_series: list[PacingDayPoint]
