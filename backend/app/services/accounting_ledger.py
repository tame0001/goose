import datetime
from decimal import Decimal
import uuid

from sqlmodel import Session, col, or_, select

from models import AccountingAccount, AccountingCategory, AccountingTransaction
from shared.enums import AccountType, CategoryType, TransactionStatus, TransactionType
from shared.schemas.accounting import (
    TransactionCreateRequest,
    TransactionResponse,
    TransactionUpdateRequest,
)

LIQUID_CASH_ACCOUNT_TYPES = frozenset(
    {AccountType.CHECKING, AccountType.SAVINGS, AccountType.CASH}
)
INTEREST_BEARING_ACCOUNT_TYPES = frozenset(
    {AccountType.CHECKING, AccountType.SAVINGS, AccountType.LOAN}
)
LIABILITY_ACCOUNT_TYPES = frozenset({AccountType.CREDIT_CARD, AccountType.LOAN})
CLEARED_STATUSES = frozenset({TransactionStatus.CLEARED, TransactionStatus.RECONCILED})


class TransactionNotFoundError(LookupError):
    """Raised when a transaction UUID does not exist."""


class LedgerResourceNotFoundError(LookupError):
    """Raised when an account or category referenced by a transaction does not exist."""


class LedgerValidationError(ValueError):
    """Raised when a transaction violates ledger business rules."""


def compute_balance_delta(
    account_type: AccountType,
    transaction_type: TransactionType,
    amount: Decimal,
    *,
    is_destination: bool = False,
) -> Decimal:
    """Return the signed change to an account's balance for a transaction leg.

    Assets increase with INCOME/transfer-in and decrease with EXPENSE/transfer-out.
    Liabilities (positive = debt owed) increase with EXPENSE/transfer-out and
    decrease with INCOME (refund)/transfer-in (payment).
    """
    is_liability = account_type in LIABILITY_ACCOUNT_TYPES
    if transaction_type == TransactionType.EXPENSE:
        return amount if is_liability else -amount
    if transaction_type == TransactionType.INCOME:
        return -amount if is_liability else amount
    # TRANSFER
    if is_destination:
        return -amount if is_liability else amount
    return amount if is_liability else -amount


def calculate_pending_deltas(
    session: Session, accounts: list[AccountingAccount]
) -> dict[int, Decimal]:
    """Batch-calculate pending transaction balance adjustments per account ID."""
    type_by_id: dict[int, AccountType] = {
        account.id: account.account_type
        for account in accounts
        if account.id is not None
    }
    if not type_by_id:
        return {}

    account_ids = list(type_by_id.keys())
    pending_txs = session.exec(
        select(AccountingTransaction)
        .where(AccountingTransaction.status == TransactionStatus.PENDING)
        .where(
            or_(
                col(AccountingTransaction.account_id).in_(account_ids),
                col(AccountingTransaction.destination_account_id).in_(account_ids),
            )
        )
    ).all()

    deltas: dict[int, Decimal] = {}
    for tx in pending_txs:
        if tx.account_id in type_by_id:
            src_delta = compute_balance_delta(
                type_by_id[tx.account_id],
                tx.transaction_type,
                tx.amount,
                is_destination=False,
            )
            deltas[tx.account_id] = (
                deltas.get(tx.account_id, Decimal("0.00")) + src_delta
            )
        if (
            tx.destination_account_id is not None
            and tx.destination_account_id in type_by_id
        ):
            dst_delta = compute_balance_delta(
                type_by_id[tx.destination_account_id],
                tx.transaction_type,
                tx.amount,
                is_destination=True,
            )
            deltas[tx.destination_account_id] = (
                deltas.get(tx.destination_account_id, Decimal("0.00")) + dst_delta
            )

    return deltas


def validate_ledger_fields(
    session: Session,
    *,
    account_id: int,
    destination_account_id: int | None,
    category_id: int | None,
    transaction_type: TransactionType,
    require_active_accounts: set[int],
) -> tuple[AccountingAccount, AccountingAccount | None]:
    source = session.get(AccountingAccount, account_id)
    if source is None:
        raise LedgerResourceNotFoundError(f"Account {account_id} not found")
    if account_id in require_active_accounts and not source.is_active:
        raise LedgerValidationError(
            f"Account '{source.name}' ({account_id}) is inactive"
        )

    destination: AccountingAccount | None = None
    if transaction_type == TransactionType.TRANSFER:
        if destination_account_id is None:
            raise LedgerValidationError(
                "destination_account_id is required for transfer transactions"
            )
        if destination_account_id == account_id:
            raise LedgerValidationError(
                "destination_account_id must differ from account_id for transfers"
            )
        if category_id is not None:
            raise LedgerValidationError(
                "category_id must be null for transfer transactions"
            )
        destination = session.get(AccountingAccount, destination_account_id)
        if destination is None:
            raise LedgerResourceNotFoundError(
                f"Destination account {destination_account_id} not found"
            )
        if (
            destination_account_id in require_active_accounts
            and not destination.is_active
        ):
            raise LedgerValidationError(
                f"Destination account '{destination.name}' "
                f"({destination_account_id}) is inactive"
            )
        if source.currency != destination.currency:
            raise LedgerValidationError(
                f"Cross-currency transfers are not supported "
                f"({source.currency.value} -> {destination.currency.value})"
            )
        return source, destination

    if destination_account_id is not None:
        raise LedgerValidationError(
            "destination_account_id is only allowed for transfer transactions"
        )

    if category_id is not None:
        category = session.get(AccountingCategory, category_id)
        if category is None:
            raise LedgerResourceNotFoundError(f"Category {category_id} not found")
        expected_cat_type = (
            CategoryType.EXPENSE
            if transaction_type == TransactionType.EXPENSE
            else CategoryType.INCOME
        )
        if category.category_type != expected_cat_type:
            raise LedgerValidationError(
                f"Category '{category.name}' is type '{category.category_type.value}', "
                f"incompatible with transaction type '{transaction_type.value}'"
            )

    return source, None


def _apply_balance_effect(
    session: Session,
    *,
    source: AccountingAccount,
    destination: AccountingAccount | None,
    transaction_type: TransactionType,
    amount: Decimal,
    status: TransactionStatus,
    sign: int,
) -> None:
    if status not in CLEARED_STATUSES:
        return

    src_delta = compute_balance_delta(
        source.account_type, transaction_type, amount, is_destination=False
    )
    source.current_balance = source.current_balance + (src_delta * sign)
    session.add(source)

    if destination is not None:
        dst_delta = compute_balance_delta(
            destination.account_type, transaction_type, amount, is_destination=True
        )
        destination.current_balance = destination.current_balance + (dst_delta * sign)
        session.add(destination)


def record_transaction(
    session: Session,
    tx_in: TransactionCreateRequest,
    *,
    recurring_rule_id: int | None = None,
    scheduled_date: datetime.date | None = None,
    commit: bool = True,
) -> TransactionResponse:
    """Validate, persist a transaction, and atomically update cleared balance(s)."""
    require_active = {tx_in.account_id}
    if tx_in.destination_account_id is not None:
        require_active.add(tx_in.destination_account_id)

    source, destination = validate_ledger_fields(
        session,
        account_id=tx_in.account_id,
        destination_account_id=tx_in.destination_account_id,
        category_id=tx_in.category_id,
        transaction_type=tx_in.transaction_type,
        require_active_accounts=require_active,
    )

    tx = AccountingTransaction(
        account_id=tx_in.account_id,
        destination_account_id=tx_in.destination_account_id,
        category_id=tx_in.category_id,
        recurring_rule_id=recurring_rule_id,
        scheduled_date=scheduled_date,
        transaction_date=tx_in.transaction_date,
        amount=tx_in.amount,
        transaction_type=tx_in.transaction_type,
        status=tx_in.status,
        payee=tx_in.payee,
        notes=tx_in.notes,
    )
    session.add(tx)
    _apply_balance_effect(
        session,
        source=source,
        destination=destination,
        transaction_type=tx.transaction_type,
        amount=tx.amount,
        status=tx.status,
        sign=1,
    )
    if commit:
        session.commit()
    else:
        session.flush()
    session.refresh(tx)
    return TransactionResponse.model_validate(tx)


def update_transaction(
    session: Session,
    transaction_id: uuid.UUID,
    tx_in: TransactionUpdateRequest,
) -> TransactionResponse:
    """Edit a transaction and atomically reconcile old and new balance effects."""
    tx = session.get(AccountingTransaction, transaction_id)
    if tx is None:
        raise TransactionNotFoundError(f"Transaction {transaction_id} not found")

    updates = tx_in.model_dump(exclude_unset=True)
    for field in (
        "account_id",
        "transaction_date",
        "amount",
        "transaction_type",
        "status",
        "payee",
    ):
        if field in updates and updates[field] is None:
            raise LedgerValidationError(f"Field '{field}' cannot be null")

    if not updates:
        return TransactionResponse.model_validate(tx)

    new_account_id = updates.get("account_id", tx.account_id)
    new_dest_id = (
        updates["destination_account_id"]
        if "destination_account_id" in updates
        else tx.destination_account_id
    )
    new_category_id = (
        updates["category_id"] if "category_id" in updates else tx.category_id
    )
    new_tx_type = updates.get("transaction_type", tx.transaction_type)
    new_amount = updates.get("amount", tx.amount)
    new_status = updates.get("status", tx.status)

    require_active: set[int] = set()
    if new_account_id != tx.account_id:
        require_active.add(new_account_id)
    if new_dest_id is not None and new_dest_id != tx.destination_account_id:
        require_active.add(new_dest_id)

    new_source, new_dest = validate_ledger_fields(
        session,
        account_id=new_account_id,
        destination_account_id=new_dest_id,
        category_id=new_category_id,
        transaction_type=new_tx_type,
        require_active_accounts=require_active,
    )

    old_source = session.get(AccountingAccount, tx.account_id)
    old_dest = (
        session.get(AccountingAccount, tx.destination_account_id)
        if tx.destination_account_id is not None
        else None
    )
    if old_source is not None:
        _apply_balance_effect(
            session,
            source=old_source,
            destination=old_dest,
            transaction_type=tx.transaction_type,
            amount=tx.amount,
            status=tx.status,
            sign=-1,
        )

    tx.sqlmodel_update(updates)
    session.add(tx)
    _apply_balance_effect(
        session,
        source=new_source,
        destination=new_dest,
        transaction_type=new_tx_type,
        amount=new_amount,
        status=new_status,
        sign=1,
    )
    session.commit()
    session.refresh(tx)
    return TransactionResponse.model_validate(tx)


def delete_transaction(session: Session, transaction_id: uuid.UUID) -> None:
    """Delete a transaction and atomically revert any cleared balance mutation."""
    tx = session.get(AccountingTransaction, transaction_id)
    if tx is None:
        raise TransactionNotFoundError(f"Transaction {transaction_id} not found")

    source = session.get(AccountingAccount, tx.account_id)
    destination = (
        session.get(AccountingAccount, tx.destination_account_id)
        if tx.destination_account_id is not None
        else None
    )
    if source is not None:
        _apply_balance_effect(
            session,
            source=source,
            destination=destination,
            transaction_type=tx.transaction_type,
            amount=tx.amount,
            status=tx.status,
            sign=-1,
        )

    session.delete(tx)
    session.commit()
