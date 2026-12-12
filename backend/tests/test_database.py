import datetime
from decimal import Decimal
import unittest

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models import StockPrice
from tests.helpers import test_session


class TestDatabase(unittest.TestCase):
    def test_sqlite_foreign_keys_enabled(self) -> None:
        """Ensure SQLite connections enforce PRAGMA foreign_keys=ON."""
        with test_session() as session:
            fk_val = session.exec(text("PRAGMA foreign_keys;")).scalar_one()  # type: ignore[call-overload]
            self.assertEqual(fk_val, 1)

    def test_orphan_stock_price_rejected(self) -> None:
        """Inserting a StockPrice for a non-existent Stock raises IntegrityError."""
        with test_session() as session:
            orphan = StockPrice(
                date=datetime.date(2026, 12, 1),
                stock_id=999999,
                open=Decimal("10.00"),
                high=Decimal("11.00"),
                low=Decimal("9.00"),
                close=Decimal("10.50"),
                adj_close=Decimal("10.50"),
                volume=100,
            )
            session.add(orphan)
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()
