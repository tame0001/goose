import unittest

from tests.helpers import test_client, test_session


class TestAccountingApi(unittest.TestCase):
    def test_account_crud_lifecycle_and_filters(self) -> None:
        """Account endpoints support CRUD without redirects, filtering, and soft delete."""
        with test_session() as session, test_client(session) as client:
            r_checking = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "Main Checking",
                    "account_type": "checking",
                    "currency": "USD",
                    "initial_balance": "1500.00",
                    "safety_buffer": "300.00",
                },
                follow_redirects=False,
            )
            self.assertEqual(r_checking.status_code, 201)
            checking = r_checking.json()
            self.assertEqual(checking["current_balance"], "1500.00")
            self.assertEqual(checking["available_balance"], "1500.00")

            r_thai = client.post(
                "/api/v1/accounting/accounts",
                json={
                    "name": "KBANK Card",
                    "account_type": "credit_card",
                    "currency": "THB",
                    "initial_balance": "2000.00",
                },
                follow_redirects=False,
            )
            self.assertEqual(r_thai.status_code, 201)

            r_list = client.get("/api/v1/accounting/accounts", follow_redirects=False)
            self.assertEqual(r_list.status_code, 200)
            self.assertEqual(len(r_list.json()), 2)

            r_filtered = client.get(
                "/api/v1/accounting/accounts",
                params={"account_type": "credit_card", "currency": "THB"},
            )
            self.assertEqual(r_filtered.status_code, 200)
            self.assertEqual([a["name"] for a in r_filtered.json()], ["KBANK Card"])

            acct_id = checking["id"]
            self.assertEqual(
                client.get(f"/api/v1/accounting/accounts/{acct_id}").status_code, 200
            )
            self.assertEqual(
                client.get("/api/v1/accounting/accounts/999").status_code, 404
            )

            r_patch = client.patch(
                f"/api/v1/accounting/accounts/{acct_id}",
                json={"name": "Primary Checking", "safety_buffer": "500.00"},
            )
            self.assertEqual(r_patch.status_code, 200)
            self.assertEqual(r_patch.json()["name"], "Primary Checking")
            self.assertEqual(r_patch.json()["safety_buffer"], "500.00")

            r_null = client.patch(
                f"/api/v1/accounting/accounts/{acct_id}",
                json={"name": None},
            )
            self.assertEqual(r_null.status_code, 422)

            r_del = client.delete(f"/api/v1/accounting/accounts/{acct_id}")
            self.assertEqual(r_del.status_code, 200)
            self.assertFalse(r_del.json()["is_active"])

            r_active = client.get("/api/v1/accounting/accounts")
            self.assertEqual(len(r_active.json()), 1)

            r_all = client.get(
                "/api/v1/accounting/accounts", params={"include_inactive": True}
            )
            self.assertEqual(len(r_all.json()), 2)

    def test_category_crud_tree_flat_and_hierarchy_guards(self) -> None:
        """Category endpoints enforce 2-level hierarchy, type match, and uniqueness."""
        with test_session() as session, test_client(session) as client:
            r_food = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Food",
                    "category_type": "expense",
                    "monthly_budget": "600.00",
                },
                follow_redirects=False,
            )
            self.assertEqual(r_food.status_code, 201)
            food_id = r_food.json()["id"]

            r_salary = client.post(
                "/api/v1/accounting/categories",
                json={"name": "Salary", "category_type": "income"},
            )
            self.assertEqual(r_salary.status_code, 201)
            salary_id = r_salary.json()["id"]

            r_groceries = client.post(
                "/api/v1/accounting/categories",
                json={
                    "name": "Groceries",
                    "parent_id": food_id,
                    "category_type": "expense",
                },
            )
            self.assertEqual(r_groceries.status_code, 201)
            groceries_id = r_groceries.json()["id"]

            # Tree vs flat listing + type filter
            r_tree = client.get(
                "/api/v1/accounting/categories",
                params={"category_type": "expense"},
                follow_redirects=False,
            )
            self.assertEqual(r_tree.status_code, 200)
            self.assertEqual(len(r_tree.json()), 1)
            self.assertEqual(len(r_tree.json()[0]["children"]), 1)

            r_flat = client.get(
                "/api/v1/accounting/categories",
                params={"flat": True, "category_type": "expense"},
            )
            self.assertEqual(r_flat.status_code, 200)
            self.assertEqual(len(r_flat.json()), 2)

            # Hierarchy and validation errors
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/categories",
                    json={"name": "Organic", "parent_id": groceries_id},
                ).status_code,
                422,
            )
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/categories",
                    json={"name": "Orphan", "parent_id": 999},
                ).status_code,
                404,
            )
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/categories",
                    json={
                        "name": "Bonus",
                        "parent_id": food_id,
                        "category_type": "income",
                    },
                ).status_code,
                422,
            )
            self.assertEqual(
                client.patch(
                    f"/api/v1/accounting/categories/{food_id}",
                    json={"parent_id": food_id},
                ).status_code,
                422,
            )
            self.assertEqual(
                client.patch(
                    f"/api/v1/accounting/categories/{food_id}",
                    json={"parent_id": salary_id},
                ).status_code,
                422,
            )

            # Case-insensitive sibling uniqueness (including top-level NULL parent)
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/categories",
                    json={"name": "food", "category_type": "expense"},
                ).status_code,
                409,
            )
            self.assertEqual(
                client.post(
                    "/api/v1/accounting/categories",
                    json={
                        "name": "groceries",
                        "parent_id": food_id,
                        "category_type": "expense",
                    },
                ).status_code,
                409,
            )

            # PATCH update and clearing nullable monthly_budget
            r_patch = client.patch(
                f"/api/v1/accounting/categories/{food_id}",
                json={"name": "Food & Dining", "monthly_budget": None},
            )
            self.assertEqual(r_patch.status_code, 200)
            self.assertEqual(r_patch.json()["name"], "Food & Dining")
            self.assertIsNone(r_patch.json()["monthly_budget"])

            self.assertEqual(
                client.patch(
                    f"/api/v1/accounting/categories/{food_id}",
                    json={"name": None},
                ).status_code,
                422,
            )

            # Delete blocked while parent has children; allowed once child removed
            self.assertEqual(
                client.delete(f"/api/v1/accounting/categories/{food_id}").status_code,
                409,
            )
            self.assertEqual(
                client.delete(
                    f"/api/v1/accounting/categories/{groceries_id}"
                ).status_code,
                204,
            )
            self.assertEqual(
                client.delete(f"/api/v1/accounting/categories/{food_id}").status_code,
                204,
            )

    def test_seed_default_categories_idempotent_and_system_delete_blocked(self) -> None:
        """seed-defaults creates 8 groups idempotently and protects system categories."""
        with test_session() as session, test_client(session) as client:
            r_first = client.post("/api/v1/accounting/categories/seed-defaults")
            self.assertEqual(r_first.status_code, 200)
            tree_first = r_first.json()
            self.assertEqual(len(tree_first), 8)

            flat_first = client.get(
                "/api/v1/accounting/categories", params={"flat": True}
            ).json()

            r_second = client.post("/api/v1/accounting/categories/seed-defaults")
            self.assertEqual(r_second.status_code, 200)
            flat_second = client.get(
                "/api/v1/accounting/categories", params={"flat": True}
            ).json()
            self.assertEqual(len(flat_first), len(flat_second))

            system_id = flat_first[0]["id"]
            self.assertTrue(flat_first[0]["is_system"])
            self.assertEqual(
                client.delete(f"/api/v1/accounting/categories/{system_id}").status_code,
                409,
            )
