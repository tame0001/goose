import datetime
import uuid

from sqlmodel import Session, col, desc, or_, select

from models import AccountingTransaction
from shared.enums import TransactionStatus, TransactionType
from shared.schemas.accounting import TransactionResponse


def get_transaction_by_id(
    session: Session, transaction_id: uuid.UUID
) -> AccountingTransaction | None:
    """Fetch a single transaction by UUID primary key."""
    return session.get(AccountingTransaction, transaction_id)


def list_transactions(
    session: Session,
    *,
    account_id: int | None = None,
    category_id: int | None = None,
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    transaction_type: TransactionType | None = None,
    status: TransactionStatus | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TransactionResponse]:
    """List accounting transactions with filters, search, and pagination."""
    query = select(AccountingTransaction)
    if account_id is not None:
        query = query.where(
            or_(
                AccountingTransaction.account_id == account_id,
                AccountingTransaction.destination_account_id == account_id,
            )
        )
    if category_id is not None:
        query = query.where(AccountingTransaction.category_id == category_id)
    if start_date is not None:
        query = query.where(AccountingTransaction.transaction_date >= start_date)
    if end_date is not None:
        query = query.where(AccountingTransaction.transaction_date <= end_date)
    if transaction_type is not None:
        query = query.where(AccountingTransaction.transaction_type == transaction_type)
    if status is not None:
        query = query.where(AccountingTransaction.status == status)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                col(AccountingTransaction.payee).ilike(pattern),
                col(AccountingTransaction.notes).ilike(pattern),
            )
        )

    query = (
        query.order_by(
            desc(col(AccountingTransaction.transaction_date)),
            desc(col(AccountingTransaction.created_at)),
        )
        .offset(offset)
        .limit(limit)
    )
    rows = session.exec(query).all()
    return [TransactionResponse.model_validate(row) for row in rows]


def has_transactions_for_category(session: Session, category_id: int) -> bool:
    """Return True if any transaction references the given category ID."""
    tx = session.exec(
        select(AccountingTransaction).where(
            AccountingTransaction.category_id == category_id
        )
    ).first()
    return tx is not None
