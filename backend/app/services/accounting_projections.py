import calendar
import datetime
from decimal import Decimal

from sqlmodel import Session, col, or_, select

from app.services.accounting_ledger import (
    CLEARED_STATUSES,
    INTEREST_BEARING_ACCOUNT_TYPES,
    LIABILITY_ACCOUNT_TYPES,
    LIQUID_CASH_ACCOUNT_TYPES,
    calculate_pending_deltas,
    compute_balance_delta,
)
from app.services.accounting_recurring import advance_due_date
from models import (
    AccountingAccount,
    AccountingCategory,
    AccountInterestRate,
    AccountingTransaction,
    CreditCardProfile,
    RecurringTransaction,
)
from shared.enums import (
    AccountType,
    Currency,
    InterestPayoutCycle,
    PaymentStrategy,
    TransactionStatus,
    TransactionType,
)
from shared.schemas.accounting import (
    AccountLiquiditySnapshot,
    CashFlowEventItem,
    CashFlowForecastResponse,
    CreditCardBillProjection,
    CreditCardCycleBill,
    CurrencyLiquiditySummary,
    DailyCashFlowPoint,
    LiquidCashTrendEvent,
    LiquidCashTrendPoint,
    LiquidCashTrendResponse,
    LiquiditySummaryResponse,
)

ZERO = Decimal("0.00")
HIGH_UTILIZATION_THRESHOLD = 30.0
LIABILITY_HORIZONS: tuple[int, ...] = (30, 90, 365)
FULL_CC_DEBT_HORIZON_THRESHOLD = 60
INTEREST_DUE_LOOKBACK_DAYS = 14

INTEREST_CYCLE_MONTHS: dict[InterestPayoutCycle, tuple[int, ...]] = {
    InterestPayoutCycle.MONTHLY: tuple(range(1, 13)),
    InterestPayoutCycle.QUARTERLY: (3, 6, 9, 12),
    InterestPayoutCycle.SEMI_ANNUALLY: (6, 12),
    InterestPayoutCycle.ANNUALLY: (12,),
}
INTEREST_PERIODS_PER_YEAR: dict[InterestPayoutCycle, int] = {
    InterestPayoutCycle.MONTHLY: 12,
    InterestPayoutCycle.QUARTERLY: 4,
    InterestPayoutCycle.SEMI_ANNUALLY: 2,
    InterestPayoutCycle.ANNUALLY: 1,
}


def compute_interest_payout_dates(
    cycle: InterestPayoutCycle,
    payout_day: int | None,
    start_date: datetime.date,
    end_date: datetime.date,
) -> list[datetime.date]:
    """Return interest payout dates in [start_date, end_date], clamping day to month end."""
    if start_date > end_date:
        return []
    months = INTEREST_CYCLE_MONTHS[cycle]
    target_day = payout_day if payout_day is not None else 31
    dates: list[datetime.date] = []
    for year in range(start_date.year, end_date.year + 1):
        for month in months:
            dt = clamped_date(year, month, target_day)
            if start_date <= dt <= end_date:
                dates.append(dt)
    return dates


def compute_next_interest_payout_date(
    cycle: InterestPayoutCycle | None,
    payout_day: int | None,
    as_of_date: datetime.date,
) -> datetime.date | None:
    """Return the first interest payout date on or after as_of_date."""
    if cycle is None:
        return None
    end_date = as_of_date + datetime.timedelta(days=400)
    dates = compute_interest_payout_dates(cycle, payout_day, as_of_date, end_date)
    return dates[0] if dates else None


def estimate_interest_amounts(
    balance: Decimal,
    annual_rate_pct: Decimal,
    cycle: InterestPayoutCycle | None,
) -> tuple[Decimal | None, Decimal]:
    """Return (per_period_interest, annual_interest) quantized to 0.01."""
    if balance <= ZERO or annual_rate_pct <= ZERO:
        return (ZERO if cycle is not None else None), ZERO
    annual = (balance * annual_rate_pct / Decimal("100")).quantize(Decimal("0.01"))
    if cycle is None:
        return None, annual
    periods = INTEREST_PERIODS_PER_YEAR[cycle]
    per_period = (annual / Decimal(periods)).quantize(Decimal("0.01"))
    return per_period, annual


def load_current_interest_rates(
    session: Session,
    account_ids: list[int],
    as_of_date: datetime.date | None = None,
) -> dict[int, Decimal]:
    """Batch-load the latest effective annual_rate_pct <= as_of_date per account."""
    if not account_ids:
        return {}
    today = as_of_date or datetime.date.today()
    rows = session.exec(
        select(AccountInterestRate)
        .where(col(AccountInterestRate.account_id).in_(account_ids))
        .where(AccountInterestRate.effective_date <= today)
        .order_by(
            col(AccountInterestRate.account_id),
            col(AccountInterestRate.effective_date).desc(),
            col(AccountInterestRate.id).desc(),
        )
    ).all()
    latest_by_acct: dict[int, Decimal] = {}
    for row in rows:
        if row.account_id not in latest_by_acct:
            latest_by_acct[row.account_id] = row.annual_rate_pct
    return latest_by_acct


def load_due_interest_dates(
    session: Session,
    accounts: list[AccountingAccount],
    current_rates: dict[int, Decimal],
    as_of_date: datetime.date | None = None,
    lookback_days: int = INTEREST_DUE_LOOKBACK_DAYS,
) -> dict[int, datetime.date]:
    """Return {account_id: due_date} for active checking/savings due within lookback_days with no recorded interest income."""
    today = as_of_date or datetime.date.today()
    window_start = today - datetime.timedelta(days=lookback_days)
    due_candidates: dict[int, datetime.date] = {}

    for acct in accounts:
        if (
            acct.id is None
            or not acct.is_active
            or acct.account_type not in (AccountType.CHECKING, AccountType.SAVINGS)
            or acct.interest_payout_cycle is None
        ):
            continue
        if current_rates.get(acct.id, ZERO) <= ZERO:
            continue
        payouts = compute_interest_payout_dates(
            acct.interest_payout_cycle, acct.interest_payout_day, window_start, today
        )
        if payouts:
            due_candidates[acct.id] = payouts[-1]

    if not due_candidates:
        return {}

    min_query_date = min(due_candidates.values()) - datetime.timedelta(days=3)
    income_txs = list(
        session.exec(
            select(AccountingTransaction)
            .where(AccountingTransaction.transaction_type == TransactionType.INCOME)
            .where(col(AccountingTransaction.account_id).in_(list(due_candidates)))
            .where(AccountingTransaction.transaction_date >= min_query_date)
            .where(AccountingTransaction.transaction_date <= today)
        ).all()
    )
    if not income_txs:
        return due_candidates

    cat_ids = {tx.category_id for tx in income_txs if tx.category_id is not None}
    cat_names: dict[int, str] = {}
    if cat_ids:
        cats = session.exec(
            select(AccountingCategory).where(
                col(AccountingCategory.id).in_(list(cat_ids))
            )
        ).all()
        cat_names = {c.id: c.name.lower() for c in cats if c.id is not None}

    recorded_ids: set[int] = set()
    for tx in income_txs:
        due_date = due_candidates.get(tx.account_id)
        if due_date is None or tx.transaction_date < due_date - datetime.timedelta(
            days=3
        ):
            continue
        cat_label = cat_names.get(tx.category_id, "") if tx.category_id else ""
        if "interest" in cat_label or "interest" in tx.payee.lower():
            recorded_ids.add(tx.account_id)

    return {
        acct_id: d
        for acct_id, d in due_candidates.items()
        if acct_id not in recorded_ids
    }


class ProjectionAccountNotFoundError(LookupError):
    """Raised when an account referenced by a projection does not exist."""


class ProjectionValidationError(ValueError):
    """Raised when a projection request targets an unsupported account."""


def _shift_month(year: int, month: int, delta_months: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    target_year, target_month_zero = divmod(total, 12)
    return target_year, target_month_zero + 1


def clamped_date(year: int, month: int, day: int) -> datetime.date:
    """Return a valid calendar date clamping day to the month's last day."""
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(day, last_day))


def compute_payment_due_date(
    statement_close_date: datetime.date,
    statement_close_day: int,
    payment_due_day: int,
) -> datetime.date:
    """Return the payment due date corresponding to a statement closing date."""
    if payment_due_day > statement_close_day:
        return clamped_date(
            statement_close_date.year, statement_close_date.month, payment_due_day
        )
    next_y, next_m = _shift_month(
        statement_close_date.year, statement_close_date.month, 1
    )
    return clamped_date(next_y, next_m, payment_due_day)


def resolve_billing_cycles(
    as_of_date: datetime.date, statement_close_day: int
) -> tuple[tuple[datetime.date, datetime.date], tuple[datetime.date, datetime.date]]:
    """Return ((closed_start, closed_end), (open_start, open_end)) for as_of_date."""
    close_this_month = clamped_date(
        as_of_date.year, as_of_date.month, statement_close_day
    )
    if as_of_date <= close_this_month:
        open_end = close_this_month
        prev_y, prev_m = _shift_month(as_of_date.year, as_of_date.month, -1)
        closed_end = clamped_date(prev_y, prev_m, statement_close_day)
        prev2_y, prev2_m = _shift_month(as_of_date.year, as_of_date.month, -2)
        prev2_close = clamped_date(prev2_y, prev2_m, statement_close_day)
    else:
        closed_end = close_this_month
        next_y, next_m = _shift_month(as_of_date.year, as_of_date.month, 1)
        open_end = clamped_date(next_y, next_m, statement_close_day)
        prev_y, prev_m = _shift_month(as_of_date.year, as_of_date.month, -1)
        prev2_close = clamped_date(prev_y, prev_m, statement_close_day)

    closed_start = prev2_close + datetime.timedelta(days=1)
    open_start = closed_end + datetime.timedelta(days=1)
    return (closed_start, closed_end), (open_start, open_end)


def apply_payment_strategy(
    statement_balance: Decimal, profile: CreditCardProfile
) -> Decimal:
    """Apply the card's payment strategy to compute the projected payment outflow."""
    if statement_balance <= ZERO:
        return ZERO
    if profile.payment_strategy == PaymentStrategy.MINIMUM_PAYMENT:
        pct_amount = (
            statement_balance * profile.min_payment_pct / Decimal("100")
        ).quantize(Decimal("0.01"))
        return min(statement_balance, max(profile.min_payment_floor, pct_amount))
    if (
        profile.payment_strategy == PaymentStrategy.FIXED_AMOUNT
        and profile.fixed_payment_amount is not None
    ):
        return min(statement_balance, profile.fixed_payment_amount)
    return statement_balance


def _sum_charges_and_refunds(
    txs: list[AccountingTransaction],
    start_date: datetime.date,
    end_date: datetime.date,
) -> tuple[Decimal, Decimal]:
    charges = ZERO
    refunds = ZERO
    for tx in txs:
        if start_date <= tx.transaction_date <= end_date:
            if tx.transaction_type == TransactionType.EXPENSE:
                charges += tx.amount
            elif tx.transaction_type == TransactionType.INCOME:
                refunds += tx.amount
    return charges, refunds


def _upcoming_card_recurring(
    rules: list[RecurringTransaction],
    posted_keys: set[tuple[int, datetime.date]],
    after_date: datetime.date,
    end_date: datetime.date,
) -> Decimal:
    total = ZERO
    for rule in rules:
        if rule.id is None or rule.transaction_type != TransactionType.EXPENSE:
            continue
        cursor = rule.next_due_date
        guard = 0
        while cursor <= end_date and guard < 400:
            guard += 1
            if rule.end_date is not None and cursor > rule.end_date:
                break
            if cursor > after_date and (rule.id, cursor) not in posted_keys:
                total += rule.expected_amount
            cursor = advance_due_date(
                cursor,
                rule.frequency,
                day_of_month=rule.day_of_month,
                start_date=rule.start_date,
            )
    return total


def project_credit_card_bills(
    session: Session,
    *,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
) -> list[CreditCardBillProjection]:
    """Project closed unpaid and open-cycle credit card payments for active cards."""
    today = as_of_date or datetime.date.today()

    query = (
        select(AccountingAccount, CreditCardProfile)
        .join(
            CreditCardProfile,
            col(CreditCardProfile.account_id) == col(AccountingAccount.id),
        )
        .where(col(AccountingAccount.is_active).is_(True))
        .where(AccountingAccount.account_type == AccountType.CREDIT_CARD)
        .order_by(col(AccountingAccount.id))
    )
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)

    card_pairs = list(session.exec(query).all())
    if not card_pairs:
        return []

    card_ids = [card.id for card, _ in card_pairs if card.id is not None]
    pending_deltas = calculate_pending_deltas(session, [card for card, _ in card_pairs])
    pay_account_ids = {
        profile.payment_account_id
        for _, profile in card_pairs
        if profile.payment_account_id is not None
    }
    pay_account_names: dict[int, str] = {}
    if pay_account_ids:
        pay_accounts = session.exec(
            select(AccountingAccount).where(
                col(AccountingAccount.id).in_(list(pay_account_ids))
            )
        ).all()
        pay_account_names = {a.id: a.name for a in pay_accounts if a.id is not None}

    card_txs = list(
        session.exec(
            select(AccountingTransaction).where(
                col(AccountingTransaction.account_id).in_(card_ids)
            )
        ).all()
    )
    txs_by_card: dict[int, list[AccountingTransaction]] = {}
    posted_keys_by_card: dict[int, set[tuple[int, datetime.date]]] = {}
    for tx in card_txs:
        txs_by_card.setdefault(tx.account_id, []).append(tx)
        if tx.recurring_rule_id is not None and tx.scheduled_date is not None:
            posted_keys_by_card.setdefault(tx.account_id, set()).add(
                (tx.recurring_rule_id, tx.scheduled_date)
            )

    incoming_payments = list(
        session.exec(
            select(AccountingTransaction)
            .where(AccountingTransaction.transaction_type == TransactionType.TRANSFER)
            .where(col(AccountingTransaction.destination_account_id).in_(card_ids))
        ).all()
    )
    payments_by_card: dict[int, list[AccountingTransaction]] = {}
    for pay in incoming_payments:
        if pay.destination_account_id is not None:
            payments_by_card.setdefault(pay.destination_account_id, []).append(pay)

    card_rules = list(
        session.exec(
            select(RecurringTransaction)
            .where(col(RecurringTransaction.is_active).is_(True))
            .where(col(RecurringTransaction.account_id).in_(card_ids))
        ).all()
    )
    rules_by_card: dict[int, list[RecurringTransaction]] = {}
    for rule in card_rules:
        rules_by_card.setdefault(rule.account_id, []).append(rule)

    projections: list[CreditCardBillProjection] = []
    for card, profile in card_pairs:
        if card.id is None:
            continue
        txs = txs_by_card.get(card.id, [])
        payments = payments_by_card.get(card.id, [])
        rules = rules_by_card.get(card.id, [])
        posted_keys = posted_keys_by_card.get(card.id, set())

        (closed_start, closed_end), (open_start, open_end) = resolve_billing_cycles(
            today, profile.statement_close_day
        )

        # Infer any unpaid prior/opening balance carried into the cycle from before closed_end
        post_close_cleared_net = sum(
            (
                -tx.amount
                if tx.transaction_type == TransactionType.INCOME
                else tx.amount
                for tx in txs
                if tx.transaction_date > closed_end and tx.status in CLEARED_STATUSES
            ),
            ZERO,
        )
        pending_post_close_payments = sum(
            (
                p.amount
                for p in payments
                if closed_end < p.transaction_date <= today
                and p.status == TransactionStatus.PENDING
            ),
            ZERO,
        )
        prior_unpaid = max(
            ZERO,
            card.current_balance - post_close_cleared_net - pending_post_close_payments,
        )

        bills: list[CreditCardCycleBill] = []

        # 1. Closed unpaid cycle (subtract payments posted after statement close)
        closed_due = compute_payment_due_date(
            closed_end, profile.statement_close_day, profile.payment_due_day
        )
        if closed_due >= today:
            c_charges, c_refunds = _sum_charges_and_refunds(
                txs, closed_start, closed_end
            )
            c_payments = sum(
                (
                    p.amount
                    for p in payments
                    if closed_end < p.transaction_date <= today
                ),
                ZERO,
            )
            closed_tx_unpaid = max(ZERO, c_charges - c_refunds - c_payments)
            closed_unpaid = max(closed_tx_unpaid, prior_unpaid)
            if closed_unpaid > ZERO:
                bills.append(
                    CreditCardCycleBill(
                        cycle_status="closed",
                        statement_start_date=closed_start,
                        statement_close_date=closed_end,
                        payment_due_date=closed_due,
                        posted_charges=c_charges,
                        refunds_and_credits=c_refunds,
                        payments_applied=c_payments,
                        upcoming_recurring_charges=ZERO,
                        statement_balance=closed_unpaid,
                        projected_payment_amount=apply_payment_strategy(
                            closed_unpaid, profile
                        ),
                    )
                )

        # 2. Active open cycle
        open_due = compute_payment_due_date(
            open_end, profile.statement_close_day, profile.payment_due_day
        )
        o_charges, o_refunds = _sum_charges_and_refunds(txs, open_start, today)
        upcoming_rec = _upcoming_card_recurring(rules, posted_keys, today, open_end)
        carried_into_open = prior_unpaid if closed_due < today else ZERO
        open_balance = max(
            ZERO, carried_into_open + o_charges - o_refunds + upcoming_rec
        )
        bills.append(
            CreditCardCycleBill(
                cycle_status="open",
                statement_start_date=open_start,
                statement_close_date=open_end,
                payment_due_date=open_due,
                posted_charges=o_charges,
                refunds_and_credits=o_refunds,
                payments_applied=ZERO,
                upcoming_recurring_charges=upcoming_rec,
                statement_balance=open_balance,
                projected_payment_amount=apply_payment_strategy(open_balance, profile),
            )
        )

        total_debt = card.current_balance + pending_deltas.get(card.id, ZERO)
        util_pct: float | None = None
        is_high = False
        if profile.credit_limit is not None and profile.credit_limit > ZERO:
            util_pct = round(
                float((total_debt / profile.credit_limit) * Decimal("100")),
                2,
            )
            is_high = util_pct >= HIGH_UTILIZATION_THRESHOLD

        projections.append(
            CreditCardBillProjection(
                account_id=card.id,
                account_name=card.name,
                currency=card.currency,
                payment_account_id=profile.payment_account_id,
                payment_account_name=(
                    pay_account_names.get(profile.payment_account_id)
                    if profile.payment_account_id is not None
                    else None
                ),
                payment_strategy=profile.payment_strategy,
                current_balance=total_debt,
                credit_limit=profile.credit_limit,
                utilization_pct=util_pct,
                is_high_utilization=is_high,
                bills=bills,
            )
        )

    return projections


def simulate_account_cash_flow(
    session: Session,
    account_id: int,
    *,
    days: int = 60,
    as_of_date: datetime.date | None = None,
) -> CashFlowForecastResponse:
    """Simulate daily balance trajectory combining recurring rules and credit card bills."""
    account = session.get(AccountingAccount, account_id)
    if account is None or account.id is None:
        raise ProjectionAccountNotFoundError(f"Account {account_id} not found")
    if not account.is_active:
        raise ProjectionValidationError(
            "Cannot simulate cash flow for an inactive account"
        )
    if account.account_type in LIABILITY_ACCOUNT_TYPES:
        raise ProjectionValidationError(
            "Cash flow simulation is only supported for depository/asset accounts"
        )

    today = as_of_date or datetime.date.today()
    sim_end = today + datetime.timedelta(days=days)
    end_date = sim_end

    pending_deltas = calculate_pending_deltas(session, [account])
    starting_available = account.current_balance + pending_deltas.get(account.id, ZERO)

    linked_cc_ids = {
        row
        for row in session.exec(
            select(CreditCardProfile.account_id).where(
                CreditCardProfile.payment_account_id == account.id
            )
        ).all()
    }

    rules = list(
        session.exec(
            select(RecurringTransaction)
            .where(col(RecurringTransaction.is_active).is_(True))
            .where(
                or_(
                    RecurringTransaction.account_id == account.id,
                    RecurringTransaction.destination_account_id == account.id,
                )
            )
        ).all()
    )
    rule_ids = [r.id for r in rules if r.id is not None]
    posted_keys: set[tuple[int, datetime.date]] = set()
    if rule_ids:
        posted_rows = session.exec(
            select(
                col(AccountingTransaction.recurring_rule_id),
                col(AccountingTransaction.scheduled_date),
            )
            .where(col(AccountingTransaction.recurring_rule_id).in_(rule_ids))
            .where(col(AccountingTransaction.scheduled_date).is_not(None))
        ).all()
        posted_keys = {
            (r_id, s_date)
            for r_id, s_date in posted_rows
            if r_id is not None and s_date is not None
        }

    events_by_date: dict[datetime.date, list[CashFlowEventItem]] = {}

    for rule in rules:
        if rule.id is None:
            continue
        cursor = rule.next_due_date
        guard = 0
        while cursor <= sim_end and guard < 400:
            guard += 1
            if rule.end_date is not None and cursor > rule.end_date:
                break
            if cursor >= today and (rule.id, cursor) not in posted_keys:
                event: CashFlowEventItem | None = None
                if (
                    rule.transaction_type == TransactionType.EXPENSE
                    and rule.account_id == account.id
                ):
                    event = CashFlowEventItem(
                        label=rule.name,
                        event_type="recurring_expense",
                        amount=rule.expected_amount,
                        signed_delta=-rule.expected_amount,
                        source_id=rule.id,
                    )
                elif (
                    rule.transaction_type == TransactionType.INCOME
                    and rule.account_id == account.id
                ):
                    event = CashFlowEventItem(
                        label=rule.name,
                        event_type="recurring_income",
                        amount=rule.expected_amount,
                        signed_delta=rule.expected_amount,
                        source_id=rule.id,
                    )
                elif rule.transaction_type == TransactionType.TRANSFER:
                    if rule.account_id == account.id:
                        if rule.destination_account_id not in linked_cc_ids:
                            event = CashFlowEventItem(
                                label=rule.name,
                                event_type="recurring_transfer_out",
                                amount=rule.expected_amount,
                                signed_delta=-rule.expected_amount,
                                source_id=rule.id,
                            )
                    elif rule.destination_account_id == account.id:
                        event = CashFlowEventItem(
                            label=rule.name,
                            event_type="recurring_transfer_in",
                            amount=rule.expected_amount,
                            signed_delta=rule.expected_amount,
                            source_id=rule.id,
                        )
                if event is not None:
                    events_by_date.setdefault(cursor, []).append(event)
            cursor = advance_due_date(
                cursor,
                rule.frequency,
                day_of_month=rule.day_of_month,
                start_date=rule.start_date,
            )

    cc_projections = project_credit_card_bills(
        session,
        as_of_date=today,
        currency=account.currency,
    )
    for proj in cc_projections:
        if proj.payment_account_id != account.id:
            continue
        for bill in proj.bills:
            if (
                bill.projected_payment_amount > ZERO
                and today <= bill.payment_due_date <= sim_end
            ):
                cycle_label = "Closed" if bill.cycle_status == "closed" else "Open"
                events_by_date.setdefault(bill.payment_due_date, []).append(
                    CashFlowEventItem(
                        label=f"{proj.account_name} ({cycle_label} Statement)",
                        event_type="credit_card_payment",
                        amount=bill.projected_payment_amount,
                        signed_delta=-bill.projected_payment_amount,
                        source_id=proj.account_id,
                    )
                )

    full_timeline: list[DailyCashFlowPoint] = []
    running = starting_available
    for offset in range(days + 1):
        day = today + datetime.timedelta(days=offset)
        day_events = events_by_date.get(day, [])
        inflows = sum(
            (ev.amount for ev in day_events if ev.signed_delta > ZERO),
            ZERO,
        )
        outflows = sum(
            (ev.amount for ev in day_events if ev.signed_delta < ZERO),
            ZERO,
        )
        ending = running + inflows - outflows
        full_timeline.append(
            DailyCashFlowPoint(
                date=day,
                starting_balance=running,
                inflows=inflows,
                outflows=outflows,
                ending_balance=ending,
                below_safety_buffer=ending < account.safety_buffer,
                below_zero=ending < ZERO,
                events=day_events,
            )
        )
        running = ending

    min_point = min(full_timeline, key=lambda pt: (pt.ending_balance, pt.date))

    return CashFlowForecastResponse(
        account_id=account.id,
        account_name=account.name,
        currency=account.currency,
        start_date=today,
        end_date=end_date,
        days=days,
        starting_available_balance=starting_available,
        safety_buffer=account.safety_buffer,
        min_projected_balance=min_point.ending_balance,
        min_projected_date=min_point.date,
        has_overdraft_risk=any(pt.below_zero for pt in full_timeline),
        has_low_balance_risk=any(pt.below_safety_buffer for pt in full_timeline),
        timeline=full_timeline,
    )


def calculate_cash_ratio(liquid_cash: Decimal, liability: Decimal) -> float | None:
    """Return liquid cash / liability rounded to 2 decimals, or None if liability <= 0."""
    if liability <= ZERO:
        return None
    return round(float(liquid_cash / liability), 2)


def _calculate_upcoming_liabilities(
    session: Session,
    currency: Currency,
    curr_accounts: list[AccountingAccount],
    pending_deltas: dict[int, Decimal],
    today: datetime.date,
    horizons: tuple[int, ...] = LIABILITY_HORIZONS,
) -> tuple[Decimal, dict[int, Decimal]]:
    """Return (total_cc_debt, {horizon_days: total_liability}) for one currency."""
    sorted_horizons = sorted(set(horizons))
    horizon_ends = {h: today + datetime.timedelta(days=h) for h in sorted_horizons}
    max_horizon = sorted_horizons[-1]
    max_end = horizon_ends[max_horizon]
    loop_guard = max_horizon + 100

    depository_ids: set[int] = set()
    cc_accounts: list[AccountingAccount] = []
    cc_ids: set[int] = set()
    total_cc_debt = ZERO

    for acct in curr_accounts:
        if acct.id is None:
            continue
        if acct.account_type == AccountType.CREDIT_CARD:
            cc_accounts.append(acct)
            cc_ids.add(acct.id)
            total_cc_debt += acct.current_balance + pending_deltas.get(acct.id, ZERO)
        elif acct.account_type in LIQUID_CASH_ACCOUNT_TYPES:
            depository_ids.add(acct.id)

    short_horizons = [h for h in sorted_horizons if h < FULL_CC_DEBT_HORIZON_THRESHOLD]
    cc_due_by_horizon: dict[int, Decimal] = {h: ZERO for h in short_horizons}
    if cc_accounts and short_horizons:
        cc_projections = project_credit_card_bills(
            session, as_of_date=today, currency=currency
        )
        profiled_ids = {proj.account_id for proj in cc_projections}
        for proj in cc_projections:
            for bill in proj.bills:
                if bill.projected_payment_amount <= ZERO:
                    continue
                for h in short_horizons:
                    if today <= bill.payment_due_date <= horizon_ends[h]:
                        cc_due_by_horizon[h] += bill.projected_payment_amount
        for acct in cc_accounts:
            if acct.id is not None and acct.id not in profiled_ids:
                fallback = max(
                    ZERO, acct.current_balance + pending_deltas.get(acct.id, ZERO)
                )
                for h in short_horizons:
                    cc_due_by_horizon[h] += fallback

    recurring_by_horizon: dict[int, Decimal] = {h: ZERO for h in sorted_horizons}
    target_account_ids = list(depository_ids | cc_ids)
    if target_account_ids:
        rules = list(
            session.exec(
                select(RecurringTransaction)
                .where(col(RecurringTransaction.is_active).is_(True))
                .where(RecurringTransaction.transaction_type == TransactionType.EXPENSE)
                .where(col(RecurringTransaction.account_id).in_(target_account_ids))
            ).all()
        )
        rule_ids = [r.id for r in rules if r.id is not None]
        posted_keys: set[tuple[int, datetime.date]] = set()
        if rule_ids:
            posted_rows = session.exec(
                select(
                    col(AccountingTransaction.recurring_rule_id),
                    col(AccountingTransaction.scheduled_date),
                )
                .where(col(AccountingTransaction.recurring_rule_id).in_(rule_ids))
                .where(col(AccountingTransaction.scheduled_date).is_not(None))
            ).all()
            posted_keys = {
                (r_id, s_date)
                for r_id, s_date in posted_rows
                if r_id is not None and s_date is not None
            }

        for rule in rules:
            if rule.id is None:
                continue
            is_depository = rule.account_id in depository_ids
            cursor = rule.next_due_date
            guard = 0
            while cursor <= max_end and guard < loop_guard:
                guard += 1
                if rule.end_date is not None and cursor > rule.end_date:
                    break
                if cursor >= today and (rule.id, cursor) not in posted_keys:
                    for h in sorted_horizons:
                        if cursor <= horizon_ends[h] and (
                            h >= FULL_CC_DEBT_HORIZON_THRESHOLD or is_depository
                        ):
                            recurring_by_horizon[h] += rule.expected_amount
                cursor = advance_due_date(
                    cursor,
                    rule.frequency,
                    day_of_month=rule.day_of_month,
                    start_date=rule.start_date,
                )

    liabilities: dict[int, Decimal] = {}
    for h in sorted_horizons:
        if h < FULL_CC_DEBT_HORIZON_THRESHOLD:
            liabilities[h] = cc_due_by_horizon[h] + recurring_by_horizon[h]
        else:
            liabilities[h] = max(ZERO, total_cc_debt) + recurring_by_horizon[h]

    return total_cc_debt, liabilities


def get_liquidity_summary(
    session: Session,
    *,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
) -> LiquiditySummaryResponse:
    """Aggregate liquid cash, 30d/90d/365d liabilities, and cash ratios per currency."""
    today = as_of_date or datetime.date.today()

    query = (
        select(AccountingAccount)
        .where(col(AccountingAccount.is_active).is_(True))
        .order_by(col(AccountingAccount.id))
    )
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)

    accounts = list(session.exec(query).all())
    pending_deltas = calculate_pending_deltas(session, accounts)
    by_currency: dict[Currency, list[AccountingAccount]] = {}
    for acct in accounts:
        by_currency.setdefault(acct.currency, []).append(acct)

    summaries: list[CurrencyLiquiditySummary] = []
    for curr in sorted(by_currency.keys(), key=lambda c: c.value):
        curr_accounts = by_currency[curr]
        total_liquid = ZERO
        snapshots: list[AccountLiquiditySnapshot] = []

        for acct in curr_accounts:
            if acct.id is None or acct.account_type not in LIQUID_CASH_ACCOUNT_TYPES:
                continue
            available = acct.current_balance + pending_deltas.get(acct.id, ZERO)
            total_liquid += available
            snapshots.append(
                AccountLiquiditySnapshot(
                    account_id=acct.id,
                    account_name=acct.name,
                    account_type=acct.account_type,
                    currency=acct.currency,
                    current_balance=acct.current_balance,
                    available_balance=available,
                    safety_buffer=acct.safety_buffer,
                )
            )

        total_cc_debt, liabilities = _calculate_upcoming_liabilities(
            session, curr, curr_accounts, pending_deltas, today, LIABILITY_HORIZONS
        )
        liability_30d = liabilities[30]
        liability_90d = liabilities[90]
        liability_365d = liabilities[365]

        summaries.append(
            CurrencyLiquiditySummary(
                currency=curr,
                total_liquid_cash=total_liquid,
                total_credit_card_debt=total_cc_debt,
                liability_30d=liability_30d,
                liability_90d=liability_90d,
                liability_365d=liability_365d,
                cash_ratio_30d=calculate_cash_ratio(total_liquid, liability_30d),
                cash_ratio_90d=calculate_cash_ratio(total_liquid, liability_90d),
                cash_ratio_365d=calculate_cash_ratio(total_liquid, liability_365d),
                accounts=snapshots,
            )
        )

    return LiquiditySummaryResponse(as_of_date=today, currencies=summaries)


def _liquid_cash_tx_delta(
    tx: AccountingTransaction,
    liquid_accounts_by_id: dict[int, AccountingAccount],
) -> tuple[Decimal, AccountingAccount | None, bool]:
    """Return (signed_delta, primary_liquid_account, is_destination) for liquid cash."""
    src_acct = liquid_accounts_by_id.get(tx.account_id)
    dst_acct = (
        liquid_accounts_by_id.get(tx.destination_account_id)
        if tx.destination_account_id is not None
        else None
    )
    if (
        tx.transaction_type == TransactionType.TRANSFER
        and src_acct is not None
        and dst_acct is not None
    ):
        return ZERO, src_acct, False

    delta = ZERO
    primary: AccountingAccount | None = None
    is_dest = False
    if src_acct is not None:
        delta += compute_balance_delta(
            src_acct.account_type,
            tx.transaction_type,
            tx.amount,
            is_destination=False,
        )
        primary = src_acct
        is_dest = False
    if dst_acct is not None:
        delta += compute_balance_delta(
            dst_acct.account_type,
            tx.transaction_type,
            tx.amount,
            is_destination=True,
        )
        if primary is None:
            primary = dst_acct
            is_dest = True
    return delta, primary, is_dest


def get_liquid_cash_trend(
    session: Session,
    *,
    currency: Currency = Currency.USD,
    past_days: int = 30,
    future_days: int = 30,
    as_of_date: datetime.date | None = None,
) -> LiquidCashTrendResponse:
    """Build combined historical (-past_days..today) and projected (today..+future_days) liquid cash curve."""
    today = as_of_date or datetime.date.today()
    start_date = today - datetime.timedelta(days=past_days)
    end_date = today + datetime.timedelta(days=future_days)

    liquid_accounts = list(
        session.exec(
            select(AccountingAccount)
            .where(col(AccountingAccount.is_active).is_(True))
            .where(AccountingAccount.currency == currency)
            .where(col(AccountingAccount.account_type).in_(LIQUID_CASH_ACCOUNT_TYPES))
            .order_by(col(AccountingAccount.id))
        ).all()
    )
    liquid_accounts_by_id: dict[int, AccountingAccount] = {
        a.id: a for a in liquid_accounts if a.id is not None
    }
    liquid_ids = list(liquid_accounts_by_id.keys())
    total_safety_buffer = sum((a.safety_buffer for a in liquid_accounts), ZERO)

    if not liquid_ids:
        empty_timeline = [
            LiquidCashTrendPoint(
                date=start_date + datetime.timedelta(days=offset),
                ending_balance=ZERO,
                inflows=ZERO,
                outflows=ZERO,
                net_delta=ZERO,
                is_projected=(start_date + datetime.timedelta(days=offset)) > today,
                below_safety_buffer=False,
                below_zero=False,
                events=[],
            )
            for offset in range(past_days + future_days + 1)
        ]
        return LiquidCashTrendResponse(
            currency=currency,
            as_of_date=today,
            start_date=start_date,
            end_date=end_date,
            past_days=past_days,
            future_days=future_days,
            current_liquid_cash=ZERO,
            total_safety_buffer=ZERO,
            min_projected_balance=ZERO,
            min_projected_date=today,
            has_overdraft_risk=False,
            has_low_balance_risk=False,
            timeline=empty_timeline,
        )

    cleared_total_now = sum((a.current_balance for a in liquid_accounts), ZERO)
    txs = list(
        session.exec(
            select(AccountingTransaction).where(
                or_(
                    col(AccountingTransaction.account_id).in_(liquid_ids),
                    col(AccountingTransaction.destination_account_id).in_(liquid_ids),
                )
            )
        ).all()
    )

    cleared_after_today = ZERO
    pending_total = ZERO
    historical_deltas_by_date: dict[datetime.date, Decimal] = {}
    events_by_date: dict[datetime.date, list[LiquidCashTrendEvent]] = {}

    for tx in txs:
        delta, primary_acct, is_dest = _liquid_cash_tx_delta(tx, liquid_accounts_by_id)
        if delta == ZERO:
            continue

        acct_name = primary_acct.name if primary_acct is not None else None
        if tx.status in CLEARED_STATUSES:
            if tx.transaction_date > today:
                cleared_after_today += delta
            elif start_date <= tx.transaction_date <= today:
                historical_deltas_by_date[tx.transaction_date] = (
                    historical_deltas_by_date.get(tx.transaction_date, ZERO) + delta
                )
                if tx.transaction_type == TransactionType.TRANSFER:
                    ev_type = (
                        "historical_transfer_in"
                        if is_dest
                        else "historical_transfer_out"
                    )
                elif delta > ZERO:
                    ev_type = "historical_income"
                else:
                    ev_type = "historical_expense"
                events_by_date.setdefault(tx.transaction_date, []).append(
                    LiquidCashTrendEvent(
                        label=tx.payee,
                        event_type=ev_type,
                        amount=abs(delta),
                        signed_delta=delta,
                        account_name=acct_name,
                    )
                )
        elif tx.status == TransactionStatus.PENDING:
            pending_total += delta
            if tx.transaction_type == TransactionType.TRANSFER:
                ev_type = "pending_transfer_in" if is_dest else "pending_transfer_out"
            elif delta > ZERO:
                ev_type = "pending_income"
            else:
                ev_type = "pending_expense"
            events_by_date.setdefault(today, []).append(
                LiquidCashTrendEvent(
                    label=f"{tx.payee} (Pending)",
                    event_type=ev_type,
                    amount=abs(delta),
                    signed_delta=delta,
                    account_name=acct_name,
                )
            )

    cleared_as_of_today = cleared_total_now - cleared_after_today
    current_liquid_cash = cleared_as_of_today + pending_total

    hist_cleared: dict[datetime.date, Decimal] = {today: cleared_as_of_today}
    for offset in range(1, past_days + 1):
        d = today - datetime.timedelta(days=offset)
        next_d = d + datetime.timedelta(days=1)
        hist_cleared[d] = hist_cleared[next_d] - historical_deltas_by_date.get(
            next_d, ZERO
        )

    projected_events_by_date: dict[datetime.date, list[LiquidCashTrendEvent]] = {}
    profiled_cc_ids = set(session.exec(select(CreditCardProfile.account_id)).all())

    rules = list(
        session.exec(
            select(RecurringTransaction)
            .where(col(RecurringTransaction.is_active).is_(True))
            .where(
                or_(
                    col(RecurringTransaction.account_id).in_(liquid_ids),
                    col(RecurringTransaction.destination_account_id).in_(liquid_ids),
                )
            )
        ).all()
    )
    rule_ids = [r.id for r in rules if r.id is not None]
    posted_keys: set[tuple[int, datetime.date]] = set()
    if rule_ids:
        posted_rows = session.exec(
            select(
                col(AccountingTransaction.recurring_rule_id),
                col(AccountingTransaction.scheduled_date),
            )
            .where(col(AccountingTransaction.recurring_rule_id).in_(rule_ids))
            .where(col(AccountingTransaction.scheduled_date).is_not(None))
        ).all()
        posted_keys = {
            (r_id, s_date)
            for r_id, s_date in posted_rows
            if r_id is not None and s_date is not None
        }

    liquid_id_set = set(liquid_ids)
    for rule in rules:
        if rule.id is None:
            continue
        cursor = rule.next_due_date
        guard = 0
        while cursor <= end_date and guard < future_days + 100:
            guard += 1
            if rule.end_date is not None and cursor > rule.end_date:
                break
            if cursor >= today and (rule.id, cursor) not in posted_keys:
                event: LiquidCashTrendEvent | None = None
                if (
                    rule.transaction_type == TransactionType.EXPENSE
                    and rule.account_id in liquid_id_set
                ):
                    event = LiquidCashTrendEvent(
                        label=rule.name,
                        event_type="recurring_expense",
                        amount=rule.expected_amount,
                        signed_delta=-rule.expected_amount,
                        account_name=liquid_accounts_by_id[rule.account_id].name,
                    )
                elif (
                    rule.transaction_type == TransactionType.INCOME
                    and rule.account_id in liquid_id_set
                ):
                    event = LiquidCashTrendEvent(
                        label=rule.name,
                        event_type="recurring_income",
                        amount=rule.expected_amount,
                        signed_delta=rule.expected_amount,
                        account_name=liquid_accounts_by_id[rule.account_id].name,
                    )
                elif rule.transaction_type == TransactionType.TRANSFER:
                    src_in = rule.account_id in liquid_id_set
                    dst_in = (
                        rule.destination_account_id is not None
                        and rule.destination_account_id in liquid_id_set
                    )
                    if src_in and not dst_in:
                        if rule.destination_account_id not in profiled_cc_ids:
                            event = LiquidCashTrendEvent(
                                label=rule.name,
                                event_type="recurring_transfer_out",
                                amount=rule.expected_amount,
                                signed_delta=-rule.expected_amount,
                                account_name=liquid_accounts_by_id[
                                    rule.account_id
                                ].name,
                            )
                    elif (
                        dst_in
                        and not src_in
                        and rule.destination_account_id is not None
                    ):
                        event = LiquidCashTrendEvent(
                            label=rule.name,
                            event_type="recurring_transfer_in",
                            amount=rule.expected_amount,
                            signed_delta=rule.expected_amount,
                            account_name=liquid_accounts_by_id[
                                rule.destination_account_id
                            ].name,
                        )
                if event is not None:
                    projected_events_by_date.setdefault(cursor, []).append(event)
            cursor = advance_due_date(
                cursor,
                rule.frequency,
                day_of_month=rule.day_of_month,
                start_date=rule.start_date,
            )

    cc_projections = project_credit_card_bills(
        session,
        as_of_date=today,
        currency=currency,
    )
    for proj in cc_projections:
        if (
            proj.payment_account_id is not None
            and proj.payment_account_id not in liquid_id_set
        ):
            continue
        for bill in proj.bills:
            if (
                bill.projected_payment_amount > ZERO
                and today <= bill.payment_due_date <= end_date
            ):
                cycle_label = "Closed" if bill.cycle_status == "closed" else "Open"
                projected_events_by_date.setdefault(bill.payment_due_date, []).append(
                    LiquidCashTrendEvent(
                        label=f"{proj.account_name} ({cycle_label} Statement)",
                        event_type="credit_card_payment",
                        amount=bill.projected_payment_amount,
                        signed_delta=-bill.projected_payment_amount,
                        account_name=proj.payment_account_name,
                    )
                )

    interest_rates = load_current_interest_rates(session, liquid_ids, as_of_date=today)
    for acct in liquid_accounts:
        if (
            acct.id is None
            or acct.account_type not in INTEREST_BEARING_ACCOUNT_TYPES
            or acct.interest_payout_cycle is None
        ):
            continue
        rate = interest_rates.get(acct.id, ZERO)
        if rate <= ZERO:
            continue
        period_interest, _ = estimate_interest_amounts(
            acct.current_balance, rate, acct.interest_payout_cycle
        )
        if period_interest is None or period_interest <= ZERO:
            continue
        payout_dates = compute_interest_payout_dates(
            acct.interest_payout_cycle, acct.interest_payout_day, today, end_date
        )
        rate_label = f"{rate.normalize():f}"
        for p_date in payout_dates:
            projected_events_by_date.setdefault(p_date, []).append(
                LiquidCashTrendEvent(
                    label=f"{acct.name} (Est. Interest {rate_label}%)",
                    event_type="projected_interest",
                    amount=period_interest,
                    signed_delta=period_interest,
                    account_name=acct.name,
                )
            )

    timeline: list[LiquidCashTrendPoint] = []
    running = current_liquid_cash
    total_days = past_days + future_days
    for offset in range(total_days + 1):
        day = start_date + datetime.timedelta(days=offset)
        if day < today:
            day_events = events_by_date.get(day, [])
            inflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta > ZERO), ZERO
            )
            outflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta < ZERO), ZERO
            )
            ending = hist_cleared[day]
            is_projected = False
        elif day == today:
            today_projected = projected_events_by_date.get(today, [])
            day_events = events_by_date.get(today, []) + today_projected
            inflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta > ZERO), ZERO
            )
            outflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta < ZERO), ZERO
            )
            today_proj_delta = sum((ev.signed_delta for ev in today_projected), ZERO)
            ending = current_liquid_cash + today_proj_delta
            running = ending
            is_projected = False
        else:
            day_events = projected_events_by_date.get(day, [])
            inflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta > ZERO), ZERO
            )
            outflows = sum(
                (ev.amount for ev in day_events if ev.signed_delta < ZERO), ZERO
            )
            ending = running + inflows - outflows
            running = ending
            is_projected = True

        timeline.append(
            LiquidCashTrendPoint(
                date=day,
                ending_balance=ending,
                inflows=inflows,
                outflows=outflows,
                net_delta=inflows - outflows,
                is_projected=is_projected,
                below_safety_buffer=ending < total_safety_buffer,
                below_zero=ending < ZERO,
                events=day_events,
            )
        )

    future_points = [pt for pt in timeline if pt.date >= today]
    min_point = min(future_points, key=lambda pt: (pt.ending_balance, pt.date))

    return LiquidCashTrendResponse(
        currency=currency,
        as_of_date=today,
        start_date=start_date,
        end_date=end_date,
        past_days=past_days,
        future_days=future_days,
        current_liquid_cash=current_liquid_cash,
        total_safety_buffer=total_safety_buffer,
        min_projected_balance=min_point.ending_balance,
        min_projected_date=min_point.date,
        has_overdraft_risk=any(pt.below_zero for pt in future_points),
        has_low_balance_risk=any(pt.below_safety_buffer for pt in future_points),
        timeline=timeline,
    )
