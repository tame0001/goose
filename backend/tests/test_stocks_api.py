import datetime
from decimal import Decimal
import unittest
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from models import Stock, StockDividend, StockPrice
from shared.schemas.sync import StockSyncResult
from tests.helpers import test_client, test_session


class TestStocksApi(unittest.TestCase):
    def test_list_stocks_no_redirect_and_decimal_as_string(self) -> None:
        """GET /api/v1/stocks returns 200 directly with Decimal serialized as str."""
        with test_session() as session:
            session.add(
                Stock(
                    ticker="AAPL",
                    name="Apple Inc.",
                    yf_ticker="AAPL",
                    country="USA",
                    currency="USD",
                    latest_price=Decimal("123.45"),
                )
            )
            session.commit()

            with test_client(session) as client:
                resp = client.get("/api/v1/stocks", follow_redirects=False)
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(len(body), 1)
                self.assertEqual(body[0]["latest_price"], "123.45")

    def test_create_stock_validation_and_normalization(self) -> None:
        """Blank/long fields return 422 directly; blank optionals coerce to None."""
        with test_session() as session, test_client(session) as client:
            r_blank = client.post(
                "/api/v1/stocks",
                json={"ticker": "   ", "name": "Test", "yf_ticker": "TST"},
                follow_redirects=False,
            )
            self.assertEqual(r_blank.status_code, 422)

            r_long = client.post(
                "/api/v1/stocks",
                json={"ticker": "TOOLONGTICKER", "name": "Test", "yf_ticker": "TST"},
                follow_redirects=False,
            )
            self.assertEqual(r_long.status_code, 422)

            with patch(
                "app.api.endpoints.stocks.sync_stock_data",
                return_value=StockSyncResult(
                    yf_ticker="MSFT", status="updated", new_price_records=5
                ),
            ):
                r_ok = client.post(
                    "/api/v1/stocks",
                    json={
                        "ticker": " msft ",
                        "name": " Microsoft ",
                        "yf_ticker": " msft ",
                        "sector": "   ",
                        "industry": "",
                    },
                    follow_redirects=False,
                )
            self.assertEqual(r_ok.status_code, 201)
            data = r_ok.json()
            self.assertEqual(data["ticker"], "MSFT")
            self.assertIsNone(data["sector"])
            self.assertIsNone(data["industry"])
            self.assertIsNone(data["sync_warning"])

    def test_create_stock_surfaces_sync_warning_and_handles_race(self) -> None:
        """Sync failure returns 201 with sync_warning; IntegrityError returns 409."""
        with test_session() as session, test_client(session) as client:
            with patch(
                "app.api.endpoints.stocks.sync_stock_data",
                return_value=StockSyncResult(
                    yf_ticker="BAD", status="error", reason="yfinance error: timeout"
                ),
            ):
                r_warn = client.post(
                    "/api/v1/stocks",
                    json={"ticker": "BAD", "name": "Bad Corp", "yf_ticker": "BAD"},
                )
            self.assertEqual(r_warn.status_code, 201)
            self.assertEqual(r_warn.json()["sync_warning"], "yfinance error: timeout")

            with patch.object(
                Session,
                "commit",
                side_effect=IntegrityError(
                    "insert", {}, Exception("UNIQUE constraint failed")
                ),
            ):
                r_race = client.post(
                    "/api/v1/stocks",
                    json={"ticker": "RACE", "name": "Race Corp", "yf_ticker": "RACE"},
                )
            self.assertEqual(r_race.status_code, 409)

    def test_get_stock_ambiguous_returns_409_and_missing_returns_404(self) -> None:
        """Ambiguous local ticker returns 409; unknown symbol returns 404."""
        with test_session() as session:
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

            with test_client(session) as client:
                r_ambig = client.get("/api/v1/stocks/XYZ")
                self.assertEqual(r_ambig.status_code, 409)
                self.assertIn("XYZ.BK", r_ambig.json()["detail"])
                self.assertIn("XYZ.L", r_ambig.json()["detail"])

                r_missing = client.get("/api/v1/stocks/MISSING")
                self.assertEqual(r_missing.status_code, 404)

    def test_cors_allows_local_frontend_and_blocks_untrusted_origin(self) -> None:
        """Configured local Angular origins receive CORS headers; others do not."""
        with test_session() as session, test_client(session) as client:
            allowed = client.get("/", headers={"Origin": "http://localhost:4200"})
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(
                allowed.headers.get("access-control-allow-origin"),
                "http://localhost:4200",
            )

            blocked = client.get("/", headers={"Origin": "https://evil.example"})
            self.assertEqual(blocked.status_code, 200)
            self.assertNotIn("access-control-allow-origin", blocked.headers)

    def test_get_single_stock_uses_latest_price_fallback(self) -> None:
        """GET /api/v1/stocks/{symbol} returns StockPrice fallback when latest_price is None."""
        with test_session() as session:
            stock = Stock(
                ticker="NVDA",
                name="NVIDIA",
                yf_ticker="NVDA",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
                latest_price=None,
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)
            assert stock.id is not None

            session.add(
                StockPrice(
                    stock_id=stock.id,
                    date=datetime.date(2026, 12, 10),
                    open=Decimal("108.00"),
                    high=Decimal("111.00"),
                    low=Decimal("107.00"),
                    close=Decimal("110.00"),
                    adj_close=Decimal("110.00"),
                    volume=1000,
                )
            )
            session.commit()

            with test_client(session) as client:
                resp = client.get("/api/v1/stocks/NVDA")
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.json()["latest_price"], "110.00")

    def test_create_stock_derives_currency_and_rejects_market_mismatch(self) -> None:
        """POST /api/v1/stocks derives USD/THB by market and rejects mismatches with 422."""
        with test_session() as session, test_client(session) as client:
            with patch(
                "app.api.endpoints.stocks.sync_stock_data",
                side_effect=[
                    StockSyncResult(
                        yf_ticker="PTT.BK", status="updated", new_price_records=5
                    ),
                    StockSyncResult(
                        yf_ticker="ORCL", status="updated", new_price_records=5
                    ),
                ],
            ):
                r_thai = client.post(
                    "/api/v1/stocks",
                    json={
                        "ticker": "PTT",
                        "name": "PTT Public Company Limited",
                        "yf_ticker": "PTT.BK",
                        "country": "THAILAND",
                        "exchange": "SET",
                    },
                )
                r_us = client.post(
                    "/api/v1/stocks",
                    json={
                        "ticker": "ORCL",
                        "name": "Oracle Corporation",
                        "yf_ticker": "ORCL",
                        "country": "USA",
                        "exchange": "NYSE",
                    },
                )

            self.assertEqual(r_thai.status_code, 201)
            self.assertEqual(r_thai.json()["currency"], "THB")
            self.assertEqual(r_us.status_code, 201)
            self.assertEqual(r_us.json()["currency"], "USD")

            bad_payloads = [
                {
                    "ticker": "PTT",
                    "name": "PTT",
                    "yf_ticker": "PTT.BK",
                    "country": "USA",
                    "exchange": "NASDAQ",
                },
                {
                    "ticker": "PTT",
                    "name": "PTT",
                    "yf_ticker": "PTT",
                    "country": "USA",
                    "exchange": "SET",
                },
                {
                    "ticker": "PTT",
                    "name": "PTT",
                    "yf_ticker": "PTT.BK",
                    "country": "THAILAND",
                    "exchange": "NASDAQ",
                },
                {
                    "ticker": "PTT",
                    "name": "PTT",
                    "yf_ticker": "PTT",
                    "country": "THAILAND",
                    "exchange": "SET",
                },
            ]
            for payload in bad_payloads:
                with self.subTest(payload=payload):
                    resp = client.post("/api/v1/stocks", json=payload)
                    self.assertEqual(resp.status_code, 422)

    def test_read_stock_prices_and_dividends_endpoints(self) -> None:
        """Prices and dividends endpoints return descending records with date filters."""
        with test_session() as session:
            stock = Stock(
                ticker="AAPL",
                name="Apple Inc.",
                yf_ticker="AAPL",
                country="USA",
                exchange="NASDAQ",
                currency="USD",
            )
            session.add(stock)
            session.commit()
            session.refresh(stock)
            assert stock.id is not None

            for day, price in [
                (datetime.date(2026, 12, 8), Decimal("100.00")),
                (datetime.date(2026, 12, 9), Decimal("102.00")),
                (datetime.date(2026, 12, 10), Decimal("105.00")),
            ]:
                session.add(
                    StockPrice(
                        stock_id=stock.id,
                        date=day,
                        open=price,
                        high=price,
                        low=price,
                        close=price,
                        adj_close=price,
                        volume=100,
                    )
                )

            session.add(
                StockDividend(
                    stock_id=stock.id,
                    ex_date=datetime.date(2026, 8, 10),
                    amount=Decimal("0.25"),
                )
            )
            session.add(
                StockDividend(
                    stock_id=stock.id,
                    ex_date=datetime.date(2026, 11, 10),
                    amount=Decimal("0.26"),
                )
            )
            session.commit()

            with test_client(session) as client:
                r_prices = client.get(
                    "/api/v1/stocks/AAPL/prices",
                    params={"start_date": "2026-12-09", "end_date": "2026-12-10"},
                )
                self.assertEqual(r_prices.status_code, 200)
                self.assertEqual(
                    [p["date"] for p in r_prices.json()],
                    ["2026-12-10", "2026-12-09"],
                )

                r_divs = client.get("/api/v1/stocks/AAPL/dividends")
                self.assertEqual(r_divs.status_code, 200)
                self.assertEqual(
                    [(d["ex_date"], d["amount"]) for d in r_divs.json()],
                    [("2026-11-10", "0.26"), ("2026-08-10", "0.25")],
                )
