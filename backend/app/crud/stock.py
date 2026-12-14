import datetime
from decimal import Decimal
from sqlmodel import Session, col, desc, select

from app.core.market import get_market_local_now
from models import Stock, StockPrice
from shared.schemas.price import StockChangeResponse
from shared.schemas.stock import StockResponse


class AmbiguousSymbolError(ValueError):
    """Raised when a local ticker matches multiple stocks across countries."""

    def __init__(self, symbol: str, yf_tickers: list[str]) -> None:
        self.symbol = symbol
        self.yf_tickers = yf_tickers
        matches = ", ".join(yf_tickers)
        super().__init__(
            f"Symbol '{symbol}' is ambiguous across markets ({matches}); "
            "please specify the exact yf_ticker"
        )


def get_stock_by_symbol(session: Session, symbol: str) -> Stock | None:
    """Look up a stock deterministically by exact yf_ticker first, then unique local ticker."""
    target = symbol.strip().upper()
    exact_match = session.exec(select(Stock).where(Stock.yf_ticker == target)).first()
    if exact_match is not None:
        return exact_match

    matches = list(session.exec(select(Stock).where(Stock.ticker == target)).all())
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise AmbiguousSymbolError(target, [s.yf_ticker for s in matches])
    return None


def get_latest_price_date(session: Session, stock_id: int) -> datetime.date | None:
    """Get the latest price date of the stock from the database."""
    latest = session.exec(
        select(StockPrice)
        .where(StockPrice.stock_id == stock_id)
        .order_by(desc(StockPrice.date))
    ).first()
    return latest.date if latest else None


def get_close_price_on_date(
    session: Session, stock_id: int, date: datetime.date
) -> float | None:
    """Get the stock's adjusted closing price on or before a specific date."""
    record = session.exec(
        select(StockPrice)
        .where(StockPrice.stock_id == stock_id)
        .where(StockPrice.date <= date)
        .order_by(desc(StockPrice.date))
    ).first()
    return float(record.adj_close) if record else None


def _pct_change(current: float | None, previous: float | None) -> float | None:
    """Calculate percentage change, returning None if data is missing or zero."""
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / previous * 100


def _find_adj_close_on_or_before(
    series_desc: list[tuple[datetime.date, Decimal]], target_date: datetime.date
) -> Decimal | None:
    """Return the most recent adj_close on or before target_date from a descending series."""
    for price_date, adj_close in series_desc:
        if price_date <= target_date:
            return adj_close
    return None


def _compute_changes_from_series(
    stock: Stock, series_desc: list[tuple[datetime.date, Decimal]]
) -> tuple[Decimal | None, StockChangeResponse]:
    """Compute effective latest price and period percentage changes from price history."""
    effective_latest = (
        stock.latest_price
        if stock.latest_price is not None
        else (series_desc[0][1] if series_desc else None)
    )
    price_current = float(effective_latest) if effective_latest is not None else None

    today = get_market_local_now(stock.country, stock.exchange).date()

    def _get_price(days_ago: int) -> float | None:
        val = _find_adj_close_on_or_before(
            series_desc, today - datetime.timedelta(days=days_ago)
        )
        return float(val) if val is not None else None

    changes = StockChangeResponse(
        week=_pct_change(price_current, _get_price(7)),
        month=_pct_change(price_current, _get_price(30)),
        quarter=_pct_change(price_current, _get_price(90)),
        year=_pct_change(price_current, _get_price(365)),
    )
    return effective_latest, changes


def build_stock_response(
    stock: Stock,
    latest_price: Decimal | None,
    changes: StockChangeResponse,
    sync_warning: str | None = None,
) -> StockResponse:
    """Map a Stock ORM entity and computed metrics into a StockResponse schema."""
    assert stock.id is not None
    return StockResponse(
        id=stock.id,
        ticker=stock.ticker,
        name=stock.name,
        yf_ticker=stock.yf_ticker,
        country=stock.country,
        exchange=stock.exchange,
        currency=stock.currency,
        sector=stock.sector,
        industry=stock.industry,
        is_active=stock.is_active,
        created_at=stock.created_at,
        latest_price=latest_price,
        latest_price_update_at=stock.latest_price_update_at,
        change=changes,
        earning=None,
        sync_warning=sync_warning,
    )


def get_stock_response(
    session: Session, stock: Stock, sync_warning: str | None = None
) -> StockResponse:
    """Build a single StockResponse using one ordered price-history query."""
    assert stock.id is not None
    series_desc = list(
        session.exec(
            select(col(StockPrice.date), col(StockPrice.adj_close))
            .where(StockPrice.stock_id == stock.id)
            .order_by(desc(col(StockPrice.date)))
        ).all()
    )
    effective_latest, changes = _compute_changes_from_series(stock, series_desc)
    return build_stock_response(
        stock, effective_latest, changes, sync_warning=sync_warning
    )


def calculate_stock_changes(
    session: Session, stock: Stock
) -> tuple[float | None, StockChangeResponse]:
    """Calculate the stock price changes over different time periods using local database records."""
    assert stock.id is not None
    series_desc = list(
        session.exec(
            select(col(StockPrice.date), col(StockPrice.adj_close))
            .where(StockPrice.stock_id == stock.id)
            .order_by(desc(col(StockPrice.date)))
        ).all()
    )
    effective_latest, changes = _compute_changes_from_series(stock, series_desc)
    price_current = float(effective_latest) if effective_latest is not None else None
    return price_current, changes


def get_all_stocks(session: Session) -> list[StockResponse]:
    """Retrieve all stocks from DB with latest price and performance changes in 2 queries."""
    stocks = list(session.exec(select(Stock)).all())
    if not stocks:
        return []

    stock_ids = [s.id for s in stocks if s.id is not None]
    price_rows = session.exec(
        select(
            col(StockPrice.stock_id),
            col(StockPrice.date),
            col(StockPrice.adj_close),
        )
        .where(col(StockPrice.stock_id).in_(stock_ids))
        .order_by(col(StockPrice.stock_id), desc(col(StockPrice.date)))
    ).all()

    prices_by_stock: dict[int, list[tuple[datetime.date, Decimal]]] = {}
    for stock_id, price_date, adj_close in price_rows:
        prices_by_stock.setdefault(stock_id, []).append((price_date, adj_close))

    results: list[StockResponse] = []
    for stock in stocks:
        assert stock.id is not None
        series_desc = prices_by_stock.get(stock.id, [])
        effective_latest, changes = _compute_changes_from_series(stock, series_desc)
        results.append(build_stock_response(stock, effective_latest, changes))

    return results
