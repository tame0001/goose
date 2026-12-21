from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.crud.accounting_account import (
    AccountNotFoundError,
    InvalidAccountUpdateError,
    create_account,
    deactivate_account,
    get_account_response,
    list_accounts,
    update_account,
    upsert_credit_card_profile,
)
from shared.enums import AccountType, Currency
from shared.schemas.accounting import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
    CreditCardProfileResponse,
    CreditCardProfileUpsertRequest,
)

router = APIRouter()


@router.get("", response_model=list[AccountResponse])
def read_accounts(
    include_inactive: bool = Query(
        default=False, description="Include deactivated accounts"
    ),
    account_type: AccountType | None = Query(
        default=None, description="Filter by account type"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    db: Session = Depends(get_db),
):
    """Retrieve personal accounting accounts."""
    return list_accounts(
        db,
        include_inactive=include_inactive,
        account_type=account_type,
        currency=currency,
    )


@router.post("", response_model=AccountResponse, status_code=201)
def add_account(account_in: AccountCreateRequest, db: Session = Depends(get_db)):
    """Create a new personal accounting account."""
    return create_account(db, account_in)


@router.get("/{account_id}", response_model=AccountResponse)
def read_account(account_id: int, db: Session = Depends(get_db)):
    """Retrieve a single personal accounting account by ID."""
    account = get_account_response(db, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
    return account


@router.patch("/{account_id}", response_model=AccountResponse)
def patch_account(
    account_id: int,
    account_in: AccountUpdateRequest,
    db: Session = Depends(get_db),
):
    """Partially update a personal accounting account."""
    try:
        return update_account(db, account_id, account_in)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidAccountUpdateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{account_id}", response_model=AccountResponse)
def remove_account(account_id: int, db: Session = Depends(get_db)):
    """Soft-deactivate a personal accounting account."""
    try:
        return deactivate_account(db, account_id)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put(
    "/{account_id}/credit-card-profile",
    response_model=CreditCardProfileResponse,
)
def put_credit_card_profile(
    account_id: int,
    profile_in: CreditCardProfileUpsertRequest,
    db: Session = Depends(get_db),
):
    """Create or update billing-cycle settings for a credit card account."""
    try:
        return upsert_credit_card_profile(db, account_id, profile_in)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidAccountUpdateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
