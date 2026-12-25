from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.crud.accounting_account import (
    AccountNotFoundError,
    InterestRateNotFoundError,
    InvalidAccountUpdateError,
    create_account,
    deactivate_account,
    delete_account_interest_rate,
    get_account_response,
    list_account_interest_rates,
    list_accounts,
    update_account,
    upsert_account_interest_rate,
    upsert_credit_card_profile,
)
from shared.enums import AccountType, Currency
from shared.schemas.accounting import (
    AccountCreateRequest,
    AccountInterestRateCreateRequest,
    AccountInterestRateResponse,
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
    try:
        return create_account(db, account_in)
    except InvalidAccountUpdateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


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


@router.get(
    "/{account_id}/interest-rates",
    response_model=list[AccountInterestRateResponse],
)
def read_account_interest_rates(account_id: int, db: Session = Depends(get_db)):
    """List historical annual interest rates for a checking or savings account."""
    try:
        return list_account_interest_rates(db, account_id)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/{account_id}/interest-rates",
    response_model=AccountInterestRateResponse,
    status_code=201,
)
def add_account_interest_rate(
    account_id: int,
    rate_in: AccountInterestRateCreateRequest,
    db: Session = Depends(get_db),
):
    """Create or update an interest rate snapshot for an account effective date."""
    try:
        return upsert_account_interest_rate(db, account_id, rate_in)
    except AccountNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidAccountUpdateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{account_id}/interest-rates/{rate_id}", status_code=204)
def remove_account_interest_rate(
    account_id: int,
    rate_id: int,
    db: Session = Depends(get_db),
):
    """Delete an interest rate snapshot for an account."""
    try:
        delete_account_interest_rate(db, account_id, rate_id)
    except (AccountNotFoundError, InterestRateNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
