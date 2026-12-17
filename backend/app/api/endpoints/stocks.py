import datetime
import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.database import get_db
from app.core.market import resolve_market_currency
from app.crud.stock import (
    AmbiguousSymbolError,
    create_stock,
    get_all_stocks,
    get_stock_by_symbol,
    get_stock_by_ticker_and_country,
    get_stock_by_yf_ticker,
    get_stock_dividends,
    get_stock_prices,
    get_stock_response,
)
from app.services.stock_sync import sync_all_active_stocks, sync_stock_data
from models import Stock
from shared.schemas import (
    StockCreateRequest,
    StockDividendResponse,
    StockPriceResponse,
    StockResponse,
    StockSyncSummary,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_stock_or_404(db: Session, symbol: str) -> Stock:
    try:
        stock = get_stock_by_symbol(db, symbol)
    except AmbiguousSymbolError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not stock:
        raise HTTPException(status_code=404, detail=f"Stock {symbol} not found")
    return stock


def _require_stock_id(stock: Stock) -> int:
    if stock.id is None:
        raise HTTPException(
            status_code=500,
            detail=f"Stock '{stock.yf_ticker}' is missing a persisted ID",
        )
    return stock.id


@router.get("", response_model=list[StockResponse])
def read_stocks(db: Session = Depends(get_db)):
    """Retrieve all stocks with latest cached price and performance changes."""
    return get_all_stocks(db)


@router.post("/sync", response_model=StockSyncSummary)
def sync_stocks(
    yf_ticker: str | None = Query(
        default=None, description="Optional yf_ticker to sync a single stock"
    ),
    db: Session = Depends(get_db),
):
    """Sync daily stock OHLCV prices and dividends incrementally.

    If yf_ticker is provided, syncs only that stock.
    Otherwise, checks and syncs all active stocks in the database.
    """
    if yf_ticker:
        stock = _get_stock_or_404(db, yf_ticker)

        result = sync_stock_data(db, stock)
        return StockSyncSummary(
            message=f"Sync completed for {stock.yf_ticker}: {result.status}",
            total_checked=1,
            updated_count=1 if result.status == "updated" else 0,
            skipped_count=1 if result.status == "skipped" else 0,
            error_count=1 if result.status == "error" else 0,
            results=[result],
        )

    return sync_all_active_stocks(db)


@router.get("/{yf_ticker}", response_model=StockResponse)
def read_stock(yf_ticker: str, db: Session = Depends(get_db)):
    """Retrieve a single stock by yf_ticker (or local ticker)."""
    stock = _get_stock_or_404(db, yf_ticker)
    return get_stock_response(db, stock)


@router.get("/{yf_ticker}/prices", response_model=list[StockPriceResponse])
def read_stock_prices(
    yf_ticker: str,
    start_date: datetime.date | None = Query(
        default=None, description="Start date (inclusive)"
    ),
    end_date: datetime.date | None = Query(
        default=None, description="End date (inclusive)"
    ),
    db: Session = Depends(get_db),
):
    """Retrieve daily historical prices for a stock."""
    stock = _get_stock_or_404(db, yf_ticker)
    stock_id = _require_stock_id(stock)
    return get_stock_prices(db, stock_id, start_date=start_date, end_date=end_date)


@router.get("/{yf_ticker}/dividends", response_model=list[StockDividendResponse])
def read_stock_dividends(yf_ticker: str, db: Session = Depends(get_db)):
    """Retrieve dividend distribution events for a stock."""
    stock = _get_stock_or_404(db, yf_ticker)
    stock_id = _require_stock_id(stock)
    return get_stock_dividends(db, stock_id)


@router.post("", response_model=StockResponse, status_code=201)
def add_stock(stock_in: StockCreateRequest, db: Session = Depends(get_db)):
    """Add a new stock to the database and backfill 1 year of daily historical data."""
    clean_ticker = stock_in.ticker.strip().upper()
    clean_yf_ticker = stock_in.yf_ticker.strip().upper()
    clean_country = stock_in.country.strip().upper()
    clean_exchange = stock_in.exchange.strip().upper() if stock_in.exchange else None

    try:
        resolved_currency = resolve_market_currency(
            country=clean_country,
            exchange=clean_exchange,
            yf_ticker=clean_yf_ticker,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Prevent duplicate yf_ticker
    if get_stock_by_yf_ticker(db, clean_yf_ticker):
        raise HTTPException(
            status_code=400,
            detail=f"Stock with Yahoo Finance ticker '{clean_yf_ticker}' already exists",
        )

    # Prevent duplicate (ticker, country)
    if get_stock_by_ticker_and_country(db, clean_ticker, clean_country):
        raise HTTPException(
            status_code=400,
            detail=f"Stock with ticker '{clean_ticker}' already exists in country '{clean_country}'",
        )

    stock = Stock(
        ticker=clean_ticker,
        name=stock_in.name.strip(),
        yf_ticker=clean_yf_ticker,
        country=clean_country,
        exchange=clean_exchange,
        currency=resolved_currency,
        sector=stock_in.sector,
        industry=stock_in.industry,
        is_active=stock_in.is_active,
    )
    try:
        stock = create_stock(db, stock)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=(
                f"Stock '{clean_yf_ticker}' "
                f"({clean_ticker} / {clean_country}) already exists"
            ),
        ) from exc

    # Automatically backfill 1 year of historical OHLCV prices and dividends
    sync_result = sync_stock_data(db, stock, force_full_year=True)
    db.refresh(stock)

    sync_warning: str | None = None
    if sync_result.status != "updated":
        sync_warning = (
            sync_result.reason
            or f"Initial history sync finished with status '{sync_result.status}'"
        )
        logger.warning(
            "Initial sync for %s did not update data (%s): %s",
            stock.yf_ticker,
            sync_result.status,
            sync_warning,
        )

    return get_stock_response(db, stock, sync_warning=sync_warning)
