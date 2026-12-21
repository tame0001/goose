import calendar
import datetime
from decimal import Decimal

from sqlmodel import Session, col, or_, select

from app.services.accounting_ledger import (
    LIABILITY_ACCOUNT_TYPES,
    calculate_pending_deltas,
)
from app.services.accounting_recurring import advance_due_date
from models import (
    AccountingAccount,
    AccountingTransaction,
    CreditCardProfile,
    RecurringTransaction,
)
from shared.enums import (
    AccountType,
    Currency,
    PaymentStrategy,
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
    LiquiditySummaryResponse,
)

ZERO = Decimal("0.00")
HIGH_UTILIZATION_THRESHOLD = 30.0
LIQUIDITY_HORIZON_DAYS = 30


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


def _discretionary_estimate(
    txs: list[AccountingTransaction],
    as_of_date: datetime.date,
    remaining_days: int,
) -> Decimal:
    if remaining_days <= 0:
        return ZERO
    window_start = as_of_date - datetime.timedelta(days=29)
    discretionary_total = sum(
        (
            tx.amount
            for tx in txs
            if tx.transaction_type == TransactionType.EXPENSE
            and tx.recurring_rule_id is None
            and window_start <= tx.transaction_date <= as_of_date
        ),
        ZERO,
    )
    daily_rate = discretionary_total / Decimal("30")
    return (daily_rate * Decimal(remaining_days)).quantize(Decimal("0.01"))


def project_credit_card_bills(
    session: Session,
    *,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
    include_discretionary_estimate: bool = False,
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
            closed_unpaid = max(ZERO, c_charges - c_refunds - c_payments)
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
                        discretionary_estimate=ZERO,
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
        remaining_days = (open_end - today).days
        disc_est = (
            _discretionary_estimate(txs, today, remaining_days)
            if include_discretionary_estimate
            else ZERO
        )
        open_balance = max(ZERO, o_charges - o_refunds + upcoming_rec + disc_est)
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
                discretionary_estimate=disc_est,
                statement_balance=open_balance,
                projected_payment_amount=apply_payment_strategy(open_balance, profile),
            )
        )

        util_pct: float | None = None
        is_high = False
        if profile.credit_limit is not None and profile.credit_limit > ZERO:
            util_pct = round(
                float((card.current_balance / profile.credit_limit) * Decimal("100")),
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
                current_balance=card.current_balance,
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
    include_discretionary_cc: bool = False,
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
    sim_days = max(days, LIQUIDITY_HORIZON_DAYS)
    sim_end = today + datetime.timedelta(days=sim_days)
    end_date = today + datetime.timedelta(days=days)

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
        include_discretionary_estimate=include_discretionary_cc,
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
    for offset in range(sim_days + 1):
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

    min_30d_balance = min(
        pt.ending_balance for pt in full_timeline[: LIQUIDITY_HORIZON_DAYS + 1]
    )
    safe_to_spend = max(ZERO, min_30d_balance - account.safety_buffer)

    visible_timeline = full_timeline[: days + 1]
    min_point = min(visible_timeline, key=lambda pt: (pt.ending_balance, pt.date))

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
        has_overdraft_risk=any(pt.below_zero for pt in visible_timeline),
        has_low_balance_risk=any(pt.below_safety_buffer for pt in visible_timeline),
        safe_to_spend_amount=safe_to_spend,
        timeline=visible_timeline,
    )


def get_liquidity_summary(
    session: Session,
    *,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
    include_discretionary_cc: bool = False,
) -> LiquiditySummaryResponse:
    """Aggregate liquid cash, credit card debt, 30-day trough, and risk flags per currency."""
    today = as_of_date or datetime.date.today()

    query = (
        select(AccountingAccount)
        .where(col(AccountingAccount.is_active).is_(True))
        .order_by(col(AccountingAccount.id))
    )
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)

    accounts = list(session.exec(query).all())
    by_currency: dict[Currency, list[AccountingAccount]] = {}
    for acct in accounts:
        by_currency.setdefault(acct.currency, []).append(acct)

    summaries: list[CurrencyLiquiditySummary] = []
    for curr in sorted(by_currency.keys(), key=lambda c: c.value):
        curr_accounts = by_currency[curr]
        total_liquid = ZERO
        total_cc_debt = ZERO
        total_safe_to_spend = ZERO
        lowest_30d: Decimal | None = None
        overdraft_count = 0
        buffer_count = 0
        snapshots: list[AccountLiquiditySnapshot] = []

        for acct in curr_accounts:
            if acct.id is None:
                continue
            if acct.account_type == AccountType.CREDIT_CARD:
                total_cc_debt += acct.current_balance
                continue
            if acct.account_type in LIABILITY_ACCOUNT_TYPES:
                continue

            forecast = simulate_account_cash_flow(
                session,
                acct.id,
                days=LIQUIDITY_HORIZON_DAYS,
                as_of_date=today,
                include_discretionary_cc=include_discretionary_cc,
            )
            total_liquid += forecast.starting_available_balance
            total_safe_to_spend += forecast.safe_to_spend_amount
            if lowest_30d is None or forecast.min_projected_balance < lowest_30d:
                lowest_30d = forecast.min_projected_balance
            if forecast.has_overdraft_risk:
                overdraft_count += 1
            if forecast.has_low_balance_risk:
                buffer_count += 1

            snapshots.append(
                AccountLiquiditySnapshot(
                    account_id=acct.id,
                    account_name=acct.name,
                    account_type=acct.account_type,
                    currency=acct.currency,
                    current_balance=acct.current_balance,
                    available_balance=forecast.starting_available_balance,
                    safety_buffer=acct.safety_buffer,
                    min_projected_balance_30d=forecast.min_projected_balance,
                    min_projected_date_30d=forecast.min_projected_date,
                    safe_to_spend_amount=forecast.safe_to_spend_amount,
                    has_overdraft_risk=forecast.has_overdraft_risk,
                    has_low_balance_risk=forecast.has_low_balance_risk,
                )
            )

        summaries.append(
            CurrencyLiquiditySummary(
                currency=curr,
                total_liquid_cash=total_liquid,
                total_credit_card_debt=total_cc_debt,
                lowest_projected_balance_30d=lowest_30d,
                total_safe_to_spend_30d=total_safe_to_spend,
                accounts_at_overdraft_risk=overdraft_count,
                accounts_below_buffer=buffer_count,
                accounts=snapshots,
            )
        )

    return LiquiditySummaryResponse(as_of_date=today, currencies=summaries)
