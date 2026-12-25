import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.core.database import get_db
from app.services.accounting_projections import (
    ProjectionAccountNotFoundError,
    ProjectionValidationError,
    get_liquid_cash_trend,
    get_liquidity_summary,
    project_credit_card_bills,
    simulate_account_cash_flow,
)
from shared.enums import Currency
from shared.schemas.accounting import (
    CashFlowForecastResponse,
    CreditCardBillProjection,
    LiquidCashTrendResponse,
    LiquiditySummaryResponse,
)

router = APIRouter()


@router.get("/credit-card-bills", response_model=list[CreditCardBillProjection])
def read_credit_card_bills(
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date for cycle resolution"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    db: Session = Depends(get_db),
):
    """Project closed unpaid and open-cycle credit card payments."""
    return project_credit_card_bills(
        db,
        as_of_date=as_of_date,
        currency=currency,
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
    db: Session = Depends(get_db),
):
    """Simulate daily checking/depository cash flow with recurring rules and CC bills."""
    try:
        return simulate_account_cash_flow(
            db,
            account_id,
            days=days,
            as_of_date=as_of_date,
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
    db: Session = Depends(get_db),
):
    """Return per-currency liquid cash, credit card debt, and 30-day risk summary."""
    return get_liquidity_summary(
        db,
        as_of_date=as_of_date,
        currency=currency,
    )


@router.get("/liquid-cash-trend", response_model=LiquidCashTrendResponse)
def read_liquid_cash_trend(
    currency: Currency = Query(default=Currency.USD, description="Currency to analyze"),
    past_days: int = Query(
        default=30, ge=0, le=180, description="Historical lookback days (0-180)"
    ),
    future_days: int = Query(
        default=30, ge=1, le=180, description="Forward projection days (1-180)"
    ),
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date dividing actuals and projection"
    ),
    db: Session = Depends(get_db),
):
    """Return combined historical and projected aggregate liquid cash trajectory."""
    return get_liquid_cash_trend(
        db,
        currency=currency,
        past_days=past_days,
        future_days=future_days,
        as_of_date=as_of_date,
    )
