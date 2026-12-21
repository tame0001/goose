import datetime
from decimal import Decimal
import unittest

from app.services.accounting_recurring import (
    advance_due_date,
    calculate_equivalent_costs,
)
from shared.enums import RecurrenceFrequency
from tests.helpers import test_client, test_session


class TestAccountingRecurring(unittest.TestCase):
    def test_advance_due_date_month_end_clamping_and_leap_year(self) -> None:
        """Month-end anchor day 31 clamps cleanly in Feb/Apr and recovers to 31."""
        # Non-leap year 2026
        feb_2026 = advance_due_date(
            datetime.date(2026, 1, 31),
            RecurrenceFrequency.MONTHLY,
            day_of_month=31,
        )
        self.assertEqual(feb_2026, datetime.date(2026, 2, 28))
        mar_2026 = advance_due_date(
            feb_2026, RecurrenceFrequency.MONTHLY, day_of_month=31
        )
        self.assertEqual(mar_2026, datetime.date(2026, 3, 31))

        # Leap year 2028
        feb_2028 = advance_due_date(
            datetime.date(2028, 1, 31),
            RecurrenceFrequency.MONTHLY,
            day_of_month=31,
        )
        self.assertEqual(feb_2028, datetime.date(2028, 2, 29))

        # Other frequencies
        self.assertEqual(
            advance_due_date(datetime.date(2026, 12, 1), RecurrenceFrequency.WEEKLY),
            datetime.date(2026, 12, 8),
        )
        self.assertEqual(
            advance_due_date(datetime.date(2026, 12, 1), RecurrenceFrequency.BI_WEEKLY),
            datetime.date(2026, 12, 15),
        )
        self.assertEqual(
            advance_due_date(
                datetime.date(2026, 1, 31),
                RecurrenceFrequency.QUARTERLY,
                day_of_month=31,
            ),
            datetime.date(2026, 4, 30),
        )
        self.assertEqual(
            advance_due_date(
                datetime.date(2028, 2, 29),
                RecurrenceFrequency.ANNUALLY,
                day_of_month=29,
            ),
            datetime.date(2029, 2, 28),
        )

    def test_calculate_equivalent_costs_all_frequencies(self) -> None:
        """MEC and annual cost normalize accurately for all 7 frequencies."""
        self.assertEqual(
            calculate_equivalent_costs(Decimal("10.00"), RecurrenceFrequency.DAILY),
            (Decimal("304.17"), Decimal("3650.00")),
        )
        self.assertEqual(
            calculate_equivalent_costs(Decimal("50.00"), RecurrenceFrequency.BI_WEEKLY),
            (Decimal("108.33"), Decimal("1300.00")),
        )
        self.assertEqual(
            calculate_equivalent_costs(Decimal("120.00"), RecurrenceFrequency.ANNUALLY),
            (Decimal("10.00"), Decimal("120.00")),
        )
        self.assertEqual(
            calculate_equivalent_costs(Decimal("90.00"), RecurrenceFrequency.QUARTERLY),
            (Decimal("30.00"), Decimal("360.00")),
        )
        self.assertEqual(
            calculate_equivalent_costs(
                Decimal("60.00"), RecurrenceFrequency.SEMI_ANNUALLY
            ),
            (Decimal("10.00"), Decimal("120.00")),
        )

    def test_recurring_crud_post_now_override_and_idempotency(self) -> None:
        """post-now applies amount_override, updates balance, blocks duplicates, respects end_date."""
        with test_session() as session, test_client(session) as client:
            chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "1000.00",
                },
            ).json()

            r_create = client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": chk["id"],
                    "name": "Electric Bill",
                    "expected_amount": "100.00",
                    "transaction_type": "expense",
                    "frequency": "monthly",
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-15",
                    "is_subscription": False,
                    "auto_post": False,
                },
                follow_redirects=False,
            )
            self.assertEqual(r_create.status_code, 201)
            rule = r_create.json()
            self.assertEqual(rule["monthly_equivalent_cost"], "100.00")
            self.assertEqual(rule["annual_cost"], "1200.00")

            # Post with variable amount override
            r_post = client.post(
                f"/api/v1/accounting/recurring/{rule['id']}/post-now",
                json={
                    "amount_override": "135.50",
                    "notes": "Winter usage",
                },
            )
            self.assertEqual(r_post.status_code, 201)
            tx = r_post.json()
            self.assertEqual(tx["amount"], "135.50")
            self.assertEqual(tx["recurring_rule_id"], rule["id"])
            self.assertEqual(tx["scheduled_date"], "2026-12-01")

            # Checking balance reduced atomically
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{chk['id']}").json()[
                    "current_balance"
                ],
                "864.50",
            )

            # Next due date exceeded end_date -> rule auto-deactivated
            active_rules = client.get("/api/v1/accounting/recurring").json()
            self.assertEqual(len(active_rules), 0)

            # Reactivate and verify duplicate scheduled_date rejected with 409
            client.patch(
                f"/api/v1/accounting/recurring/{rule['id']}",
                json={"is_active": True},
            )
            r_dup = client.post(
                f"/api/v1/accounting/recurring/{rule['id']}/post-now",
                json={"scheduled_date": "2026-12-01"},
            )
            self.assertEqual(r_dup.status_code, 409)

            # Soft DELETE
            r_del = client.delete(f"/api/v1/accounting/recurring/{rule['id']}")
            self.assertEqual(r_del.status_code, 200)
            self.assertFalse(r_del.json()["is_active"])

    def test_sync_due_idempotency_and_upcoming_renewal_alerts(self) -> None:
        """sync-due posts auto_post rules idempotently and upcoming flags 7-day renewals."""
        with test_session() as session, test_client(session) as client:
            chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "2000.00",
                },
            ).json()

            # auto_post monthly rule due twice up to 2026-12-15
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": chk["id"],
                    "name": "Streaming Sub",
                    "expected_amount": "15.00",
                    "frequency": "monthly",
                    "start_date": "2026-11-10",
                    "is_subscription": True,
                    "auto_post": True,
                },
            )
            # Reminder-only annual renewal due in 5 days from 2026-12-15
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": chk["id"],
                    "name": "Domain Renewal",
                    "expected_amount": "120.00",
                    "frequency": "annually",
                    "start_date": "2026-12-20",
                    "is_subscription": True,
                    "auto_post": False,
                },
            )

            r_sync1 = client.post(
                "/api/v1/accounting/recurring/sync-due",
                params={"as_of_date": "2026-12-15"},
            )
            self.assertEqual(r_sync1.status_code, 200)
            self.assertEqual(r_sync1.json()["posted_count"], 2)

            # Second sync-due posts 0 duplicates
            r_sync2 = client.post(
                "/api/v1/accounting/recurring/sync-due",
                params={"as_of_date": "2026-12-15"},
            )
            self.assertEqual(r_sync2.status_code, 200)
            self.assertEqual(r_sync2.json()["posted_count"], 0)

            # Upcoming 30 days from 2026-12-15 includes Domain Renewal with renewal alert
            r_upcoming = client.get(
                "/api/v1/accounting/recurring/upcoming",
                params={
                    "days": 30,
                    "as_of_date": "2026-12-15",
                    "subscriptions_only": True,
                },
            )
            self.assertEqual(r_upcoming.status_code, 200)
            items = r_upcoming.json()
            by_name = {i["name"]: i for i in items}
            self.assertIn("Domain Renewal", by_name)
            self.assertTrue(by_name["Domain Renewal"]["is_renewal_alert"])
            self.assertEqual(by_name["Domain Renewal"]["days_until_due"], 5)
            self.assertIn("Streaming Sub", by_name)
            self.assertFalse(by_name["Streaming Sub"]["is_renewal_alert"])
