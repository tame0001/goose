import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.services.accounting_analytics import (
    AnalyticsValidationError,
    get_budget_status,
    get_category_summary,
    get_monthly_breakdown,
    get_spend_pacing,
)
from shared.enums import Currency, TransactionType
from shared.schemas.accounting import (
    BudgetStatusResponse,
    CategorySummaryResponse,
    MonthlyBreakdownResponse,
    PacingResponse,
)

router = APIRouter()


@router.get("/category-summary", response_model=list[CategorySummaryResponse])
def read_category_summary(
    start_date: datetime.date | None = Query(
        default=None, description="Start date (inclusive)"
    ),
    end_date: datetime.date | None = Query(
        default=None, description="End date (inclusive)"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    transaction_type: TransactionType = Query(
        default=TransactionType.EXPENSE,
        description="Transaction type (expense or income)",
    ),
    rollup_to_parent: bool = Query(
        default=False,
        description="Roll subcategory totals up into their parent category",
    ),
    include_pending: bool = Query(
        default=True,
        description="Include pending transactions in totals",
    ),
    db: Session = Depends(get_db),
):
    """Retrieve category spend or income summaries grouped per currency."""
    try:
        return get_category_summary(
            db,
            start_date=start_date,
            end_date=end_date,
            currency=currency,
            transaction_type=transaction_type,
            rollup_to_parent=rollup_to_parent,
            include_pending=include_pending,
        )
    except AnalyticsValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/monthly-breakdown", response_model=list[MonthlyBreakdownResponse])
def read_monthly_breakdown(
    start_date: datetime.date | None = Query(
        default=None, description="Start date (inclusive)"
    ),
    end_date: datetime.date | None = Query(
        default=None, description="End date (inclusive)"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    include_pending: bool = Query(
        default=True,
        description="Include pending transactions in totals",
    ),
    db: Session = Depends(get_db),
):
    """Retrieve month-over-month income vs. expense series per currency."""
    try:
        return get_monthly_breakdown(
            db,
            start_date=start_date,
            end_date=end_date,
            currency=currency,
            include_pending=include_pending,
        )
    except AnalyticsValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/budget-status", response_model=BudgetStatusResponse)
def read_budget_status(
    month: str | None = Query(
        default=None, description="Target month in YYYY-MM format"
    ),
    currency: Currency = Query(
        default=Currency.USD, description="Currency to evaluate"
    ),
    include_pending: bool = Query(
        default=True,
        description="Include pending expenses in actual spend",
    ),
    db: Session = Depends(get_db),
):
    """Retrieve monthly budget utilization and alert thresholds per category."""
    try:
        return get_budget_status(
            db,
            month=month,
            currency=currency,
            include_pending=include_pending,
        )
    except AnalyticsValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/pacing", response_model=list[PacingResponse])
def read_spend_pacing(
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date (defaults to today)"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    include_pending: bool = Query(
        default=True,
        description="Include pending expenses in pacing",
    ),
    db: Session = Depends(get_db),
):
    """Retrieve current-month vs. prior-month cumulative spend pacing."""
    return get_spend_pacing(
        db,
        as_of_date=as_of_date,
        currency=currency,
        include_pending=include_pending,
    )
