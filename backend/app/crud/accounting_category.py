from dataclasses import dataclass

from sqlmodel import Session, col, select

from app.crud.accounting_transaction import has_transactions_for_category
from models import AccountingCategory, RecurringTransaction
from shared.enums import CategoryType
from shared.schemas.accounting import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)


class CategoryNotFoundError(LookupError):
    """Raised when an accounting category ID does not exist."""


class CategoryConflictError(ValueError):
    """Raised on duplicate category names or blocked deletes."""


class CategoryValidationError(ValueError):
    """Raised when category hierarchy or field invariants are violated."""


@dataclass(frozen=True)
class _DefaultCategorySeed:
    name: str
    category_type: CategoryType
    icon: str
    children: tuple[str, ...]


DEFAULT_CATEGORIES: tuple[_DefaultCategorySeed, ...] = (
    _DefaultCategorySeed(
        name="Housing",
        category_type=CategoryType.EXPENSE,
        icon="home",
        children=("Rent/Mortgage", "Utilities", "Internet", "Home Maintenance"),
    ),
    _DefaultCategorySeed(
        name="Food & Dining",
        category_type=CategoryType.EXPENSE,
        icon="restaurant",
        children=("Groceries", "Dining Out", "Delivery", "Coffee"),
    ),
    _DefaultCategorySeed(
        name="Transportation",
        category_type=CategoryType.EXPENSE,
        icon="directions_car",
        children=(
            "Fuel",
            "Public Transit",
            "Rideshare",
            "Auto Insurance",
            "Maintenance",
        ),
    ),
    _DefaultCategorySeed(
        name="Subscriptions & Services",
        category_type=CategoryType.EXPENSE,
        icon="subscriptions",
        children=("Streaming", "Cloud Software", "Gym", "Mobile Phone"),
    ),
    _DefaultCategorySeed(
        name="Health & Wellness",
        category_type=CategoryType.EXPENSE,
        icon="favorite",
        children=("Medical", "Pharmacy", "Fitness"),
    ),
    _DefaultCategorySeed(
        name="Personal & Shopping",
        category_type=CategoryType.EXPENSE,
        icon="shopping_bag",
        children=("Clothing", "Electronics", "Personal Care", "Hobbies"),
    ),
    _DefaultCategorySeed(
        name="Financial & Fees",
        category_type=CategoryType.EXPENSE,
        icon="account_balance",
        children=("Bank Fees", "Credit Card Interest", "Loan Interest"),
    ),
    _DefaultCategorySeed(
        name="Active Income",
        category_type=CategoryType.INCOME,
        icon="work",
        children=("Primary Salary", "Bonus", "Side Income"),
    ),
    _DefaultCategorySeed(
        name="Investment Income",
        category_type=CategoryType.INCOME,
        icon="trending_up",
        children=("Dividends", "Interest", "Capital Gains", "Rental Income"),
    ),
    _DefaultCategorySeed(
        name="Rewards & Other Income",
        category_type=CategoryType.INCOME,
        icon="redeem",
        children=(
            "Cash Back & Rewards",
            "Coupons & Rebates",
            "Sign-Up Bonuses",
            "Refunds",
            "Gifts",
        ),
    ),
)


def _to_response(category: AccountingCategory) -> CategoryResponse:
    if category.id is None:
        raise ValueError(f"Category '{category.name}' is missing a persisted ID")
    return CategoryResponse(
        id=category.id,
        name=category.name,
        parent_id=category.parent_id,
        category_type=category.category_type,
        icon=category.icon,
        monthly_budget=category.monthly_budget,
        is_system=category.is_system,
        children=[],
    )


def _has_children(session: Session, category_id: int) -> bool:
    child = session.exec(
        select(AccountingCategory).where(AccountingCategory.parent_id == category_id)
    ).first()
    return child is not None


def _validate_parent(
    session: Session,
    parent_id: int | None,
    category_type: CategoryType,
    category_id: int | None = None,
) -> None:
    if parent_id is None:
        return
    if category_id is not None and parent_id == category_id:
        raise CategoryValidationError("A category cannot be its own parent")

    parent = session.get(AccountingCategory, parent_id)
    if parent is None:
        raise CategoryNotFoundError(f"Parent category {parent_id} not found")
    if parent.parent_id is not None:
        raise CategoryValidationError(
            "Category hierarchy cannot exceed 2 levels (parent is already a subcategory)"
        )
    if parent.category_type != category_type:
        raise CategoryValidationError(
            f"Subcategory type '{category_type.value}' must match parent type "
            f"'{parent.category_type.value}'"
        )
    if category_id is not None and _has_children(session, category_id):
        raise CategoryValidationError(
            "Cannot move a category that has subcategories under another parent"
        )


def _check_sibling_uniqueness(
    session: Session,
    name: str,
    parent_id: int | None,
    exclude_id: int | None = None,
) -> None:
    query = select(AccountingCategory)
    if parent_id is None:
        query = query.where(col(AccountingCategory.parent_id).is_(None))
    else:
        query = query.where(AccountingCategory.parent_id == parent_id)

    target = name.lower()
    for sibling in session.exec(query).all():
        if exclude_id is not None and sibling.id == exclude_id:
            continue
        if sibling.name.lower() == target:
            scope = "top-level" if parent_id is None else f"parent category {parent_id}"
            raise CategoryConflictError(
                f"Category '{name}' already exists under {scope}"
            )


def get_category_by_id(session: Session, category_id: int) -> AccountingCategory | None:
    """Fetch a single accounting category by primary key."""
    return session.get(AccountingCategory, category_id)


def list_categories(
    session: Session,
    flat: bool = False,
    category_type: CategoryType | None = None,
) -> list[CategoryResponse]:
    """List accounting categories as a 2-level tree or flat list."""
    query = select(AccountingCategory)
    if category_type is not None:
        query = query.where(AccountingCategory.category_type == category_type)
    query = query.order_by(col(AccountingCategory.id))

    rows = list(session.exec(query).all())
    if flat:
        return [_to_response(row) for row in rows]

    nodes_by_id: dict[int, CategoryResponse] = {}
    roots: list[CategoryResponse] = []
    for row in rows:
        node = _to_response(row)
        nodes_by_id[node.id] = node

    for node in nodes_by_id.values():
        if node.parent_id is not None and node.parent_id in nodes_by_id:
            nodes_by_id[node.parent_id].children.append(node)
        else:
            roots.append(node)

    return roots


def create_category(
    session: Session, category_in: CategoryCreateRequest
) -> CategoryResponse:
    """Create a top-level category or subcategory with hierarchy checks."""
    _validate_parent(session, category_in.parent_id, category_in.category_type)
    _check_sibling_uniqueness(session, category_in.name, category_in.parent_id)

    category = AccountingCategory(
        name=category_in.name,
        parent_id=category_in.parent_id,
        category_type=category_in.category_type,
        icon=category_in.icon,
        monthly_budget=category_in.monthly_budget,
        is_system=False,
    )
    session.add(category)
    session.commit()
    session.refresh(category)
    return _to_response(category)


def update_category(
    session: Session, category_id: int, category_in: CategoryUpdateRequest
) -> CategoryResponse:
    """Partially update an existing category while preserving hierarchy invariants."""
    category = get_category_by_id(session, category_id)
    if category is None:
        raise CategoryNotFoundError(f"Category {category_id} not found")

    updates = category_in.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is None:
        raise CategoryValidationError("Field 'name' cannot be null")

    new_name = updates.get("name", category.name)
    new_parent_id = (
        updates["parent_id"] if "parent_id" in updates else category.parent_id
    )

    if "parent_id" in updates:
        _validate_parent(
            session,
            new_parent_id,
            category.category_type,
            category_id=category_id,
        )
    if "name" in updates or "parent_id" in updates:
        _check_sibling_uniqueness(
            session, new_name, new_parent_id, exclude_id=category_id
        )

    if updates:
        category.sqlmodel_update(updates)
        session.add(category)
        session.commit()
        session.refresh(category)

    return _to_response(category)


def delete_category(session: Session, category_id: int) -> None:
    """Delete a category that has no subcategories, transactions, or recurring rules."""
    category = get_category_by_id(session, category_id)
    if category is None:
        raise CategoryNotFoundError(f"Category {category_id} not found")
    if _has_children(session, category_id):
        raise CategoryConflictError(
            "Cannot delete a category that still has subcategories"
        )
    if has_transactions_for_category(session, category_id):
        raise CategoryConflictError(
            "Cannot delete a category referenced by existing transactions"
        )
    linked_rule = session.exec(
        select(RecurringTransaction).where(
            RecurringTransaction.category_id == category_id
        )
    ).first()
    if linked_rule is not None:
        raise CategoryConflictError(
            "Cannot delete a category referenced by existing recurring rules"
        )

    session.delete(category)
    session.commit()


def seed_default_categories(session: Session) -> list[CategoryResponse]:
    """Idempotently seed standard personal finance parent and child categories."""
    existing_rows = list(session.exec(select(AccountingCategory)).all())
    by_parent_and_name: dict[tuple[int | None, str], AccountingCategory] = {
        (row.parent_id, row.name.lower()): row for row in existing_rows
    }

    for group in DEFAULT_CATEGORIES:
        parent_key = (None, group.name.lower())
        parent = by_parent_and_name.get(parent_key)
        if parent is None:
            parent = AccountingCategory(
                name=group.name,
                parent_id=None,
                category_type=group.category_type,
                icon=group.icon,
                is_system=True,
            )
            session.add(parent)
            session.flush()
            by_parent_and_name[parent_key] = parent

        if parent.id is None:
            raise ValueError(f"Seeded category '{parent.name}' is missing an ID")

        for child_name in group.children:
            child_key = (parent.id, child_name.lower())
            if child_key not in by_parent_and_name:
                child = AccountingCategory(
                    name=child_name,
                    parent_id=parent.id,
                    category_type=group.category_type,
                    is_system=True,
                )
                session.add(child)
                session.flush()
                by_parent_and_name[child_key] = child

    session.commit()
    return list_categories(session, flat=False)
