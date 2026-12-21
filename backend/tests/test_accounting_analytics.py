import unittest

from tests.helpers import test_client, test_session


class TestAccountingAnalytics(unittest.TestCase):
    def test_category_summary_excludes_transfers_separates_currencies_and_rolls_up(
        self,
    ) -> None:
        """Category summary separates USD/THB, excludes transfers, handles pending and rollup."""
        with test_session() as session, test_client(session) as client:
            usd_chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "USD Checking",
                    "account_type": "checking",
                    "currency": "USD",
                },
            ).json()
            usd_sav = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "USD Savings",
                    "account_type": "savings",
                    "currency": "USD",
                },
            ).json()
            thb_chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "THB Checking",
                    "account_type": "checking",
                    "currency": "THB",
                },
            ).json()

            food = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Food", "category_type": "expense"},
            ).json()
            groceries = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Groceries",
                    "parent_id": food["id"],
                    "category_type": "expense",
                },
            ).json()

            # USD cleared + pending + uncategorized + transfer (excluded)
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "category_id": groceries["id"],
                    "transaction_date": "2026-12-05",
                    "amount": "150.00",
                    "transaction_type": "expense",
                    "status": "cleared",
                    "payee": "Market",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "category_id": groceries["id"],
                    "transaction_date": "2026-12-06",
                    "amount": "50.00",
                    "transaction_type": "expense",
                    "status": "pending",
                    "payee": "Corner Store",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "transaction_date": "2026-12-07",
                    "amount": "100.00",
                    "transaction_type": "expense",
                    "status": "cleared",
                    "payee": "Misc",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "destination_account_id": usd_sav["id"],
                    "transaction_date": "2026-12-08",
                    "amount": "999.00",
                    "transaction_type": "transfer",
                    "payee": "Transfer",
                },
            )
            # THB expense (must stay separated)
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": thb_chk["id"],
                    "category_id": groceries["id"],
                    "transaction_date": "2026-12-09",
                    "amount": "1000.00",
                    "transaction_type": "expense",
                    "payee": "Tops",
                },
            )

            # Default: separate currencies, pending included, transfer excluded
            r_all = client.get(
                "/api/v1/accounting/analytics/category-summary",
                params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
            )
            self.assertEqual(r_all.status_code, 200)
            by_curr = {item["currency"]: item for item in r_all.json()}
            self.assertEqual(set(by_curr.keys()), {"THB", "USD"})
            self.assertEqual(by_curr["THB"]["total_amount"], "1000.00")
            self.assertEqual(by_curr["USD"]["total_amount"], "300.00")
            self.assertEqual(by_curr["USD"]["transaction_count"], 3)
            self.assertEqual(
                {i["category_name"] for i in by_curr["USD"]["items"]},
                {"Groceries", "Uncategorized"},
            )

            # Rollup to parent + exclude pending
            r_rollup = client.get(
                "/api/v1/accounting/analytics/category-summary",
                params={
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-31",
                    "currency": "USD",
                    "rollup_to_parent": True,
                    "include_pending": False,
                },
            )
            self.assertEqual(r_rollup.status_code, 200)
            usd = r_rollup.json()[0]
            self.assertEqual(usd["total_amount"], "250.00")
            self.assertEqual(
                [(i["category_name"], i["total_amount"]) for i in usd["items"]],
                [("Food", "150.00"), ("Uncategorized", "100.00")],
            )

            # Invalid parameters return 422
            self.assertEqual(
                client.get(
                    "/api/v1/accounting/analytics/category-summary",
                    params={"transaction_type": "transfer"},
                ).status_code,
                422,
            )
            self.assertEqual(
                client.get(
                    "/api/v1/accounting/analytics/category-summary",
                    params={"start_date": "2026-12-31", "end_date": "2026-12-01"},
                ).status_code,
                422,
            )

    def test_monthly_breakdown_excludes_transfers_and_calculates_savings_rate(
        self,
    ) -> None:
        """Monthly breakdown returns zero-filled continuous months and excludes transfers."""
        with test_session() as session, test_client(session) as client:
            chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                },
            ).json()
            sav = client.post(
                "/api/v1/accounting/accounts",
                json={"name": "Savings", "account_type": "savings", "currency": "USD"},
            ).json()

            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "transaction_date": "2026-10-10",
                    "amount": "4000.00",
                    "transaction_type": "income",
                    "payee": "Payroll",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "transaction_date": "2026-10-15",
                    "amount": "1000.00",
                    "transaction_type": "expense",
                    "payee": "Rent",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "destination_account_id": sav["id"],
                    "transaction_date": "2026-10-20",
                    "amount": "500.00",
                    "transaction_type": "transfer",
                    "payee": "Savings Transfer",
                },
            )

            resp = client.get(
                "/api/v1/accounting/analytics/monthly-breakdown",
                params={
                    "start_date": "2026-10-01",
                    "end_date": "2026-12-31",
                    "currency": "USD",
                },
            )
            self.assertEqual(resp.status_code, 200)
            months = resp.json()[0]["months"]
            self.assertEqual(
                [m["month"] for m in months], ["2026-10", "2026-11", "2026-12"]
            )
            self.assertEqual(months[0]["total_income"], "4000.00")
            self.assertEqual(months[0]["total_expense"], "1000.00")
            self.assertEqual(months[0]["net_cash_flow"], "3000.00")
            self.assertEqual(months[0]["savings_rate_pct"], 75.0)
            self.assertEqual(months[1]["total_expense"], "0.00")
            self.assertIsNone(months[1]["savings_rate_pct"])

    def test_budget_status_parent_rollup_thresholds_and_totals(self) -> None:
        """Budget status rolls child spend into parents and avoids double-counting totals."""
        with test_session() as session, test_client(session) as client:
            usd = client.post(
                "/api/v1/accounting/accounts",
                json={"name": "USD", "account_type": "checking", "currency": "USD"},
            ).json()
            thb = client.post(
                "/api/v1/accounting/accounts",
                json={"name": "THB", "account_type": "checking", "currency": "THB"},
            ).json()

            food = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Food",
                    "category_type": "expense",
                    "monthly_budget": "500.00",
                },
            ).json()
            groceries = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Groceries",
                    "parent_id": food["id"],
                    "category_type": "expense",
                    "monthly_budget": "300.00",
                },
            ).json()
            warn_cat = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Fun",
                    "category_type": "expense",
                    "monthly_budget": "100.00",
                },
            ).json()
            high_cat = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Travel",
                    "category_type": "expense",
                    "monthly_budget": "100.00",
                },
            ).json()
            over_cat = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Shopping",
                    "category_type": "expense",
                    "monthly_budget": "100.00",
                },
            ).json()

            # Groceries: 150 / 300 = 50% (ok); rolls into Food: 150 / 500 = 30% (ok)
            # Fun: 80 / 100 = 80% (warning)
            # Travel: 95 / 100 = 95% (high)
            # Shopping: 120 / 100 = 120% (exceeded)
            for cat_id, amt in [
                (groceries["id"], "150.00"),
                (warn_cat["id"], "80.00"),
                (high_cat["id"], "95.00"),
                (over_cat["id"], "120.00"),
            ]:
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd["id"],
                        "category_id": cat_id,
                        "transaction_date": "2026-12-10",
                        "amount": amt,
                        "transaction_type": "expense",
                        "payee": "Vendor",
                    },
                )
            # THB expense must NOT affect USD budget
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": thb["id"],
                    "category_id": over_cat["id"],
                    "transaction_date": "2026-12-10",
                    "amount": "5000.00",
                    "transaction_type": "expense",
                    "payee": "Thai Vendor",
                },
            )

            resp = client.get(
                "/api/v1/accounting/analytics/budget-status",
                params={"month": "2026-12", "currency": "USD"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            # Totals exclude budgeted child Groceries (parent Food is already budgeted)
            self.assertEqual(body["total_budget"], "800.00")
            self.assertEqual(body["total_spent"], "445.00")
            self.assertEqual(body["total_remaining"], "355.00")

            by_name = {i["category_name"]: i for i in body["items"]}
            self.assertEqual(by_name["Food"]["actual_spent"], "150.00")
            self.assertEqual(by_name["Food"]["status"], "ok")
            self.assertEqual(by_name["Groceries"]["status"], "ok")
            self.assertEqual(by_name["Fun"]["status"], "warning")
            self.assertEqual(by_name["Travel"]["status"], "high")
            self.assertEqual(by_name["Shopping"]["status"], "exceeded")

            self.assertEqual(
                client.get(
                    "/api/v1/accounting/analytics/budget-status",
                    params={"month": "2026-13"},
                ).status_code,
                422,
            )

    def test_spend_pacing_clamps_month_end_and_projects_month_end(self) -> None:
        """Pacing clamps March 31 comparison against Feb 28 and projects month-end."""
        with test_session() as session, test_client(session) as client:
            chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                },
            ).json()

            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "transaction_date": "2026-02-28",
                    "amount": "200.00",
                    "transaction_type": "expense",
                    "payee": "Feb End",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "transaction_date": "2026-03-10",
                    "amount": "155.00",
                    "transaction_type": "expense",
                    "payee": "Mar 10",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": chk["id"],
                    "transaction_date": "2026-03-31",
                    "amount": "155.00",
                    "transaction_type": "expense",
                    "payee": "Mar 31",
                },
            )

            resp = client.get(
                "/api/v1/accounting/analytics/pacing",
                params={"as_of_date": "2026-03-31", "currency": "USD"},
            )
            self.assertEqual(resp.status_code, 200)
            pacing = resp.json()[0]
            self.assertEqual(pacing["prior_period_end"], "2026-02-28")
            self.assertEqual(pacing["current_spend"], "310.00")
            self.assertEqual(pacing["prior_spend"], "200.00")
            self.assertEqual(pacing["delta_amount"], "110.00")
            self.assertEqual(pacing["delta_pct"], 55.0)
            self.assertEqual(pacing["daily_average_current"], "10.00")
            self.assertEqual(pacing["projected_month_end_spend"], "310.00")
            self.assertEqual(len(pacing["daily_series"]), 31)
            self.assertEqual(pacing["daily_series"][-1]["prior_cumulative"], "200.00")
            self.assertEqual(pacing["daily_series"][-1]["current_cumulative"], "310.00")
