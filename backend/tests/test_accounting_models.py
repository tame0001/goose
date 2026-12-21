from decimal import Decimal
import unittest

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models import AccountingAccount, AccountingCategory
from shared.enums import AccountType, CategoryType, Currency
from shared.schemas.accounting import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)
from tests.helpers import test_session


class TestAccountingModelsAndSchemas(unittest.TestCase):
    def test_accounting_account_defaults_and_lowercase_enum_storage(self) -> None:
        """AccountingAccount stores lowercase enum values and validates via AccountResponse."""
        with test_session() as session:
            account = AccountingAccount(
                name="Sapphire Preferred",
                account_type=AccountType.CREDIT_CARD,
            )
            session.add(account)
            session.commit()
            session.refresh(account)

            self.assertIsNotNone(account.id)
            self.assertEqual(account.currency, Currency.USD)
            self.assertEqual(account.initial_balance, Decimal("0.00"))
            self.assertEqual(account.current_balance, Decimal("0.00"))
            self.assertEqual(account.safety_buffer, Decimal("0.00"))
            self.assertTrue(account.is_active)

            row = session.exec(
                text(
                    "SELECT account_type, currency FROM accounting_accounts WHERE id = :id"  # type: ignore[arg-type]
                ),
                params={"id": account.id},
            ).one()
            self.assertEqual(tuple(row), ("credit_card", "USD"))

            response = AccountResponse.model_validate(account)
            self.assertEqual(response.account_type, AccountType.CREDIT_CARD)
            self.assertEqual(response.currency, Currency.USD)
            self.assertIsNone(response.available_balance)

    def test_accounting_category_fk_uniqueness_and_enum_storage(self) -> None:
        """AccountingCategory stores lowercase enums and enforces FK + sibling uniqueness."""
        with test_session() as session:
            parent = AccountingCategory(
                name="Food",
                category_type=CategoryType.EXPENSE,
            )
            session.add(parent)
            session.commit()
            session.refresh(parent)
            assert parent.id is not None

            child = AccountingCategory(
                name="Groceries",
                parent_id=parent.id,
                category_type=CategoryType.EXPENSE,
                monthly_budget=Decimal("500.00"),
            )
            session.add(child)
            session.commit()
            session.refresh(child)

            raw_type = session.exec(
                text(
                    "SELECT category_type FROM accounting_categories WHERE id = :id"  # type: ignore[arg-type]
                ),
                params={"id": child.id},
            ).one()[0]
            self.assertEqual(raw_type, "expense")

            # Invalid parent_id rejected by PRAGMA foreign_keys=ON
            session.add(AccountingCategory(name="Orphan", parent_id=999))
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()

            # Duplicate (name, parent_id) rejected by unique constraint
            session.add(
                AccountingCategory(
                    name="Groceries",
                    parent_id=parent.id,
                    category_type=CategoryType.EXPENSE,
                )
            )
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()

    def test_accounting_schemas_validation(self) -> None:
        """Accounting Pydantic schemas trim whitespace and reject invalid inputs."""
        created_acct = AccountCreateRequest(
            name="  Main Checking  ",
            account_type=AccountType.CHECKING,
            institution_name="   ",
            account_number_last4=" 1234 ",
            initial_balance=Decimal("1000.50"),
            safety_buffer=Decimal("250.00"),
        )
        self.assertEqual(created_acct.name, "Main Checking")
        self.assertIsNone(created_acct.institution_name)
        self.assertEqual(created_acct.account_number_last4, "1234")

        with self.assertRaises(ValidationError):
            AccountCreateRequest(name="   ", account_type=AccountType.CHECKING)

        with self.assertRaises(ValidationError):
            AccountCreateRequest(
                name="Card",
                account_type=AccountType.CREDIT_CARD,
                account_number_last4="12ab",
            )

        with self.assertRaises(ValidationError):
            AccountCreateRequest(
                name="Checking",
                account_type=AccountType.CHECKING,
                safety_buffer=Decimal("-1.00"),
            )

        updated_acct = AccountUpdateRequest(
            name="  Savings  ",
            institution_name="",
            account_number_last4="  ",
        )
        self.assertEqual(updated_acct.name, "Savings")
        self.assertIsNone(updated_acct.institution_name)
        self.assertIsNone(updated_acct.account_number_last4)

        with self.assertRaises(ValidationError):
            AccountUpdateRequest(safety_buffer=Decimal("-0.01"))

        created_cat = CategoryCreateRequest(
            name="  Dining  ",
            icon="   ",
            monthly_budget=Decimal("300.00"),
        )
        self.assertEqual(created_cat.name, "Dining")
        self.assertIsNone(created_cat.icon)

        with self.assertRaises(ValidationError):
            CategoryCreateRequest(name="   ")

        with self.assertRaises(ValidationError):
            CategoryCreateRequest(name="Travel", monthly_budget=Decimal("-10.00"))

        updated_cat = CategoryUpdateRequest(name="  Coffee  ", icon=" ")
        self.assertEqual(updated_cat.name, "Coffee")
        self.assertIsNone(updated_cat.icon)

        tree = CategoryResponse(
            id=1,
            name="Food",
            is_system=True,
            children=[
                CategoryResponse(
                    id=2,
                    name="Groceries",
                    parent_id=1,
                    is_system=False,
                )
            ],
        )
        self.assertEqual(tree.children[0].parent_id, 1)
