import datetime
from decimal import Decimal
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd
from sqlmodel import select

from app.services.stock_sync import (
    _extract_ticker_df,
    _save_ticker_history,
    sync_all_active_stocks,
    sync_stock_data,
)
from models import Stock, StockDividend, StockPrice
from tests.helpers import test_session


def _make_fixed_datetime(utc_dt: datetime.datetime) -> type[datetime.datetime]:
    class _FakeDateTime(datetime.datetime):
        @classmethod
        def now(cls, tz: datetime.tzinfo | None = None) -> datetime.datetime:
            return utc_dt.astimezone(tz) if tz else utc_dt

    return _FakeDateTime


class TestStockSync(unittest.TestCase):
    def test_save_ticker_history_is_idempotent(self) -> None:
        """Repeated or overlapping bars must not raise IntegrityError."""
        with test_session() as session:
            stock = Stock(
                ticker="AAPL",
                name="Apple Inc.",
                yf_ticker="AAPL",
                country="USA",
                currency="USD",
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)

            df_initial = pd.DataFrame(
                {
                    "Open": [100.0, 102.0],
                    "High": [105.0, 106.0],
                    "Low": [99.0, 101.0],
                    "Close": [104.0, 105.0],
                    "Adj Close": [104.0, 105.0],
                    "Volume": [1000, 1200],
                    "Dividends": [0.5, 0.0],
                },
                index=pd.to_datetime(["2026-12-01", "2026-12-02"]),
            )

            self.assertEqual(
                _save_ticker_history(session, stock, df_initial), (2, 1, True)
            )
            session.commit()

            # Exact duplicate re-run
            self.assertEqual(
                _save_ticker_history(session, stock, df_initial), (0, 0, True)
            )
            session.commit()

            # Overlapping + new bar
            df_overlap = pd.DataFrame(
                {
                    "Open": [102.0, 106.0],
                    "High": [106.0, 108.0],
                    "Low": [101.0, 104.0],
                    "Close": [105.0, 107.0],
                    "Adj Close": [105.0, 107.0],
                    "Volume": [1200, 1500],
                    "Dividends": [0.0, 0.0],
                },
                index=pd.to_datetime(["2026-12-02", "2026-12-03"]),
            )
            self.assertEqual(
                _save_ticker_history(session, stock, df_overlap), (1, 0, True)
            )
            session.commit()

            self.assertEqual(len(session.exec(select(StockPrice)).all()), 3)
            self.assertEqual(len(session.exec(select(StockDividend)).all()), 1)

    def test_save_ticker_history_sanitizes_nan_values(self) -> None:
        """NaN OHLC bars are skipped while NaN Volume/AdjClose/Dividends fall back."""
        with test_session() as session:
            stock = Stock(
                ticker="AAPL",
                name="Apple Inc.",
                yf_ticker="AAPL",
                country="USA",
                currency="USD",
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)

            df_nan = pd.DataFrame(
                {
                    "Open": [100.0, float("nan")],
                    "High": [105.0, 111.0],
                    "Low": [99.0, 108.0],
                    "Close": [104.0, 110.0],
                    "Adj Close": [float("nan"), 110.0],
                    "Volume": [float("nan"), 500.0],
                    "Dividends": [float("nan"), 0.0],
                },
                index=pd.to_datetime(["2026-12-01", "2026-12-02"]),
            )

            res = _save_ticker_history(session, stock, df_nan)
            session.commit()
            session.refresh(stock)

            self.assertEqual(res, (1, 0, True))
            self.assertEqual(stock.latest_price, Decimal("110.00"))

            prices = session.exec(select(StockPrice)).all()
            self.assertEqual(len(prices), 1)
            self.assertEqual(prices[0].adj_close, Decimal("104.00"))
            self.assertEqual(prices[0].volume, 0)

    def test_extract_ticker_df_handles_multiindex_and_missing_tickers(self) -> None:
        """Missing tickers in MultiIndex downloads return an empty DataFrame."""
        idx = pd.to_datetime(["2026-12-01", "2026-12-02"])
        self.assertTrue(_extract_ticker_df(pd.DataFrame(), "AAPL").empty)

        flat_df = pd.DataFrame({"Close": [100.0, 101.0]}, index=idx)
        self.assertEqual(list(_extract_ticker_df(flat_df, "AAPL").columns), ["Close"])

        cols_l0 = pd.MultiIndex.from_product([["AAPL", "MSFT"], ["Open", "Close"]])
        mi_l0 = pd.DataFrame(
            [[1.0, 2.0, 3.0, 4.0], [1.1, 2.1, 3.1, 4.1]], index=idx, columns=cols_l0
        )
        self.assertEqual(
            list(_extract_ticker_df(mi_l0, "AAPL").columns), ["Open", "Close"]
        )
        self.assertTrue(_extract_ticker_df(mi_l0, "MISSING").empty)

        cols_l1 = pd.MultiIndex.from_product([["Open", "Close"], ["AAPL", "MSFT"]])
        mi_l1 = pd.DataFrame(
            [[1.0, 3.0, 2.0, 4.0], [1.1, 3.1, 2.1, 4.1]], index=idx, columns=cols_l1
        )
        self.assertEqual(
            list(_extract_ticker_df(mi_l1, "MSFT").columns), ["Open", "Close"]
        )
        self.assertTrue(_extract_ticker_df(mi_l1, "MISSING").empty)

    def test_sync_all_active_stocks_uses_market_local_end_date(self) -> None:
        """Batch sync end_date uses the batch market local date, not host date."""
        with test_session() as session:
            s_th1 = Stock(
                ticker="PTT",
                name="PTT",
                yf_ticker="PTT.BK",
                country="THAILAND",
                exchange="SET",
                currency="THB",
                latest_price=Decimal("32.00"),
            )
            s_th2 = Stock(
                ticker="UTP",
                name="UTP",
                yf_ticker="UTP.BK",
                country="THAILAND",
                exchange="SET",
                currency="THB",
                latest_price=Decimal("9.00"),
            )
            session.add_all([s_th1, s_th2])
            session.commit()
            session.refresh(s_th1)
            session.refresh(s_th2)
            assert s_th1.id is not None and s_th2.id is not None

            for stock_id, price in (
                (s_th1.id, Decimal("32.00")),
                (s_th2.id, Decimal("9.00")),
            ):
                session.add(
                    StockPrice(
                        stock_id=stock_id,
                        date=datetime.date(2026, 12, 9),
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                        adj_close=price,
                        volume=100,
                    )
                )
            session.commit()

            # 2026-12-10 03:30 UTC -> Dec 9 22:30 EST in US, Dec 10 10:30 ICT in Bangkok
            fake_dt = _make_fixed_datetime(
                datetime.datetime(2026, 12, 10, 3, 30, tzinfo=datetime.timezone.utc)
            )
            captured: dict[str, object] = {}

            def _fake_download(**kwargs: object) -> pd.DataFrame:
                captured.update(kwargs)
                return pd.DataFrame()

            with (
                patch("app.core.market.datetime.datetime", fake_dt),
                patch(
                    "app.services.stock_sync.yf.download", side_effect=_fake_download
                ),
            ):
                summary = sync_all_active_stocks(session)

            self.assertEqual(captured["start"], datetime.date(2026, 12, 10))
            self.assertEqual(captured["end"], datetime.date(2026, 12, 11))
            self.assertEqual(summary.updated_count, 0)
            self.assertEqual(summary.skipped_count, 2)

    def test_sync_empty_response_skipped_and_live_quote_updated(self) -> None:
        """Empty yfinance data reports skipped even when latest_price exists."""
        with test_session() as session:
            stock = Stock(
                ticker="AAPL",
                name="Apple Inc.",
                yf_ticker="AAPL",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
                latest_price=Decimal("100.00"),
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)
            assert stock.id is not None

            session.add(
                StockPrice(
                    stock_id=stock.id,
                    date=datetime.date(2026, 12, 9),
                    open=Decimal("100.00"),
                    high=Decimal("100.00"),
                    low=Decimal("100.00"),
                    close=Decimal("100.00"),
                    adj_close=Decimal("100.00"),
                    volume=100,
                )
            )
            session.commit()

            # 2026-12-10 15:00 UTC -> 10:00 EST (US market open)
            fake_dt = _make_fixed_datetime(
                datetime.datetime(2026, 12, 10, 15, 0, tzinfo=datetime.timezone.utc)
            )
            mock_ticker = MagicMock()
            mock_ticker.history.return_value = pd.DataFrame()

            with (
                patch("app.core.market.datetime.datetime", fake_dt),
                patch("app.services.stock_sync.yf.Ticker", return_value=mock_ticker),
            ):
                res_empty = sync_stock_data(session, stock)
                self.assertEqual(res_empty.status, "skipped")
                self.assertEqual(
                    res_empty.reason, "No market data returned from yfinance"
                )

                mock_ticker.history.return_value = pd.DataFrame(
                    {
                        "Open": [101.0],
                        "High": [102.0],
                        "Low": [100.5],
                        "Close": [101.5],
                        "Adj Close": [101.5],
                        "Volume": [500],
                    },
                    index=pd.to_datetime(["2026-12-10"]),
                )
                res_live = sync_stock_data(session, stock)
                self.assertEqual(res_live.status, "updated")
                self.assertEqual(res_live.new_price_records, 0)
                self.assertEqual(stock.latest_price, Decimal("101.50"))

    def test_sync_all_active_stocks_isolates_per_ticker_errors(self) -> None:
        """A failure on one ticker rolls back only its savepoint, not the batch."""
        with test_session() as session:
            s_ok = Stock(
                ticker="AAPL",
                name="Apple Inc.",
                yf_ticker="AAPL",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
            )
            s_fail = Stock(
                ticker="FAIL",
                name="Fail Corp",
                yf_ticker="FAIL",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
            )
            session.add_all([s_ok, s_fail])
            session.commit()
            session.refresh(s_ok)
            session.refresh(s_fail)
            assert s_ok.id is not None and s_fail.id is not None

            idx = pd.to_datetime(["2026-12-09"])
            cols = pd.MultiIndex.from_product(
                [
                    ["AAPL", "FAIL"],
                    ["Open", "High", "Low", "Close", "Adj Close", "Volume"],
                ]
            )
            batch_df = pd.DataFrame(
                [[100.0, 102.0, 99.0, 101.0, 101.0, 1000.0] * 2],
                index=idx,
                columns=cols,
            )

            real_save = _save_ticker_history

            def _save_with_failure(
                sess: object, st: Stock, hist: pd.DataFrame
            ) -> tuple[int, int, bool]:
                if st.yf_ticker == "FAIL":
                    assert st.id is not None
                    session.add(
                        StockPrice(
                            stock_id=st.id,
                            date=datetime.date(2026, 12, 9),
                            open=Decimal("10.00"),
                            high=Decimal("10.00"),
                            low=Decimal("10.00"),
                            close=Decimal("10.00"),
                            adj_close=Decimal("10.00"),
                            volume=10,
                        )
                    )
                    raise RuntimeError("boom")
                return real_save(session, st, hist)

            fake_dt = _make_fixed_datetime(
                datetime.datetime(2026, 12, 10, 15, 0, tzinfo=datetime.timezone.utc)
            )
            with (
                patch("app.core.market.datetime.datetime", fake_dt),
                patch("app.services.stock_sync.yf.download", return_value=batch_df),
                patch(
                    "app.services.stock_sync._save_ticker_history",
                    side_effect=_save_with_failure,
                ),
            ):
                summary = sync_all_active_stocks(session)

            self.assertEqual(summary.updated_count, 1)
            self.assertEqual(summary.error_count, 1)

            by_ticker = {r.yf_ticker: r for r in summary.results}
            self.assertEqual(by_ticker["AAPL"].status, "updated")
            self.assertEqual(by_ticker["FAIL"].status, "error")
            self.assertIn("boom", by_ticker["FAIL"].reason or "")

            aapl_prices = session.exec(
                select(StockPrice).where(StockPrice.stock_id == s_ok.id)
            ).all()
            fail_prices = session.exec(
                select(StockPrice).where(StockPrice.stock_id == s_fail.id)
            ).all()
            self.assertEqual(len(aapl_prices), 1)
            self.assertEqual(len(fail_prices), 0)
