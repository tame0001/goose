import calendar
import datetime
from decimal import Decimal
import uuid

from sqlmodel import Session, col, select

from app.services.accounting_ledger import record_transaction, validate_ledger_fields
from models import AccountingAccount, AccountingTransaction, RecurringTransaction
from shared.enums import Currency, RecurrenceFrequency, TransactionStatus
from shared.schemas.accounting import (
    RecurringCreateRequest,
    RecurringPostNowRequest,
    RecurringResponse,
    RecurringSyncSummary,
    RecurringUpdateRequest,
    TransactionCreateRequest,
    TransactionResponse,
    UpcomingOccurrence,
)

RENEWAL_ALERT_FREQUENCIES = frozenset(
    {
        RecurrenceFrequency.QUARTERLY,
        RecurrenceFrequency.SEMI_ANNUALLY,
        RecurrenceFrequency.ANNUALLY,
    }
)


class RecurringNotFoundError(LookupError):
    """Raised when a recurring rule ID does not exist."""


class RecurringConflictError(ValueError):
    """Raised when a recurring occurrence has already been posted."""


class RecurringValidationError(ValueError):
    """Raised when recurring rule parameters or state transitions are invalid."""


def _add_months_clamped(
    year: int, month: int, months_to_add: int, anchor_day: int
) -> datetime.date:
    total = (year * 12 + (month - 1)) + months_to_add
    target_year, target_month_zero = divmod(total, 12)
    target_month = target_month_zero + 1
    last_day = calendar.monthrange(target_year, target_month)[1]
    return datetime.date(target_year, target_month, min(anchor_day, last_day))


def advance_due_date(
    current_due: datetime.date,
    frequency: RecurrenceFrequency,
    *,
    day_of_month: int | None = None,
    start_date: datetime.date | None = None,
) -> datetime.date:
    """Advance a recurring rule's due date by one interval with month-end clamping."""
    if frequency == RecurrenceFrequency.DAILY:
        return current_due + datetime.timedelta(days=1)
    if frequency == RecurrenceFrequency.WEEKLY:
        return current_due + datetime.timedelta(days=7)
    if frequency == RecurrenceFrequency.BI_WEEKLY:
        return current_due + datetime.timedelta(days=14)

    anchor_day = day_of_month or (start_date.day if start_date else current_due.day)
    months_map = {
        RecurrenceFrequency.MONTHLY: 1,
        RecurrenceFrequency.QUARTERLY: 3,
        RecurrenceFrequency.SEMI_ANNUALLY: 6,
        RecurrenceFrequency.ANNUALLY: 12,
    }
    return _add_months_clamped(
        current_due.year, current_due.month, months_map[frequency], anchor_day
    )


def calculate_equivalent_costs(
    amount: Decimal, frequency: RecurrenceFrequency
) -> tuple[Decimal, Decimal]:
    """Return normalized (monthly_equivalent_cost, annual_cost) quantized to 2 decimals."""
    annual_multipliers: dict[RecurrenceFrequency, Decimal] = {
        RecurrenceFrequency.DAILY: Decimal("365"),
        RecurrenceFrequency.WEEKLY: Decimal("52"),
        RecurrenceFrequency.BI_WEEKLY: Decimal("26"),
        RecurrenceFrequency.MONTHLY: Decimal("12"),
        RecurrenceFrequency.QUARTERLY: Decimal("4"),
        RecurrenceFrequency.SEMI_ANNUALLY: Decimal("2"),
        RecurrenceFrequency.ANNUALLY: Decimal("1"),
    }
    annual = (amount * annual_multipliers[frequency]).quantize(Decimal("0.01"))
    monthly = (annual / Decimal("12")).quantize(Decimal("0.01"))
    return monthly, annual


def _build_response(
    rule: RecurringTransaction, currency: Currency
) -> RecurringResponse:
    if rule.id is None:
        raise ValueError(f"Recurring rule '{rule.name}' is missing a persisted ID")
    mec, annual = calculate_equivalent_costs(rule.expected_amount, rule.frequency)
    return RecurringResponse(
        id=rule.id,
        account_id=rule.account_id,
        destination_account_id=rule.destination_account_id,
        category_id=rule.category_id,
        name=rule.name,
        expected_amount=rule.expected_amount,
        transaction_type=rule.transaction_type,
        frequency=rule.frequency,
        start_date=rule.start_date,
        end_date=rule.end_date,
        next_due_date=rule.next_due_date,
        day_of_month=rule.day_of_month,
        day_of_week=rule.day_of_week,
        is_subscription=rule.is_subscription,
        auto_post=rule.auto_post,
        is_active=rule.is_active,
        currency=currency,
        monthly_equivalent_cost=mec,
        annual_cost=annual,
    )


def _is_occurrence_posted(
    session: Session, rule_id: int, scheduled_date: datetime.date
) -> bool:
    existing = session.exec(
        select(AccountingTransaction)
        .where(AccountingTransaction.recurring_rule_id == rule_id)
        .where(AccountingTransaction.scheduled_date == scheduled_date)
    ).first()
    return existing is not None


def _advance_rule(rule: RecurringTransaction) -> None:
    next_date = advance_due_date(
        rule.next_due_date,
        rule.frequency,
        day_of_month=rule.day_of_month,
        start_date=rule.start_date,
    )
    rule.next_due_date = next_date
    if rule.end_date is not None and next_date > rule.end_date:
        rule.is_active = False


def list_recurring_rules(
    session: Session,
    *,
    include_inactive: bool = False,
    subscriptions_only: bool = False,
    currency: Currency | None = None,
) -> list[RecurringResponse]:
    """List recurring rules and subscriptions with normalized MEC and annual cost."""
    query = select(RecurringTransaction, col(AccountingAccount.currency)).join(
        AccountingAccount,
        col(RecurringTransaction.account_id) == col(AccountingAccount.id),
    )
    if not include_inactive:
        query = query.where(col(RecurringTransaction.is_active).is_(True))
    if subscriptions_only:
        query = query.where(col(RecurringTransaction.is_subscription).is_(True))
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)
    query = query.order_by(
        col(RecurringTransaction.next_due_date), col(RecurringTransaction.id)
    )
    return [_build_response(rule, curr) for rule, curr in session.exec(query).all()]


def create_recurring_rule(
    session: Session, rule_in: RecurringCreateRequest
) -> RecurringResponse:
    """Validate and persist a new recurring transaction rule."""
    require_active = {rule_in.account_id}
    if rule_in.destination_account_id is not None:
        require_active.add(rule_in.destination_account_id)

    source, _ = validate_ledger_fields(
        session,
        account_id=rule_in.account_id,
        destination_account_id=rule_in.destination_account_id,
        category_id=rule_in.category_id,
        transaction_type=rule_in.transaction_type,
        require_active_accounts=require_active,
    )

    next_due = rule_in.next_due_date or rule_in.start_date
    if rule_in.end_date is not None and next_due > rule_in.end_date:
        raise RecurringValidationError("next_due_date cannot be after end_date")

    day_of_month = rule_in.day_of_month
    day_of_week = rule_in.day_of_week
    if day_of_month is None and rule_in.frequency in {
        RecurrenceFrequency.MONTHLY,
        RecurrenceFrequency.QUARTERLY,
        RecurrenceFrequency.SEMI_ANNUALLY,
        RecurrenceFrequency.ANNUALLY,
    }:
        day_of_month = rule_in.start_date.day
    if day_of_week is None and rule_in.frequency in {
        RecurrenceFrequency.WEEKLY,
        RecurrenceFrequency.BI_WEEKLY,
    }:
        day_of_week = rule_in.start_date.weekday()

    rule = RecurringTransaction(
        account_id=rule_in.account_id,
        destination_account_id=rule_in.destination_account_id,
        category_id=rule_in.category_id,
        name=rule_in.name,
        expected_amount=rule_in.expected_amount,
        transaction_type=rule_in.transaction_type,
        frequency=rule_in.frequency,
        start_date=rule_in.start_date,
        end_date=rule_in.end_date,
        next_due_date=next_due,
        day_of_month=day_of_month,
        day_of_week=day_of_week,
        is_subscription=rule_in.is_subscription,
        auto_post=rule_in.auto_post,
        is_active=True,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return _build_response(rule, source.currency)


def update_recurring_rule(
    session: Session, rule_id: int, rule_in: RecurringUpdateRequest
) -> RecurringResponse:
    """Partially update an existing recurring rule with full invariant validation."""
    rule = session.get(RecurringTransaction, rule_id)
    if rule is None:
        raise RecurringNotFoundError(f"Recurring rule {rule_id} not found")

    updates = rule_in.model_dump(exclude_unset=True)
    for field in (
        "account_id",
        "name",
        "expected_amount",
        "transaction_type",
        "frequency",
        "start_date",
        "next_due_date",
        "is_subscription",
        "auto_post",
        "is_active",
    ):
        if field in updates and updates[field] is None:
            raise RecurringValidationError(f"Field '{field}' cannot be null")

    new_account_id = updates.get("account_id", rule.account_id)
    new_dest_id = (
        updates["destination_account_id"]
        if "destination_account_id" in updates
        else rule.destination_account_id
    )
    new_category_id = (
        updates["category_id"] if "category_id" in updates else rule.category_id
    )
    new_tx_type = updates.get("transaction_type", rule.transaction_type)
    new_start = updates.get("start_date", rule.start_date)
    new_end = updates["end_date"] if "end_date" in updates else rule.end_date
    if new_end is not None and new_end < new_start:
        raise RecurringValidationError("end_date cannot be before start_date")

    require_active: set[int] = set()
    if new_account_id != rule.account_id:
        require_active.add(new_account_id)
    if new_dest_id is not None and new_dest_id != rule.destination_account_id:
        require_active.add(new_dest_id)

    source, _ = validate_ledger_fields(
        session,
        account_id=new_account_id,
        destination_account_id=new_dest_id,
        category_id=new_category_id,
        transaction_type=new_tx_type,
        require_active_accounts=require_active,
    )

    if updates:
        rule.sqlmodel_update(updates)
        session.add(rule)
        session.commit()
        session.refresh(rule)

    return _build_response(rule, source.currency)


def deactivate_recurring_rule(session: Session, rule_id: int) -> RecurringResponse:
    """Soft-deactivate a recurring rule while preserving posted transaction history."""
    rule = session.get(RecurringTransaction, rule_id)
    if rule is None:
        raise RecurringNotFoundError(f"Recurring rule {rule_id} not found")
    source = session.get(AccountingAccount, rule.account_id)
    currency = source.currency if source is not None else Currency.USD

    rule.is_active = False
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return _build_response(rule, currency)


def post_recurring_occurrence(
    session: Session,
    rule_id: int,
    post_in: RecurringPostNowRequest | None = None,
) -> TransactionResponse:
    """Idempotently post one occurrence of a recurring rule and advance next_due_date."""
    rule = session.get(RecurringTransaction, rule_id)
    if rule is None or rule.id is None:
        raise RecurringNotFoundError(f"Recurring rule {rule_id} not found")
    if not rule.is_active:
        raise RecurringValidationError(
            f"Recurring rule '{rule.name}' ({rule_id}) is inactive"
        )

    opts = post_in or RecurringPostNowRequest()
    scheduled_date = opts.scheduled_date or rule.next_due_date
    if _is_occurrence_posted(session, rule.id, scheduled_date):
        raise RecurringConflictError(
            f"Occurrence for '{rule.name}' on {scheduled_date} has already been posted"
        )

    tx_request = TransactionCreateRequest(
        account_id=rule.account_id,
        destination_account_id=rule.destination_account_id,
        category_id=rule.category_id,
        transaction_date=opts.transaction_date or scheduled_date,
        amount=opts.amount_override or rule.expected_amount,
        transaction_type=rule.transaction_type,
        status=opts.status,
        payee=rule.name,
        notes=opts.notes,
    )
    tx_resp = record_transaction(
        session,
        tx_request,
        recurring_rule_id=rule.id,
        scheduled_date=scheduled_date,
        commit=False,
    )
    if scheduled_date == rule.next_due_date:
        _advance_rule(rule)
        session.add(rule)

    session.commit()
    return tx_resp


def sync_due_recurring_rules(
    session: Session, as_of_date: datetime.date | None = None
) -> RecurringSyncSummary:
    """Idempotently auto-post all due auto_post=True recurring occurrences up to as_of_date."""
    cutoff = as_of_date or datetime.date.today()
    rules = list(
        session.exec(
            select(RecurringTransaction)
            .where(col(RecurringTransaction.is_active).is_(True))
            .where(col(RecurringTransaction.auto_post).is_(True))
            .where(RecurringTransaction.next_due_date <= cutoff)
            .order_by(
                col(RecurringTransaction.next_due_date), col(RecurringTransaction.id)
            )
        ).all()
    )

    posted_ids: list[uuid.UUID] = []
    skipped_count = 0

    for rule in rules:
        if rule.id is None:
            continue
        while rule.is_active and rule.next_due_date <= cutoff:
            if rule.end_date is not None and rule.next_due_date > rule.end_date:
                rule.is_active = False
                session.add(rule)
                break

            due_date = rule.next_due_date
            if _is_occurrence_posted(session, rule.id, due_date):
                skipped_count += 1
                _advance_rule(rule)
                session.add(rule)
                continue

            tx_req = TransactionCreateRequest(
                account_id=rule.account_id,
                destination_account_id=rule.destination_account_id,
                category_id=rule.category_id,
                transaction_date=due_date,
                amount=rule.expected_amount,
                transaction_type=rule.transaction_type,
                status=TransactionStatus.CLEARED,
                payee=rule.name,
            )
            tx_resp = record_transaction(
                session,
                tx_req,
                recurring_rule_id=rule.id,
                scheduled_date=due_date,
                commit=False,
            )
            posted_ids.append(tx_resp.id)
            _advance_rule(rule)
            session.add(rule)

    session.commit()
    return RecurringSyncSummary(
        as_of_date=cutoff,
        posted_count=len(posted_ids),
        skipped_count=skipped_count,
        created_transaction_ids=posted_ids,
    )


def get_upcoming_occurrences(
    session: Session,
    *,
    days: int = 30,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
    subscriptions_only: bool = False,
) -> list[UpcomingOccurrence]:
    """Project upcoming (and unposted overdue) recurring occurrences for the next N days."""
    today = as_of_date or datetime.date.today()
    horizon = today + datetime.timedelta(days=days)

    query = (
        select(
            RecurringTransaction,
            col(AccountingAccount.name),
            col(AccountingAccount.currency),
        )
        .join(
            AccountingAccount,
            col(RecurringTransaction.account_id) == col(AccountingAccount.id),
        )
        .where(col(RecurringTransaction.is_active).is_(True))
    )
    if subscriptions_only:
        query = query.where(col(RecurringTransaction.is_subscription).is_(True))
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)

    occurrences: list[UpcomingOccurrence] = []
    for rule, account_name, account_currency in session.exec(query).all():
        if rule.id is None:
            continue
        cursor = rule.next_due_date
        guard = 0
        while cursor <= horizon and guard < 400:
            guard += 1
            if rule.end_date is not None and cursor > rule.end_date:
                break
            if not _is_occurrence_posted(session, rule.id, cursor):
                days_until = (cursor - today).days
                occurrences.append(
                    UpcomingOccurrence(
                        recurring_rule_id=rule.id,
                        name=rule.name,
                        account_id=rule.account_id,
                        account_name=account_name,
                        currency=account_currency,
                        category_id=rule.category_id,
                        transaction_type=rule.transaction_type,
                        frequency=rule.frequency,
                        expected_amount=rule.expected_amount,
                        scheduled_date=cursor,
                        days_until_due=days_until,
                        is_subscription=rule.is_subscription,
                        auto_post=rule.auto_post,
                        is_renewal_alert=(
                            rule.frequency in RENEWAL_ALERT_FREQUENCIES
                            and days_until <= 7
                        ),
                    )
                )
            cursor = advance_due_date(
                cursor,
                rule.frequency,
                day_of_month=rule.day_of_month,
                start_date=rule.start_date,
            )

    occurrences.sort(key=lambda o: (o.scheduled_date, o.recurring_rule_id))
    return occurrences
