import datetime
from decimal import Decimal

from sqlmodel import Session, col, select

from app.services.accounting_ledger import (
    INTEREST_BEARING_ACCOUNT_TYPES,
    LIABILITY_ACCOUNT_TYPES,
    calculate_pending_deltas,
)
from app.services.accounting_projections import (
    compute_next_interest_payout_date,
    estimate_interest_amounts,
    load_current_interest_rates,
    load_due_interest_dates,
)
from models import AccountingAccount, AccountInterestRate, CreditCardProfile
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


class AccountNotFoundError(LookupError):
    """Raised when an accounting account ID does not exist."""


class InterestRateNotFoundError(LookupError):
    """Raised when an account interest rate history record does not exist."""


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


def _validate_account_type_fields(
    account_type: AccountType,
    *,
    has_cycle: bool,
    has_day: bool,
    has_rate: bool,
    has_target: bool = False,
    has_warning: bool = False,
) -> None:
    if (
        has_cycle or has_day or has_rate
    ) and account_type not in INTEREST_BEARING_ACCOUNT_TYPES:
        raise InvalidAccountUpdateError(
            "Interest settings are only supported on checking, savings, and debt accounts"
        )
    if has_target and account_type != AccountType.SAVINGS:
        raise InvalidAccountUpdateError(
            "target_balance is only supported on savings accounts"
        )
    if has_warning and account_type != AccountType.CREDIT_CARD:
        raise InvalidAccountUpdateError(
            "warning_threshold is only supported on credit card accounts"
        )


def build_account_response(
    account: AccountingAccount,
    pending_delta: Decimal = Decimal("0.00"),
    credit_card_profile: CreditCardProfileResponse | None = None,
    current_interest_rate_pct: Decimal | None = None,
    interest_due_date: datetime.date | None = None,
    as_of_date: datetime.date | None = None,
) -> AccountResponse:
    """Convert an AccountingAccount ORM row into an AccountResponse DTO."""
    if account.id is None:
        raise ValueError(f"Account '{account.name}' is missing a persisted ID")
    today = as_of_date or datetime.date.today()
    next_payout_date: datetime.date | None = None
    proj_next: Decimal | None = None
    proj_annual: Decimal | None = None
    if account.account_type in INTEREST_BEARING_ACCOUNT_TYPES:
        next_payout_date = compute_next_interest_payout_date(
            account.interest_payout_cycle, account.interest_payout_day, today
        )
        if current_interest_rate_pct is not None:
            proj_next, proj_annual = estimate_interest_amounts(
                account.current_balance,
                current_interest_rate_pct,
                account.interest_payout_cycle,
            )

    return AccountResponse(
        id=account.id,
        name=account.name,
        account_type=account.account_type,
        institution_name=account.institution_name,
        account_number_last4=account.account_number_last4,
        currency=account.currency,
        safety_buffer=account.safety_buffer,
        target_balance=account.target_balance,
        warning_threshold=account.warning_threshold,
        notes=account.notes,
        interest_payout_cycle=account.interest_payout_cycle,
        interest_payout_day=account.interest_payout_day,
        initial_balance=account.initial_balance,
        current_balance=account.current_balance,
        available_balance=account.current_balance + pending_delta,
        is_active=account.is_active,
        created_at=account.created_at,
        credit_card_profile=credit_card_profile,
        current_interest_rate_pct=current_interest_rate_pct,
        next_interest_payout_date=next_payout_date,
        interest_due_date=interest_due_date,
        projected_next_interest=proj_next,
        projected_annual_interest=proj_annual,
    )


def get_account_by_id(session: Session, account_id: int) -> AccountingAccount | None:
    """Fetch a single accounting account by primary key."""
    return session.get(AccountingAccount, account_id)


def get_account_response(session: Session, account_id: int) -> AccountResponse | None:
    """Fetch a single AccountResponse including available_balance, profile, and interest."""
    account = get_account_by_id(session, account_id)
    if account is None:
        return None
    pending = calculate_pending_deltas(session, [account]).get(
        account_id, Decimal("0.00")
    )
    profile = _load_profiles_by_account_id(session, [account]).get(account_id)
    rate = load_current_interest_rates(session, [account_id]).get(account_id)
    due_date = load_due_interest_dates(
        session, [account], {account_id: rate} if rate is not None else {}
    ).get(account_id)
    return build_account_response(
        account,
        pending_delta=pending,
        credit_card_profile=profile,
        current_interest_rate_pct=rate,
        interest_due_date=due_date,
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
    interest_ids = [
        a.id
        for a in accounts
        if a.id is not None and a.account_type in INTEREST_BEARING_ACCOUNT_TYPES
    ]
    rates = load_current_interest_rates(session, interest_ids)
    due_dates = load_due_interest_dates(session, accounts, rates)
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
            current_interest_rate_pct=(
                rates.get(account.id) if account.id is not None else None
            ),
            interest_due_date=(
                due_dates.get(account.id) if account.id is not None else None
            ),
        )
        for account in accounts
    ]


def create_account(
    session: Session, account_in: AccountCreateRequest
) -> AccountResponse:
    """Create a new accounting account with optional initial interest rate."""
    _validate_account_type_fields(
        account_in.account_type,
        has_cycle=account_in.interest_payout_cycle is not None,
        has_day=account_in.interest_payout_day is not None,
        has_rate=account_in.initial_interest_rate_pct is not None,
        has_target=account_in.target_balance is not None,
        has_warning=account_in.warning_threshold is not None,
    )

    account = AccountingAccount(
        name=account_in.name,
        account_type=account_in.account_type,
        institution_name=account_in.institution_name,
        account_number_last4=account_in.account_number_last4,
        currency=account_in.currency,
        initial_balance=account_in.initial_balance,
        current_balance=account_in.initial_balance,
        safety_buffer=account_in.safety_buffer,
        target_balance=account_in.target_balance,
        warning_threshold=account_in.warning_threshold,
        notes=account_in.notes,
        interest_payout_cycle=account_in.interest_payout_cycle,
        interest_payout_day=account_in.interest_payout_day,
    )
    session.add(account)
    session.flush()

    initial_rate: Decimal | None = None
    if account.id is not None and account_in.initial_interest_rate_pct is not None:
        rate_row = AccountInterestRate(
            account_id=account.id,
            effective_date=datetime.date.today(),
            annual_rate_pct=account_in.initial_interest_rate_pct,
            notes="Initial rate",
        )
        session.add(rate_row)
        initial_rate = account_in.initial_interest_rate_pct

    session.commit()
    session.refresh(account)
    return build_account_response(account, current_interest_rate_pct=initial_rate)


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

    _validate_account_type_fields(
        account.account_type,
        has_cycle=updates.get("interest_payout_cycle") is not None,
        has_day=updates.get("interest_payout_day") is not None,
        has_rate=False,
        has_target=updates.get("target_balance") is not None,
        has_warning=updates.get("warning_threshold") is not None,
    )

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
    rate = load_current_interest_rates(session, [account_id]).get(account_id)
    due_date = load_due_interest_dates(
        session, [account], {account_id: rate} if rate is not None else {}
    ).get(account_id)
    return build_account_response(
        account,
        pending_delta=pending,
        credit_card_profile=profile,
        current_interest_rate_pct=rate,
        interest_due_date=due_date,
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
    rate = load_current_interest_rates(session, [account_id]).get(account_id)
    due_date = load_due_interest_dates(
        session, [account], {account_id: rate} if rate is not None else {}
    ).get(account_id)
    return build_account_response(
        account,
        pending_delta=pending,
        credit_card_profile=profile,
        current_interest_rate_pct=rate,
        interest_due_date=due_date,
    )


def list_account_interest_rates(
    session: Session, account_id: int
) -> list[AccountInterestRateResponse]:
    """List historical interest rate snapshots for an account newest-first."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")
    rows = session.exec(
        select(AccountInterestRate)
        .where(AccountInterestRate.account_id == account_id)
        .order_by(
            col(AccountInterestRate.effective_date).desc(),
            col(AccountInterestRate.id).desc(),
        )
    ).all()
    return [AccountInterestRateResponse.model_validate(row) for row in rows]


def upsert_account_interest_rate(
    session: Session,
    account_id: int,
    rate_in: AccountInterestRateCreateRequest,
) -> AccountInterestRateResponse:
    """Create or update an interest rate snapshot for (account_id, effective_date)."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")
    if account.account_type not in INTEREST_BEARING_ACCOUNT_TYPES:
        raise InvalidAccountUpdateError(
            "Interest rates are only supported on checking, savings, and debt accounts"
        )

    existing = session.exec(
        select(AccountInterestRate)
        .where(AccountInterestRate.account_id == account_id)
        .where(AccountInterestRate.effective_date == rate_in.effective_date)
    ).first()
    if existing is None:
        existing = AccountInterestRate(
            account_id=account_id,
            effective_date=rate_in.effective_date,
            annual_rate_pct=rate_in.annual_rate_pct,
            notes=rate_in.notes,
        )
    else:
        existing.annual_rate_pct = rate_in.annual_rate_pct
        existing.notes = rate_in.notes

    session.add(existing)
    session.commit()
    session.refresh(existing)
    return AccountInterestRateResponse.model_validate(existing)


def delete_account_interest_rate(
    session: Session, account_id: int, rate_id: int
) -> None:
    """Delete a historical interest rate entry belonging to account_id."""
    account = get_account_by_id(session, account_id)
    if account is None:
        raise AccountNotFoundError(f"Account {account_id} not found")
    row = session.get(AccountInterestRate, rate_id)
    if row is None or row.account_id != account_id:
        raise InterestRateNotFoundError(
            f"Interest rate {rate_id} not found for account {account_id}"
        )
    session.delete(row)
    session.commit()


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
