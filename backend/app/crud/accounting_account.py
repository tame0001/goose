from decimal import Decimal

from sqlmodel import Session, col, select

from app.services.accounting_ledger import (
    LIABILITY_ACCOUNT_TYPES,
    calculate_pending_deltas,
)
from models import AccountingAccount, CreditCardProfile
from shared.enums import AccountType, Currency
from shared.schemas.accounting import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
    CreditCardProfileResponse,
    CreditCardProfileUpsertRequest,
)


class AccountNotFoundError(LookupError):
    """Raised when an accounting account ID does not exist."""


class InvalidAccountUpdateError(ValueError):
    """Raised when a partial account update contains an invalid value."""


def _load_profiles_by_account_id(
    session: Session, accounts: list[AccountingAccount]
) -> dict[int, CreditCardProfileResponse]:
    account_ids = [a.id for a in accounts if a.id is not None]
    if not account_ids:
        return {}
    profiles = session.exec(
        select(CreditCardProfile).where(
            col(CreditCardProfile.account_id).in_(account_ids)
        )
    ).all()
    return {p.account_id: CreditCardProfileResponse.model_validate(p) for p in profiles}


def build_account_response(
    account: AccountingAccount,
    pending_delta: Decimal = Decimal("0.00"),
    credit_card_profile: CreditCardProfileResponse | None = None,
) -> AccountResponse:
    """Convert an AccountingAccount ORM row into an AccountResponse DTO."""
    if account.id is None:
        raise ValueError(f"Account '{account.name}' is missing a persisted ID")
    return AccountResponse(
        id=account.id,
        name=account.name,
        account_type=account.account_type,
        institution_name=account.institution_name,
        account_number_last4=account.account_number_last4,
        currency=account.currency,
        safety_buffer=account.safety_buffer,
        initial_balance=account.initial_balance,
        current_balance=account.current_balance,
        available_balance=account.current_balance + pending_delta,
        is_active=account.is_active,
        created_at=account.created_at,
        credit_card_profile=credit_card_profile,
    )


def get_account_by_id(session: Session, account_id: int) -> AccountingAccount | None:
    """Fetch a single accounting account by primary key."""
    return session.get(AccountingAccount, account_id)


def get_account_response(session: Session, account_id: int) -> AccountResponse | None:
    """Fetch a single AccountResponse including dynamic available_balance and profile."""
    account = get_account_by_id(session, account_id)
    if account is None:
        return None
    pending = calculate_pending_deltas(session, [account]).get(
        account_id, Decimal("0.00")
    )
    profile = _load_profiles_by_account_id(session, [account]).get(account_id)
    return build_account_response(
        account, pending_delta=pending, credit_card_profile=profile
    )


def list_accounts(
    session: Session,
    include_inactive: bool = False,
    account_type: AccountType | None = None,
    currency: Currency | None = None,
) -> list[AccountResponse]:
    """List accounting accounts with optional active, type, and currency filters."""
    query = select(AccountingAccount)
    if not include_inactive:
        query = query.where(col(AccountingAccount.is_active).is_(True))
    if account_type is not None:
        query = query.where(AccountingAccount.account_type == account_type)
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)
    query = query.order_by(col(AccountingAccount.id))
    accounts = list(session.exec(query).all())
    pending_deltas = calculate_pending_deltas(session, accounts)
    profiles = _load_profiles_by_account_id(session, accounts)
    return [
        build_account_response(
            account,
            pending_delta=(
                pending_deltas.get(account.id, Decimal("0.00"))
                if account.id is not None
                else Decimal("0.00")
            ),
            credit_card_profile=(
                profiles.get(account.id) if account.id is not None else None
            ),
        )
        for account in accounts
    ]


def create_account(
    session: Session, account_in: AccountCreateRequest
) -> AccountResponse:
    """Create a new accounting account with current_balance initialized."""
    account = AccountingAccount(
        name=account_in.name,
        account_type=account_in.account_type,
        institution_name=account_in.institution_name,
        account_number_last4=account_in.account_number_last4,
        currency=account_in.currency,
        initial_balance=account_in.initial_balance,
        current_balance=account_in.initial_balance,
        safety_buffer=account_in.safety_buffer,
    )
    session.add(account)
    session.commit()
    session.refresh(account)
    return build_account_response(account)


def update_account(
    session: Session, account_id: int, account_in: AccountUpdateRequest
) -> AccountResponse:
    """Partially update an existing accounting account."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")

    updates = account_in.model_dump(exclude_unset=True)
    for field in ("name", "initial_balance", "safety_buffer", "is_active"):
        if field in updates and updates[field] is None:
            raise InvalidAccountUpdateError(f"Field '{field}' cannot be null")

    if updates:
        if "initial_balance" in updates:
            delta = updates["initial_balance"] - account.initial_balance
            account.current_balance = account.current_balance + delta
        account.sqlmodel_update(updates)
        session.add(account)
        session.commit()
        session.refresh(account)

    pending = calculate_pending_deltas(session, [account]).get(
        account_id, Decimal("0.00")
    )
    profile = _load_profiles_by_account_id(session, [account]).get(account_id)
    return build_account_response(
        account, pending_delta=pending, credit_card_profile=profile
    )


def deactivate_account(session: Session, account_id: int) -> AccountResponse:
    """Soft-deactivate an accounting account by setting is_active=False."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")

    account.is_active = False
    session.add(account)
    session.commit()
    session.refresh(account)
    pending = calculate_pending_deltas(session, [account]).get(
        account_id, Decimal("0.00")
    )
    profile = _load_profiles_by_account_id(session, [account]).get(account_id)
    return build_account_response(
        account, pending_delta=pending, credit_card_profile=profile
    )


def upsert_credit_card_profile(
    session: Session,
    account_id: int,
    profile_in: CreditCardProfileUpsertRequest,
) -> CreditCardProfileResponse:
    """Create or update a CreditCardProfile for a credit_card account."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")
    if account.account_type != AccountType.CREDIT_CARD:
        raise InvalidAccountUpdateError(
            f"Account '{account.name}' ({account_id}) is not a credit card account"
        )

    if profile_in.payment_account_id is not None:
        if profile_in.payment_account_id == account_id:
            raise InvalidAccountUpdateError(
                "payment_account_id must differ from the credit card account_id"
            )
        pay_acct = get_account_by_id(session, profile_in.payment_account_id)
        if pay_acct is None:
            raise AccountNotFoundError(
                f"Payment account {profile_in.payment_account_id} not found"
            )
        if not pay_acct.is_active:
            raise InvalidAccountUpdateError(
                f"Payment account '{pay_acct.name}' is inactive"
            )
        if pay_acct.account_type in LIABILITY_ACCOUNT_TYPES:
            raise InvalidAccountUpdateError(
                f"Payment account '{pay_acct.name}' must be a depository/asset account"
            )
        if pay_acct.currency != account.currency:
            raise InvalidAccountUpdateError(
                f"Payment account currency ({pay_acct.currency.value}) must match "
                f"card currency ({account.currency.value})"
            )

    profile = session.exec(
        select(CreditCardProfile).where(CreditCardProfile.account_id == account_id)
    ).first()
    if profile is None:
        profile = CreditCardProfile(
            account_id=account_id,
            payment_account_id=profile_in.payment_account_id,
            statement_close_day=profile_in.statement_close_day,
            payment_due_day=profile_in.payment_due_day,
            credit_limit=profile_in.credit_limit,
            apr_percentage=profile_in.apr_percentage,
            payment_strategy=profile_in.payment_strategy,
            fixed_payment_amount=profile_in.fixed_payment_amount,
            min_payment_pct=profile_in.min_payment_pct,
            min_payment_floor=profile_in.min_payment_floor,
        )
    else:
        profile.sqlmodel_update(profile_in.model_dump())

    session.add(profile)
    session.commit()
    session.refresh(profile)
    return CreditCardProfileResponse.model_validate(profile)
