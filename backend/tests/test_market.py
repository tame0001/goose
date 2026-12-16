import datetime
import unittest
from unittest.mock import patch

from app.core.market import is_market_open, is_session_settled


def _make_fixed_datetime(utc_dt: datetime.datetime) -> type[datetime.datetime]:
    class _FakeDateTime(datetime.datetime):
        @classmethod
        def now(cls, tz: datetime.tzinfo | None = None) -> datetime.datetime:
            return utc_dt.astimezone(tz) if tz else utc_dt

    return _FakeDateTime


class TestMarketHours(unittest.TestCase):
    def test_us_market_open_and_close_boundaries(self) -> None:
        """US market is [09:30, 16:00) EST and never both open and settled."""
        # Dec 11, 2026 (Friday): EST is UTC-5
        cases = [
            (datetime.datetime(2026, 12, 11, 14, 29, 59), False, False),  # 09:29:59
            (datetime.datetime(2026, 12, 11, 14, 30, 0), True, False),  # 09:30:00
            (datetime.datetime(2026, 12, 11, 20, 59, 59), True, False),  # 15:59:59
            (datetime.datetime(2026, 12, 11, 21, 0, 0), False, True),  # 16:00:00
        ]
        for naive_utc, expected_open, expected_settled in cases:
            utc_dt = naive_utc.replace(tzinfo=datetime.timezone.utc)
            with patch(
                "app.core.market.datetime.datetime", _make_fixed_datetime(utc_dt)
            ):
                market_open = is_market_open("USA", "NASDAQ")
                settled = is_session_settled("USA", "NASDAQ")
                self.assertEqual(market_open, expected_open, str(utc_dt))
                self.assertEqual(settled, expected_settled, str(utc_dt))
                self.assertFalse(market_open and settled, str(utc_dt))

    def test_thai_set_open_and_close_boundaries(self) -> None:
        """Thai SET market is [10:00, 16:30) ICT and never both open and settled."""
        # Dec 11, 2026 (Friday): ICT is UTC+7
        cases = [
            (datetime.datetime(2026, 12, 11, 2, 59, 59), False, False),  # 09:59:59
            (datetime.datetime(2026, 12, 11, 3, 0, 0), True, False),  # 10:00:00
            (datetime.datetime(2026, 12, 11, 9, 29, 59), True, False),  # 16:29:59
            (datetime.datetime(2026, 12, 11, 9, 30, 0), False, True),  # 16:30:00
        ]
        for naive_utc, expected_open, expected_settled in cases:
            utc_dt = naive_utc.replace(tzinfo=datetime.timezone.utc)
            with patch(
                "app.core.market.datetime.datetime", _make_fixed_datetime(utc_dt)
            ):
                market_open = is_market_open("THAILAND", "SET")
                settled = is_session_settled("THAILAND", "SET")
                self.assertEqual(market_open, expected_open, str(utc_dt))
                self.assertEqual(settled, expected_settled, str(utc_dt))
                self.assertFalse(market_open and settled, str(utc_dt))

    def test_weekend_behavior(self) -> None:
        """Weekends are never open; Friday is settled while Saturday is not."""
        # Saturday Dec 12, 2026 17:00 UTC -> 12:00 EST
        sat_utc = datetime.datetime(2026, 12, 12, 17, 0, tzinfo=datetime.timezone.utc)
        with patch("app.core.market.datetime.datetime", _make_fixed_datetime(sat_utc)):
            self.assertFalse(is_market_open("USA", "NASDAQ"))
            self.assertFalse(is_session_settled("USA", "NASDAQ"))
            self.assertTrue(
                is_session_settled("USA", "NASDAQ", datetime.date(2026, 12, 11))
            )
