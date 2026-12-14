import datetime
from decimal import Decimal
import unittest
from unittest.mock import patch

from sqlalchemy import event

from app.crud.stock import (
    AmbiguousSymbolError,
    calculate_stock_changes,
    get_all_stocks,
    get_close_price_on_date,
    get_stock_by_symbol,
)
from models import Stock, StockPrice
from tests.helpers import test_session


class TestStockCrud(unittest.TestCase):
    def test_calculate_stock_changes_uses_adj_close_and_market_local_date(self) -> None:
        """Return calculations use adj_close (split-safe) and market local date."""
        with test_session() as session:
            stock = Stock(
                ticker="NVDA",
                name="NVIDIA",
                yf_ticker="NVDA",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
                latest_price=Decimal("110.00"),
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)
            assert stock.id is not None

            # Pre-split bar 7 days ago: raw close 1000.00, split-adjusted adj_close 100.00
            session.add(
                StockPrice(
                    stock_id=stock.id,
                    date=datetime.date(2026, 12, 3),
                    open=Decimal("990.00"),
                    high=Decimal("1010.00"),
                    low=Decimal("985.00"),
                    close=Decimal("1000.00"),
                    adj_close=Decimal("100.00"),
                    volume=1000,
                )
            )
            session.add(
                StockPrice(
                    stock_id=stock.id,
                    date=datetime.date(2026, 12, 10),
                    open=Decimal("108.00"),
                    high=Decimal("111.00"),
                    low=Decimal("107.00"),
                    close=Decimal("110.00"),
                    adj_close=Decimal("110.00"),
                    volume=10000,
                )
            )
            session.commit()

            class _FakeDateTime(datetime.datetime):
                @classmethod
                def now(cls, tz: datetime.tzinfo | None = None) -> datetime.datetime:
                    fixed = datetime.datetime(
                        2026, 12, 10, 18, 0, tzinfo=datetime.timezone.utc
                    )
                    return fixed.astimezone(tz) if tz else fixed

            with patch("app.core.market.datetime.datetime", _FakeDateTime):
                hist_price = get_close_price_on_date(
                    session, stock.id, datetime.date(2026, 12, 3)
                )
                assert hist_price is not None
                self.assertAlmostEqual(hist_price, 100.0)

                _, changes_live = calculate_stock_changes(session, stock)
                assert changes_live.week is not None
                self.assertAlmostEqual(changes_live.week, 10.0)

                stock.latest_price = None
                price_fallback, changes_fallback = calculate_stock_changes(
                    session, stock
                )
                assert price_fallback is not None and changes_fallback.week is not None
                self.assertAlmostEqual(price_fallback, 110.0)
                self.assertAlmostEqual(changes_fallback.week, 10.0)

    def test_get_stock_by_symbol_prefers_yf_ticker_and_flags_ambiguity(self) -> None:
        """Exact yf_ticker matches first; ambiguous locals raise AmbiguousSymbolError."""
        with test_session() as session:
            session.add(
                Stock(
                    ticker="A",
                    name="Areeya Property",
                    yf_ticker="A.BK",
                    country="THAILAND",
                    currency="THB",
                )
            )
            session.add(
                Stock(
                    ticker="A",
                    name="Agilent Technologies",
                    yf_ticker="A",
                    country="USA",
                    currency="USD",
                )
            )
            session.add(
                Stock(
                    ticker="XYZ",
                    name="XYZ Thai",
                    yf_ticker="XYZ.BK",
                    country="THAILAND",
                    currency="THB",
                )
            )
            session.add(
                Stock(
                    ticker="XYZ",
                    name="XYZ UK",
                    yf_ticker="XYZ.L",
                    country="UK",
                    currency="GBP",
                )
            )
            session.commit()

            exact_a = get_stock_by_symbol(session, "a")
            assert exact_a is not None
            self.assertEqual(exact_a.yf_ticker, "A")

            exact_abk = get_stock_by_symbol(session, "a.bk")
            assert exact_abk is not None
            self.assertEqual(exact_abk.yf_ticker, "A.BK")

            with self.assertRaises(AmbiguousSymbolError) as ctx:
                get_stock_by_symbol(session, "xyz")
            self.assertEqual(ctx.exception.yf_tickers, ["XYZ.BK", "XYZ.L"])

    def test_get_all_stocks_avoids_n_plus_1_and_uses_price_fallback(self) -> None:
        """get_all_stocks runs 2 queries total and populates fallback latest_price."""
        with test_session() as session:
            stocks = [
                Stock(
                    ticker=f"T{i}",
                    name=f"Ticker {i}",
                    yf_ticker=f"T{i}",
                    country="USA",
                    exchange="NASDAQ",
                    currency="USD",
                    latest_price=None if i == 0 else Decimal(f"{100 + i}.00"),
                )
                for i in range(5)
            ]
            session.add_all(stocks)
            session.commit()
            for s in stocks:
                session.refresh(s)
                assert s.id is not None
                session.add(
                    StockPrice(
                        stock_id=s.id,
                        date=datetime.date(2026, 12, 3),
                        open=Decimal("90.00"),
                        high=Decimal("90.00"),
                        low=Decimal("90.00"),
                        close=Decimal("90.00"),
                        adj_close=Decimal("90.00"),
                        volume=100,
                    )
                )
                session.add(
                    StockPrice(
                        stock_id=s.id,
                        date=datetime.date(2026, 12, 10),
                        open=Decimal("99.00"),
                        high=Decimal("99.00"),
                        low=Decimal("99.00"),
                        close=Decimal("99.00"),
                        adj_close=Decimal("99.00"),
                        volume=100,
                    )
                )
            session.commit()

            class _FakeDateTime(datetime.datetime):
                @classmethod
                def now(cls, tz: datetime.tzinfo | None = None) -> datetime.datetime:
                    fixed = datetime.datetime(
                        2026, 12, 10, 18, 0, tzinfo=datetime.timezone.utc
                    )
                    return fixed.astimezone(tz) if tz else fixed

            query_count = 0

            def _count_queries(*_args: object) -> None:
                nonlocal query_count
                query_count += 1

            bind = session.get_bind()
            event.listen(bind, "before_cursor_execute", _count_queries)
            try:
                with patch("app.core.market.datetime.datetime", _FakeDateTime):
                    results = get_all_stocks(session)
            finally:
                event.remove(bind, "before_cursor_execute", _count_queries)

            self.assertEqual(query_count, 2)
            self.assertEqual(len(results), 5)
            by_ticker = {r.yf_ticker: r for r in results}
            self.assertEqual(by_ticker["T0"].latest_price, Decimal("99.00"))
            assert (
                by_ticker["T0"].change is not None
                and by_ticker["T0"].change.week is not None
            )
            self.assertAlmostEqual(by_ticker["T0"].change.week, 10.0)
