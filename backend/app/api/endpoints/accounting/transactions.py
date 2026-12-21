import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.crud.accounting_transaction import get_transaction_by_id, list_transactions
from app.services.accounting_ledger import (
    LedgerResourceNotFoundError,
    LedgerValidationError,
    TransactionNotFoundError,
    delete_transaction,
    record_transaction,
    update_transaction,
)
from shared.enums import TransactionStatus, TransactionType
from shared.schemas.accounting import (
    TransactionCreateRequest,
    TransactionResponse,
    TransactionUpdateRequest,
)

router = APIRouter()


@router.get("", response_model=list[TransactionResponse])
def read_transactions(
    account_id: int | None = Query(
        default=None,
        description="Filter by source or destination account ID",
    ),
    category_id: int | None = Query(default=None, description="Filter by category ID"),
    start_date: datetime.date | None = Query(
        default=None, description="Start transaction date (inclusive)"
    ),
    end_date: datetime.date | None = Query(
        default=None, description="End transaction date (inclusive)"
    ),
    transaction_type: TransactionType | None = Query(
        default=None, description="Filter by transaction type"
    ),
    status: TransactionStatus | None = Query(
        default=None, description="Filter by transaction status"
    ),
    search: str | None = Query(
        default=None, description="Search substring in payee or notes"
    ),
    limit: int = Query(default=50, ge=1, le=200, description="Max results"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    db: Session = Depends(get_db),
):
    """Retrieve personal accounting transactions with filters and pagination."""
    return list_transactions(
        db,
        account_id=account_id,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
        transaction_type=transaction_type,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TransactionResponse, status_code=201)
def add_transaction(
    tx_in: TransactionCreateRequest,
    db: Session = Depends(get_db),
):
    """Record a new transaction and atomically update cleared balance(s)."""
    try:
        return record_transaction(db, tx_in)
    except LedgerResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LedgerValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{transaction_id}", response_model=TransactionResponse)
def read_transaction(
    transaction_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Retrieve a single transaction by UUID."""
    tx = get_transaction_by_id(db, transaction_id)
    if tx is None:
        raise HTTPException(
            status_code=404, detail=f"Transaction {transaction_id} not found"
        )
    return TransactionResponse.model_validate(tx)


@router.patch("/{transaction_id}", response_model=TransactionResponse)
def patch_transaction(
    transaction_id: uuid.UUID,
    tx_in: TransactionUpdateRequest,
    db: Session = Depends(get_db),
):
    """Update a transaction and atomically reconcile balance deltas."""
    try:
        return update_transaction(db, transaction_id, tx_in)
    except (TransactionNotFoundError, LedgerResourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LedgerValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{transaction_id}", status_code=204)
def remove_transaction(
    transaction_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """Delete a transaction and revert any cleared balance mutation."""
    try:
        delete_transaction(db, transaction_id)
    except TransactionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
