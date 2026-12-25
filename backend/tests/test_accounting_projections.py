import datetime
import unittest

from app.services.accounting_projections import (
    compute_payment_due_date,
    resolve_billing_cycles,
)
from tests.helpers import test_client, test_session


class TestAccountingProjections(unittest.TestCase):
    def test_billing_cycle_and_month_end_clamping(self) -> None:
        """Cycle boundaries and due dates clamp cleanly at month-end and leap years."""
        # Mid-month close=15, due=10; as_of=2026-04-20 -> closed ended Apr 15, open ends May 15
        (c_start, c_end), (o_start, o_end) = resolve_billing_cycles(
            datetime.date(2026, 4, 20), 15
        )
        self.assertEqual(
            (c_start, c_end), (datetime.date(2026, 3, 16), datetime.date(2026, 4, 15))
        )
        self.assertEqual(
            (o_start, o_end), (datetime.date(2026, 4, 16), datetime.date(2026, 5, 15))
        )
        self.assertEqual(
            compute_payment_due_date(c_end, 15, 10),
            datetime.date(2026, 5, 10),
        )

        # Month-end close=31, due=25 in non-leap Feb 2026 vs leap Feb 2028
        (_, c_end_2026), (_, o_end_2026) = resolve_billing_cycles(
            datetime.date(2026, 2, 10), 31
        )
        self.assertEqual(c_end_2026, datetime.date(2026, 1, 31))
        self.assertEqual(o_end_2026, datetime.date(2026, 2, 28))
        self.assertEqual(
            compute_payment_due_date(o_end_2026, 31, 25),
            datetime.date(2026, 3, 25),
        )

        (_, _), (_, o_end_2028) = resolve_billing_cycles(datetime.date(2028, 2, 10), 31)
        self.assertEqual(o_end_2028, datetime.date(2028, 2, 29))

    def test_credit_card_profile_upsert_and_validation_guards(self) -> None:
        """Profile upsert attaches to AccountResponse and validates account/strategy rules."""
        with test_session() as session, test_client(session) as client:
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                },
            ).json()
            thb_chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "THB Bank",
                    "account_type": "checking",
                    "currency": "THB",
                },
            ).json()
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Sapphire",
                    "account_type": "credit_card",
                    "currency": "USD",
                },
            ).json()

            # Valid create
            r_put = client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "payment_account_id": checking["id"],
                    "statement_close_day": 15,
                    "payment_due_day": 10,
                    "credit_limit": "5000.00",
                    "payment_strategy": "full_statement",
                },
            )
            self.assertEqual(r_put.status_code, 200)
            self.assertEqual(r_put.json()["statement_close_day"], 15)

            # Returned on GET /accounts
            fetched = client.get(f"/api/v1/accounting/accounts/{card['id']}").json()
            self.assertEqual(fetched["credit_card_profile"]["payment_due_day"], 10)

            # Non-credit-card account rejected
            self.assertEqual(
                client.put(
                    f"/api/v1/accounting/accounts/{checking['id']}/credit-card-profile",
                    json={"statement_close_day": 15, "payment_due_day": 10},
                ).status_code,
                422,
            )
            # Cross-currency payment account rejected
            self.assertEqual(
                client.put(
                    f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                    json={
                        "payment_account_id": thb_chk["id"],
                        "statement_close_day": 15,
                        "payment_due_day": 10,
                    },
                ).status_code,
                422,
            )
            # Fixed amount without amount rejected
            self.assertEqual(
                client.put(
                    f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                    json={
                        "statement_close_day": 15,
                        "payment_due_day": 10,
                        "payment_strategy": "fixed_amount",
                    },
                ).status_code,
                422,
            )

    def test_closed_cycle_payment_subtraction_avoids_double_counting(self) -> None:
        """Closed statement subtracts post-close transfer payments; paid cycles disappear."""
        with test_session() as session, test_client(session) as client:
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "3000.00",
                },
            ).json()
            card = client.post(
                "/api/v1/accounting/accounts",
                json={"name": "Card", "account_type": "credit_card", "currency": "USD"},
            ).json()
            client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "payment_account_id": checking["id"],
                    "statement_close_day": 15,
                    "payment_due_day": 10,
                    "payment_strategy": "full_statement",
                },
            )

            # Closed cycle Mar 16..Apr 15: $1000 charges - $100 refund = $900
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "transaction_date": "2026-04-05",
                    "amount": "1000.00",
                    "transaction_type": "expense",
                    "payee": "Flight",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "transaction_date": "2026-04-10",
                    "amount": "100.00",
                    "transaction_type": "income",
                    "payee": "Airline Refund",
                },
            )
            # Partial payment after close (Apr 18)
            p_partial = client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": card["id"],
                    "transaction_date": "2026-04-18",
                    "amount": "300.00",
                    "transaction_type": "transfer",
                    "payee": "Partial Payment",
                },
            ).json()

            r1 = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            closed_bill = next(b for b in r1["bills"] if b["cycle_status"] == "closed")
            self.assertEqual(closed_bill["statement_balance"], "600.00")
            self.assertEqual(closed_bill["payments_applied"], "300.00")
            self.assertEqual(closed_bill["payment_due_date"], "2026-05-10")

            # Pay remaining $600 -> closed bill drops out completely
            client.patch(
                f"/api/v1/accounting/transactions/{p_partial['id']}",
                json={"amount": "900.00"},
            )
            r2 = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            self.assertFalse(any(b["cycle_status"] == "closed" for b in r2["bills"]))

    def test_open_cycle_recurring_strategies_and_utilization(
        self,
    ) -> None:
        """Open cycle includes posted charges and recurring rules, strategies, and utilization."""
        with test_session() as session, test_client(session) as client:
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Rewards Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                    "initial_balance": "400.00",
                },
            ).json()
            client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "statement_close_day": 30,
                    "payment_due_day": 25,
                    "credit_limit": "1000.00",
                    "payment_strategy": "minimum_payment",
                    "min_payment_pct": "2.00",
                    "min_payment_floor": "25.00",
                },
            )

            # One $300 charge in open cycle Apr 1..Apr 20
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "transaction_date": "2026-04-10",
                    "amount": "300.00",
                    "transaction_type": "expense",
                    "payee": "Hotel",
                },
            )
            # Recurring charge due Apr 25 inside open cycle
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": card["id"],
                    "name": "Cloud Host",
                    "expected_amount": "50.00",
                    "frequency": "monthly",
                    "start_date": "2026-04-25",
                    "is_subscription": True,
                },
            )

            # Open cycle balance: 300 + 50 = 350; min_payment = max(25, 7) = 25.00
            r_det = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            self.assertEqual(r_det["utilization_pct"], 70.0)
            self.assertTrue(r_det["is_high_utilization"])
            closed_det = next(
                b for b in r_det["bills"] if b["cycle_status"] == "closed"
            )
            self.assertEqual(closed_det["statement_balance"], "400.00")
            open_det = next(b for b in r_det["bills"] if b["cycle_status"] == "open")
            self.assertEqual(open_det["upcoming_recurring_charges"], "50.00")
            self.assertEqual(open_det["statement_balance"], "350.00")
            self.assertEqual(open_det["projected_payment_amount"], "25.00")
            self.assertNotIn("discretionary_estimate", open_det)

            # Fixed payment strategy capped at fixed_payment_amount
            client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "statement_close_day": 30,
                    "payment_due_day": 25,
                    "credit_limit": "1000.00",
                    "payment_strategy": "fixed_amount",
                    "fixed_payment_amount": "200.00",
                },
            )
            r_fix = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            open_fix = next(b for b in r_fix["bills"] if b["cycle_status"] == "open")
            self.assertEqual(open_fix["projected_payment_amount"], "200.00")

    def test_initial_balance_projects_closed_statement_and_clears_on_payment(
        self,
    ) -> None:
        """Card initial_balance surfaces as closed statement due and clears via transfer payments."""
        with test_session() as session, test_client(session) as client:
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "3000.00",
                },
            ).json()
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "New Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                    "initial_balance": "1200.00",
                },
            ).json()
            client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "payment_account_id": checking["id"],
                    "statement_close_day": 15,
                    "payment_due_day": 10,
                    "payment_strategy": "full_statement",
                },
            )

            # Open-cycle expense after Apr 15 close
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "transaction_date": "2026-04-18",
                    "amount": "150.00",
                    "transaction_type": "expense",
                    "payee": "Groceries",
                },
            )

            r1 = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            closed_1 = next(b for b in r1["bills"] if b["cycle_status"] == "closed")
            open_1 = next(b for b in r1["bills"] if b["cycle_status"] == "open")
            self.assertEqual(closed_1["statement_balance"], "1200.00")
            self.assertEqual(closed_1["payment_due_date"], "2026-05-10")
            self.assertEqual(open_1["statement_balance"], "150.00")
            self.assertEqual(open_1["payment_due_date"], "2026-06-10")

            # Checking cash-flow simulation includes $1200 due on May 10
            cf = client.get(
                "/api/v1/accounting/projections/cash-flow",
                params={
                    "account_id": checking["id"],
                    "days": 25,
                    "as_of_date": "2026-04-20",
                },
            ).json()
            may_10 = next(pt for pt in cf["timeline"] if pt["date"] == "2026-05-10")
            self.assertEqual(may_10["outflows"], "1200.00")

            # Partial $500 payment transfer drops closed bill to $700; open stays $150
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": card["id"],
                    "transaction_date": "2026-04-19",
                    "amount": "500.00",
                    "transaction_type": "transfer",
                    "payee": "Partial Card Payment",
                },
            )
            r2 = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            closed_2 = next(b for b in r2["bills"] if b["cycle_status"] == "closed")
            open_2 = next(b for b in r2["bills"] if b["cycle_status"] == "open")
            self.assertEqual(closed_2["statement_balance"], "700.00")
            self.assertEqual(open_2["statement_balance"], "150.00")

            # Final $700 payment transfer clears closed bill completely
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": card["id"],
                    "transaction_date": "2026-04-20",
                    "amount": "700.00",
                    "transaction_type": "transfer",
                    "payee": "Final Card Payment",
                },
            )
            r3 = client.get(
                "/api/v1/accounting/projections/credit-card-bills",
                params={"as_of_date": "2026-04-20"},
            ).json()[0]
            self.assertFalse(any(b["cycle_status"] == "closed" for b in r3["bills"]))
            open_3 = next(b for b in r3["bills"] if b["cycle_status"] == "open")
            self.assertEqual(open_3["statement_balance"], "150.00")

    def test_cash_flow_simulation_combines_recurring_cc_bills_and_avoids_double_counting(
        self,
    ) -> None:
        """Daily simulation includes pending balance, recurring rules, and CC bills without double counting."""
        with test_session() as session, test_client(session) as client:
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Main Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "1200.00",
                    "safety_buffer": "500.00",
                },
            ).json()
            savings = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Emergency Savings",
                    "account_type": "savings",
                    "currency": "USD",
                    "initial_balance": "5000.00",
                },
            ).json()
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Everyday Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                },
            ).json()
            client.put(
                f"/api/v1/accounting/accounts/{card['id']}/credit-card-profile",
                json={
                    "payment_account_id": checking["id"],
                    "statement_close_day": 15,
                    "payment_due_day": 10,
                    "payment_strategy": "full_statement",
                },
            )

            # Pending $100 expense lowers starting available balance to $1100.00
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "transaction_date": "2026-04-19",
                    "amount": "100.00",
                    "transaction_type": "expense",
                    "status": "pending",
                    "payee": "Pending Utility",
                },
            )
            # Closed CC cycle (Mar 16..Apr 15) charge of $700 due May 10
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "transaction_date": "2026-04-05",
                    "amount": "700.00",
                    "transaction_type": "expense",
                    "payee": "Travel",
                },
            )
            # Recurring transfer to linked credit card MUST be skipped (avoid double counting)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": card["id"],
                    "name": "Autopay CC",
                    "expected_amount": "700.00",
                    "transaction_type": "transfer",
                    "frequency": "monthly",
                    "start_date": "2026-05-10",
                },
            )
            # Recurring rent expense due May 1 (-$900)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": checking["id"],
                    "name": "Rent",
                    "expected_amount": "900.00",
                    "transaction_type": "expense",
                    "frequency": "monthly",
                    "start_date": "2026-05-01",
                },
            )
            # Recurring transfer to savings due Apr 25 (-$100)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": savings["id"],
                    "name": "Auto Save",
                    "expected_amount": "100.00",
                    "transaction_type": "transfer",
                    "frequency": "monthly",
                    "start_date": "2026-04-25",
                },
            )
            # Recurring paycheck due May 15 (+$2000)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": checking["id"],
                    "name": "Salary",
                    "expected_amount": "2000.00",
                    "transaction_type": "income",
                    "frequency": "monthly",
                    "start_date": "2026-05-15",
                },
            )
            # Already posted occurrence on Apr 22 should be skipped
            already_posted = client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": checking["id"],
                    "name": "Phone Bill",
                    "expected_amount": "50.00",
                    "transaction_type": "expense",
                    "frequency": "monthly",
                    "start_date": "2026-04-22",
                },
            ).json()
            client.post(
                f"/api/v1/accounting/recurring/{already_posted['id']}/post-now",
                json={
                    "transaction_date": "2026-04-20",
                    "scheduled_date": "2026-04-22",
                },
            )

            # Request 25-day forecast (Apr 20..May 15)
            # Note: post-now reduced starting cleared balance by 50 -> 1150, minus pending 100 -> 1050
            resp = client.get(
                "/api/v1/accounting/projections/cash-flow",
                params={
                    "account_id": checking["id"],
                    "days": 25,
                    "as_of_date": "2026-04-20",
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["starting_available_balance"], "1050.00")
            self.assertTrue(data["has_overdraft_risk"])
            self.assertTrue(data["has_low_balance_risk"])
            # Apr 25: 1050 - 100 = 950; May 1: 950 - 900 = 50 (below buffer 500)
            # May 10: 50 - 700 = -650 (overdraft, only once — no autopay double count)
            self.assertEqual(data["min_projected_balance"], "-650.00")
            self.assertEqual(data["min_projected_date"], "2026-05-10")
            by_date = {pt["date"]: pt for pt in data["timeline"]}
            self.assertEqual(by_date["2026-04-22"]["events"], [])
            may_10_events = by_date["2026-05-10"]["events"]
            self.assertEqual(len(may_10_events), 1)
            self.assertEqual(may_10_events[0]["event_type"], "credit_card_payment")
            self.assertEqual(may_10_events[0]["amount"], "700.00")
            self.assertEqual(by_date["2026-05-15"]["ending_balance"], "1350.00")

    def test_cash_flow_rejects_liability_account_and_missing_account(self) -> None:
        """Cash flow simulation returns 404 for unknown accounts and 422 for liabilities or inactive accounts."""
        with test_session() as session, test_client(session) as client:
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                },
            ).json()
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Old Checking",
                    "account_type": "checking",
                    "currency": "USD",
                },
            ).json()
            client.delete(f"/api/v1/accounting/accounts/{checking['id']}")

            self.assertEqual(
                client.get(
                    "/api/v1/accounting/projections/cash-flow",
                    params={"account_id": 9999},
                ).status_code,
                404,
            )
            self.assertEqual(
                client.get(
                    "/api/v1/accounting/projections/cash-flow",
                    params={"account_id": card["id"]},
                ).status_code,
                422,
            )
            self.assertEqual(
                client.get(
                    "/api/v1/accounting/projections/cash-flow",
                    params={"account_id": checking["id"]},
                ).status_code,
                422,
            )

    def test_liquidity_summary_groups_by_currency_and_computes_cash_ratios(
        self,
    ) -> None:
        """Liquidity summary separates currencies, computes 30d/90d liabilities, and derives cash ratios."""
        with test_session() as session, test_client(session) as client:
            usd_chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "USD Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "1000.00",
                    "safety_buffer": "400.00",
                },
            ).json()
            usd_card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "USD Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                    "initial_balance": "250.00",
                },
            ).json()
            client.put(
                f"/api/v1/accounting/accounts/{usd_card['id']}/credit-card-profile",
                json={
                    "payment_account_id": usd_chk["id"],
                    "statement_close_day": 15,
                    "payment_due_day": 10,
                    "payment_strategy": "full_statement",
                },
            )
            # Pending $50 open-cycle charge -> total CC debt = $300 (closed $250 due May 10, open $50 due Jun 10)
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_card["id"],
                    "transaction_date": "2026-04-20",
                    "amount": "50.00",
                    "transaction_type": "expense",
                    "status": "pending",
                    "payee": "Pending Coffee",
                },
            )
            client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "THB Bank",
                    "account_type": "checking",
                    "currency": "THB",
                    "initial_balance": "50000.00",
                    "safety_buffer": "10000.00",
                },
            )
            # Monthly checking expense: 1 occurrence in 30d ($200), 3 in 90d ($600)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": usd_chk["id"],
                    "name": "Insurance",
                    "expected_amount": "200.00",
                    "transaction_type": "expense",
                    "frequency": "monthly",
                    "start_date": "2026-04-28",
                },
            )
            # Monthly card expense: 0 in 30d depository (billed on Jun 10), 3 in 90d ($150)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": usd_card["id"],
                    "name": "Cloud Sub",
                    "expected_amount": "50.00",
                    "transaction_type": "expense",
                    "frequency": "monthly",
                    "start_date": "2026-05-01",
                },
            )

            # Annual checking subscription: 0 in 30d/90d, 1 in 365d ($120)
            client.post(
                "/api/v1/accounting/recurring",
                json={
                    "account_id": usd_chk["id"],
                    "name": "Annual Membership",
                    "expected_amount": "120.00",
                    "transaction_type": "expense",
                    "frequency": "annually",
                    "start_date": "2026-10-01",
                    "is_subscription": True,
                },
            )

            resp = client.get(
                "/api/v1/accounting/projections/liquidity-summary",
                params={"as_of_date": "2026-04-20"},
            )
            self.assertEqual(resp.status_code, 200)
            payload = resp.json()
            by_curr = {c["currency"]: c for c in payload["currencies"]}
            self.assertEqual(sorted(by_curr.keys()), ["THB", "USD"])

            usd = by_curr["USD"]
            self.assertEqual(usd["total_liquid_cash"], "1000.00")
            self.assertEqual(usd["total_credit_card_debt"], "300.00")
            self.assertEqual(usd["liability_30d"], "450.00")
            self.assertEqual(usd["liability_90d"], "1050.00")
            self.assertEqual(usd["liability_365d"], "3420.00")
            self.assertEqual(usd["cash_ratio_30d"], 2.22)
            self.assertEqual(usd["cash_ratio_90d"], 0.95)
            self.assertEqual(usd["cash_ratio_365d"], 0.29)

            thb = by_curr["THB"]
            self.assertEqual(thb["total_liquid_cash"], "50000.00")
            self.assertEqual(thb["total_credit_card_debt"], "0.00")
            self.assertEqual(thb["liability_30d"], "0.00")
            self.assertEqual(thb["liability_90d"], "0.00")
            self.assertEqual(thb["liability_365d"], "0.00")
            self.assertIsNone(thb["cash_ratio_30d"])
            self.assertIsNone(thb["cash_ratio_90d"])
            self.assertIsNone(thb["cash_ratio_365d"])
