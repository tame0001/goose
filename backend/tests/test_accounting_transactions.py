from decimal import Decimal
import unittest
import uuid

from sqlalchemy import text

from app.services.accounting_ledger import compute_balance_delta
from shared.enums import AccountType, TransactionType
from tests.helpers import test_client, test_session


class TestAccountingTransactions(unittest.TestCase):
    def test_compute_balance_delta_asset_and_liability(self) -> None:
        """Balance delta helper enforces Asset vs Liability sign rules."""
        amt = Decimal("100.00")
        self.assertEqual(
            compute_balance_delta(AccountType.CHECKING, TransactionType.EXPENSE, amt),
            Decimal("-100.00"),
        )
        self.assertEqual(
            compute_balance_delta(AccountType.CHECKING, TransactionType.INCOME, amt),
            Decimal("100.00"),
        )
        self.assertEqual(
            compute_balance_delta(
                AccountType.CHECKING, TransactionType.TRANSFER, amt, is_destination=True
            ),
            Decimal("100.00"),
        )
        self.assertEqual(
            compute_balance_delta(
                AccountType.CREDIT_CARD, TransactionType.EXPENSE, amt
            ),
            Decimal("100.00"),
        )
        self.assertEqual(
            compute_balance_delta(AccountType.CREDIT_CARD, TransactionType.INCOME, amt),
            Decimal("-100.00"),
        )
        self.assertEqual(
            compute_balance_delta(
                AccountType.CREDIT_CARD,
                TransactionType.TRANSFER,
                amt,
                is_destination=True,
            ),
            Decimal("-100.00"),
        )

    def test_transaction_balances_pending_updates_and_deletes(self) -> None:
        """CLEARED updates current_balance; PENDING updates available_balance; edits/deletes reconcile."""
        with test_session() as session, test_client(session) as client:
            checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "1000.00",
                },
            ).json()
            card = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Visa Card",
                    "account_type": "credit_card",
                    "currency": "USD",
                    "initial_balance": "200.00",
                },
            ).json()
            expense_cat = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Groceries", "category_type": "expense"},
            ).json()
            income_cat = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Salary", "category_type": "income"},
            ).json()

            # 1. Cleared expense on checking
            r_exp = client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "category_id": expense_cat["id"],
                    "transaction_date": "2026-12-01",
                    "amount": "150.00",
                    "transaction_type": "expense",
                    "status": "cleared",
                    "payee": "  Whole Foods  ",
                    "notes": "Weekly food",
                },
                follow_redirects=False,
            )
            self.assertEqual(r_exp.status_code, 201)
            exp_tx = r_exp.json()
            self.assertEqual(exp_tx["payee"], "Whole Foods")

            # Verify lowercase enum values persisted in SQLite
            raw_enums = session.exec(
                text(
                    "SELECT transaction_type, status FROM accounting_transactions WHERE id = :id"  # type: ignore[arg-type]
                ),
                params={"id": uuid.UUID(exp_tx["id"]).hex},
            ).one()
            self.assertEqual(tuple(raw_enums), ("expense", "cleared"))

            # 2. Cleared income on checking
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "category_id": income_cat["id"],
                    "transaction_date": "2026-12-02",
                    "amount": "500.00",
                    "transaction_type": "income",
                    "status": "cleared",
                    "payee": "Employer",
                },
            )

            # 3. Cleared credit card charge (debt increases) + checking->card payment (both decrease)
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": card["id"],
                    "category_id": expense_cat["id"],
                    "transaction_date": "2026-12-03",
                    "amount": "80.00",
                    "transaction_type": "expense",
                    "status": "cleared",
                    "payee": "Trader Joe's",
                },
            )
            r_xfer = client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "destination_account_id": card["id"],
                    "transaction_date": "2026-12-04",
                    "amount": "120.00",
                    "transaction_type": "transfer",
                    "status": "cleared",
                    "payee": "Card Payment",
                },
            )
            self.assertEqual(r_xfer.status_code, 201)
            xfer_id = r_xfer.json()["id"]

            # Checking: 1000 - 150 + 500 - 120 = 1230.00
            # Card: 200 + 80 - 120 = 160.00
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{checking['id']}").json()[
                    "current_balance"
                ],
                "1230.00",
            )
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{card['id']}").json()[
                    "current_balance"
                ],
                "160.00",
            )

            # 4. Pending expense leaves current_balance untouched, updates available_balance
            r_pend = client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": checking["id"],
                    "category_id": expense_cat["id"],
                    "transaction_date": "2026-12-05",
                    "amount": "30.00",
                    "transaction_type": "expense",
                    "status": "pending",
                    "payee": "Gas Station",
                },
            )
            pend_id = r_pend.json()["id"]
            chk_after_pend = client.get(
                f"/api/v1/accounting/accounts/{checking['id']}"
            ).json()
            self.assertEqual(chk_after_pend["current_balance"], "1230.00")
            self.assertEqual(chk_after_pend["available_balance"], "1200.00")

            # Batch GET /accounts also reflects pending available_balance
            accts_map = {
                a["id"]: a for a in client.get("/api/v1/accounting/accounts").json()
            }
            self.assertEqual(accts_map[checking["id"]]["available_balance"], "1200.00")

            # 5. PATCH pending -> cleared + new amount reconciles cleanly
            r_promote = client.patch(
                f"/api/v1/accounting/transactions/{pend_id}",
                json={"status": "cleared", "amount": "50.00"},
            )
            self.assertEqual(r_promote.status_code, 200)
            chk_after_promote = client.get(
                f"/api/v1/accounting/accounts/{checking['id']}"
            ).json()
            self.assertEqual(chk_after_promote["current_balance"], "1180.00")
            self.assertEqual(chk_after_promote["available_balance"], "1180.00")

            # Explicit null on non-nullable field returns 422
            self.assertEqual(
                client.patch(
                    f"/api/v1/accounting/transactions/{pend_id}",
                    json={"amount": None},
                ).status_code,
                422,
            )

            # 6. DELETE cleared transfer reverts both accounts
            self.assertEqual(
                client.delete(f"/api/v1/accounting/transactions/{xfer_id}").status_code,
                204,
            )
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{checking['id']}").json()[
                    "current_balance"
                ],
                "1300.00",
            )
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{card['id']}").json()[
                    "current_balance"
                ],
                "280.00",
            )

            # 7. Referenced category cannot be deleted
            self.assertEqual(
                client.delete(
                    f"/api/v1/accounting/categories/{expense_cat['id']}"
                ).status_code,
                409,
            )

    def test_transaction_validation_guards_and_filters(self) -> None:
        """Guards reject inactive accounts, currency/type mismatches; filters work."""
        with test_session() as session, test_client(session) as client:
            usd_chk = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "USD Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "500.00",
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
            inactive_acct = client.post(
                "/api/v1/accounting/accounts",
                json={"name": "Closed", "account_type": "checking"},
            ).json()
            client.delete(f"/api/v1/accounting/accounts/{inactive_acct['id']}")

            exp_cat = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Dining", "category_type": "expense"},
            ).json()
            inc_cat = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Bonus", "category_type": "income"},
            ).json()

            # Inactive account rejected
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": inactive_acct["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "expense",
                        "payee": "Shop",
                    },
                ).status_code,
                422,
            )
            # Cross-currency transfer rejected
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "destination_account_id": thb_chk["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "transfer",
                        "payee": "FX",
                    },
                ).status_code,
                422,
            )
            # Self-transfer rejected
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "destination_account_id": usd_chk["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "transfer",
                        "payee": "Self",
                    },
                ).status_code,
                422,
            )
            # Transfer with category rejected
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "destination_account_id": usd_sav["id"],
                        "category_id": exp_cat["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "transfer",
                        "payee": "Bad",
                    },
                ).status_code,
                422,
            )
            # Non-transfer with destination rejected
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "destination_account_id": usd_sav["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "expense",
                        "payee": "Bad",
                    },
                ).status_code,
                422,
            )
            # category_type mismatch rejected (strict matching)
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "category_id": inc_cat["id"],
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "expense",
                        "payee": "Bad Cat",
                    },
                ).status_code,
                422,
            )
            # Missing account / category -> 404
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": 999,
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "expense",
                        "payee": "Ghost",
                    },
                ).status_code,
                404,
            )
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/transactions",
                    json={
                        "account_id": usd_chk["id"],
                        "category_id": 999,
                        "transaction_date": "2026-12-01",
                        "amount": "10.00",
                        "transaction_type": "expense",
                        "payee": "Ghost Cat",
                    },
                ).status_code,
                404,
            )

            # Seed transactions for filtering & search
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "category_id": exp_cat["id"],
                    "transaction_date": "2026-12-01",
                    "amount": "25.00",
                    "transaction_type": "expense",
                    "payee": "Cafe Mocha",
                    "notes": "Morning latte",
                },
            )
            client.post(
                "/api/v1/accounting/transactions",
                json={
                    "account_id": usd_chk["id"],
                    "destination_account_id": usd_sav["id"],
                    "transaction_date": "2026-12-05",
                    "amount": "100.00",
                    "transaction_type": "transfer",
                    "payee": "Save Money",
                },
            )

            # Transfer shows up when filtering by destination account
            r_sav = client.get(
                "/api/v1/accounting/transactions", params={"account_id": usd_sav["id"]}
            )
            self.assertEqual(len(r_sav.json()), 1)
            self.assertEqual(r_sav.json()[0]["payee"], "Save Money")

            # Search matches notes, date filter narrows results, pagination works
            r_search = client.get(
                "/api/v1/accounting/transactions", params={"search": "latte"}
            )
            self.assertEqual(len(r_search.json()), 1)
            self.assertEqual(r_search.json()[0]["payee"], "Cafe Mocha")

            r_page = client.get(
                "/api/v1/accounting/transactions",
                params={
                    "start_date": "2026-12-01",
                    "end_date": "2026-12-10",
                    "limit": 1,
                    "offset": 0,
                },
            )
            self.assertEqual(len(r_page.json()), 1)
            self.assertEqual(r_page.json()[0]["payee"], "Save Money")
