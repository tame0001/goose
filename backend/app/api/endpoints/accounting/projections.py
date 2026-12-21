import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.core.database import get_db
from app.services.accounting_projections import (
    ProjectionAccountNotFoundError,
    ProjectionValidationError,
    get_liquidity_summary,
    project_credit_card_bills,
    simulate_account_cash_flow,
)
from shared.enums import Currency
from shared.schemas.accounting import (
    CashFlowForecastResponse,
    CreditCardBillProjection,
    LiquiditySummaryResponse,
)

router = APIRouter()


@router.get("/credit-card-bills", response_model=list[CreditCardBillProjection])
def read_credit_card_bills(
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date for cycle resolution"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    include_discretionary_estimate: bool = Query(
        default=False,
        description="Include 30-day non-recurring discretionary run-rate in open cycle",
    ),
    db: Session = Depends(get_db),
):
    """Project closed unpaid and open-cycle credit card payments."""
    return project_credit_card_bills(
        db,
        as_of_date=as_of_date,
        currency=currency,
        include_discretionary_estimate=include_discretionary_estimate,
    )


@router.get("/cash-flow", response_model=CashFlowForecastResponse)
def read_cash_flow_forecast(
    account_id: int = Query(..., description="Depository/asset account ID to simulate"),
    days: int = Query(
        default=60, ge=1, le=180, description="Forecast horizon in days (1-180)"
    ),
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference start date for simulation"
    ),
    include_discretionary_cc: bool = Query(
        default=False,
        description="Include discretionary estimate in projected credit card bills",
    ),
    db: Session = Depends(get_db),
):
    """Simulate daily checking/depository cash flow with recurring rules and CC bills."""
    try:
        return simulate_account_cash_flow(
            db,
            account_id,
            days=days,
            as_of_date=as_of_date,
            include_discretionary_cc=include_discretionary_cc,
        )
    except ProjectionAccountNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ProjectionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/liquidity-summary", response_model=LiquiditySummaryResponse)
def read_liquidity_summary(
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date for 30-day liquidity summary"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    include_discretionary_cc: bool = Query(
        default=False,
        description="Include discretionary estimate in projected credit card bills",
    ),
    db: Session = Depends(get_db),
):
    """Return per-currency liquid cash, credit card debt, and 30-day risk summary."""
    return get_liquidity_summary(
        db,
        as_of_date=as_of_date,
        currency=currency,
        include_discretionary_cc=include_discretionary_cc,
    )
