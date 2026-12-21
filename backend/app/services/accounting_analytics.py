import calendar
import datetime
from decimal import Decimal

from sqlmodel import Session, col, or_, select

from models import AccountingAccount, AccountingCategory, AccountingTransaction
from shared.enums import BudgetAlertLevel, Currency, TransactionStatus, TransactionType
from shared.schemas.accounting import (
    BudgetStatusResponse,
    CategoryBudgetStatusItem,
    CategorySummaryItem,
    CategorySummaryResponse,
    MonthlyBreakdownPoint,
    MonthlyBreakdownResponse,
    PacingDayPoint,
    PacingResponse,
)

ZERO = Decimal("0.00")


class AnalyticsValidationError(ValueError):
    """Raised when analytics query parameters are invalid."""


def _shift_month(year: int, month: int, delta_months: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    return divmod(total, 12)[0], (total % 12) + 1


def _month_keys_between(
    start_date: datetime.date, end_date: datetime.date
) -> list[str]:
    keys: list[str] = []
    year, month = start_date.year, start_date.month
    while (year, month) <= (end_date.year, end_date.month):
        keys.append(f"{year:04d}-{month:02d}")
        year, month = _shift_month(year, month, 1)
    return keys


def _parse_month(month: str | None) -> tuple[int, int]:
    if month is None:
        today = datetime.date.today()
        return today.year, today.month
    parts = month.strip().split("-")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise AnalyticsValidationError(
            f"Invalid month format '{month}'; expected YYYY-MM"
        )
    year, mon = int(parts[0]), int(parts[1])
    if mon < 1 or mon > 12 or year < 1900 or year > 9999:
        raise AnalyticsValidationError(
            f"Invalid month value '{month}'; expected YYYY-MM"
        )
    return year, mon


def _pct(numerator: Decimal, denominator: Decimal) -> float | None:
    if denominator == ZERO:
        return None
    return round(float((numerator / denominator) * Decimal("100")), 2)


def _fetch_tx_with_currency(
    session: Session,
    *,
    start_date: datetime.date,
    end_date: datetime.date,
    currency: Currency | None,
    include_pending: bool,
    transaction_type: TransactionType | None = None,
) -> list[tuple[AccountingTransaction, Currency]]:
    query = (
        select(AccountingTransaction, col(AccountingAccount.currency))
        .join(
            AccountingAccount,
            col(AccountingTransaction.account_id) == col(AccountingAccount.id),
        )
        .where(AccountingTransaction.transaction_date >= start_date)
        .where(AccountingTransaction.transaction_date <= end_date)
        .where(AccountingTransaction.transaction_type != TransactionType.TRANSFER)
    )
    if transaction_type is not None:
        query = query.where(AccountingTransaction.transaction_type == transaction_type)
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)
    if not include_pending:
        query = query.where(AccountingTransaction.status != TransactionStatus.PENDING)
    return list(session.exec(query).all())


def get_category_summary(
    session: Session,
    *,
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    currency: Currency | None = None,
    transaction_type: TransactionType = TransactionType.EXPENSE,
    rollup_to_parent: bool = False,
    include_pending: bool = True,
) -> list[CategorySummaryResponse]:
    """Summarize non-transfer transactions by category, grouped per currency."""
    if transaction_type == TransactionType.TRANSFER:
        raise AnalyticsValidationError(
            "category-summary does not support transaction_type='transfer'"
        )

    today = datetime.date.today()
    eff_start = start_date or today.replace(day=1)
    eff_end = end_date or today
    if eff_start > eff_end:
        raise AnalyticsValidationError("start_date cannot be after end_date")

    rows = _fetch_tx_with_currency(
        session,
        start_date=eff_start,
        end_date=eff_end,
        currency=currency,
        include_pending=include_pending,
        transaction_type=transaction_type,
    )
    categories_by_id: dict[int, AccountingCategory] = {
        cat.id: cat
        for cat in session.exec(select(AccountingCategory)).all()
        if cat.id is not None
    }

    buckets: dict[Currency, dict[int | None, tuple[Decimal, int]]] = {}
    for tx, tx_currency in rows:
        effective_cat_id = tx.category_id
        if (
            rollup_to_parent
            and effective_cat_id is not None
            and effective_cat_id in categories_by_id
        ):
            parent_id = categories_by_id[effective_cat_id].parent_id
            if parent_id is not None and parent_id in categories_by_id:
                effective_cat_id = parent_id

        curr_buckets = buckets.setdefault(tx_currency, {})
        prev_total, prev_count = curr_buckets.get(effective_cat_id, (ZERO, 0))
        curr_buckets[effective_cat_id] = (prev_total + tx.amount, prev_count + 1)

    target_currencies = (
        [currency]
        if currency is not None and currency not in buckets
        else sorted(buckets.keys(), key=lambda c: c.value)
    )

    responses: list[CategorySummaryResponse] = []
    for curr in target_currencies:
        curr_buckets = buckets.get(curr, {})
        grand_total = sum((v[0] for v in curr_buckets.values()), ZERO)
        grand_count = sum(v[1] for v in curr_buckets.values())

        items: list[CategorySummaryItem] = []
        for cat_id, (cat_total, cat_count) in curr_buckets.items():
            if cat_id is None or cat_id not in categories_by_id:
                items.append(
                    CategorySummaryItem(
                        category_id=None,
                        category_name="Uncategorized",
                        total_amount=cat_total,
                        transaction_count=cat_count,
                        share_pct=_pct(cat_total, grand_total) or 0.0,
                    )
                )
                continue

            cat = categories_by_id[cat_id]
            parent = (
                categories_by_id.get(cat.parent_id)
                if cat.parent_id is not None
                else None
            )
            items.append(
                CategorySummaryItem(
                    category_id=cat.id,
                    category_name=cat.name,
                    parent_id=cat.parent_id,
                    parent_name=parent.name if parent else None,
                    icon=cat.icon,
                    total_amount=cat_total,
                    transaction_count=cat_count,
                    share_pct=_pct(cat_total, grand_total) or 0.0,
                )
            )

        items.sort(key=lambda i: (-i.total_amount, i.category_name.lower()))
        responses.append(
            CategorySummaryResponse(
                currency=curr,
                start_date=eff_start,
                end_date=eff_end,
                transaction_type=transaction_type,
                total_amount=grand_total,
                transaction_count=grand_count,
                items=items,
            )
        )

    return responses


def get_monthly_breakdown(
    session: Session,
    *,
    start_date: datetime.date | None = None,
    end_date: datetime.date | None = None,
    currency: Currency | None = None,
    include_pending: bool = True,
) -> list[MonthlyBreakdownResponse]:
    """Build month-over-month income vs. expense series per currency (no transfers)."""
    today = datetime.date.today()
    eff_end = end_date or today
    if start_date is None:
        start_y, start_m = _shift_month(eff_end.year, eff_end.month, -5)
        eff_start = datetime.date(start_y, start_m, 1)
    else:
        eff_start = start_date

    if eff_start > eff_end:
        raise AnalyticsValidationError("start_date cannot be after end_date")

    rows = _fetch_tx_with_currency(
        session,
        start_date=eff_start,
        end_date=eff_end,
        currency=currency,
        include_pending=include_pending,
    )
    month_keys = _month_keys_between(eff_start, eff_end)

    totals: dict[Currency, dict[str, tuple[Decimal, Decimal]]] = {}
    for tx, tx_currency in rows:
        key = f"{tx.transaction_date.year:04d}-{tx.transaction_date.month:02d}"
        curr_map = totals.setdefault(tx_currency, {})
        inc, exp = curr_map.get(key, (ZERO, ZERO))
        if tx.transaction_type == TransactionType.INCOME:
            curr_map[key] = (inc + tx.amount, exp)
        elif tx.transaction_type == TransactionType.EXPENSE:
            curr_map[key] = (inc, exp + tx.amount)

    target_currencies = (
        [currency]
        if currency is not None and currency not in totals
        else sorted(totals.keys(), key=lambda c: c.value)
    )

    responses: list[MonthlyBreakdownResponse] = []
    for curr in target_currencies:
        curr_map = totals.get(curr, {})
        points: list[MonthlyBreakdownPoint] = []
        for key in month_keys:
            inc, exp = curr_map.get(key, (ZERO, ZERO))
            net = inc - exp
            points.append(
                MonthlyBreakdownPoint(
                    month=key,
                    total_income=inc,
                    total_expense=exp,
                    net_cash_flow=net,
                    savings_rate_pct=_pct(net, inc),
                )
            )
        responses.append(
            MonthlyBreakdownResponse(
                currency=curr,
                start_date=eff_start,
                end_date=eff_end,
                months=points,
            )
        )

    return responses


def get_budget_status(
    session: Session,
    *,
    month: str | None = None,
    currency: Currency = Currency.USD,
    include_pending: bool = True,
) -> BudgetStatusResponse:
    """Compare monthly expense totals against monthly_budget with parent rollup."""
    year, mon = _parse_month(month)
    last_day = calendar.monthrange(year, mon)[1]
    month_start = datetime.date(year, mon, 1)
    month_end = datetime.date(year, mon, last_day)
    month_label = f"{year:04d}-{mon:02d}"

    categories = list(session.exec(select(AccountingCategory)).all())
    children_by_parent: dict[int, list[int]] = {}
    budgeted: list[AccountingCategory] = []
    for cat in categories:
        if cat.id is None:
            continue
        if cat.parent_id is not None:
            children_by_parent.setdefault(cat.parent_id, []).append(cat.id)
        if cat.monthly_budget is not None:
            budgeted.append(cat)

    rows = _fetch_tx_with_currency(
        session,
        start_date=month_start,
        end_date=month_end,
        currency=currency,
        include_pending=include_pending,
        transaction_type=TransactionType.EXPENSE,
    )
    direct_spend: dict[int, Decimal] = {}
    for tx, _ in rows:
        if tx.category_id is not None:
            direct_spend[tx.category_id] = (
                direct_spend.get(tx.category_id, ZERO) + tx.amount
            )

    budgeted_ids = {c.id for c in budgeted if c.id is not None}
    items: list[CategoryBudgetStatusItem] = []
    total_budget = ZERO
    total_spent = ZERO

    for cat in sorted(budgeted, key=lambda c: c.name.lower()):
        if cat.id is None or cat.monthly_budget is None:
            continue
        spent = direct_spend.get(cat.id, ZERO)
        for child_id in children_by_parent.get(cat.id, []):
            spent += direct_spend.get(child_id, ZERO)

        budget_amt = cat.monthly_budget
        remaining = budget_amt - spent
        if budget_amt == ZERO:
            utilization_pct = 0.0 if spent == ZERO else None
            status = BudgetAlertLevel.OK if spent == ZERO else BudgetAlertLevel.EXCEEDED
        else:
            utilization_pct = _pct(spent, budget_amt) or 0.0
            if utilization_pct < 75.0:
                status = BudgetAlertLevel.OK
            elif utilization_pct < 90.0:
                status = BudgetAlertLevel.WARNING
            elif utilization_pct < 100.0:
                status = BudgetAlertLevel.HIGH
            else:
                status = BudgetAlertLevel.EXCEEDED

        # Avoid double-counting budgeted children whose parent is also budgeted
        if cat.parent_id not in budgeted_ids:
            total_budget += budget_amt
            total_spent += spent

        items.append(
            CategoryBudgetStatusItem(
                category_id=cat.id,
                category_name=cat.name,
                parent_id=cat.parent_id,
                icon=cat.icon,
                monthly_budget=budget_amt,
                actual_spent=spent,
                remaining=remaining,
                utilization_pct=utilization_pct,
                status=status,
            )
        )

    return BudgetStatusResponse(
        month=month_label,
        currency=currency,
        total_budget=total_budget,
        total_spent=total_spent,
        total_remaining=total_budget - total_spent,
        items=items,
    )


def get_spend_pacing(
    session: Session,
    *,
    as_of_date: datetime.date | None = None,
    currency: Currency | None = None,
    include_pending: bool = True,
) -> list[PacingResponse]:
    """Compare current month cumulative expense pacing vs. prior calendar month."""
    as_of = as_of_date or datetime.date.today()
    curr_days_in_month = calendar.monthrange(as_of.year, as_of.month)[1]
    curr_start = as_of.replace(day=1)
    curr_end = as_of

    prev_y, prev_m = _shift_month(as_of.year, as_of.month, -1)
    prev_days_in_month = calendar.monthrange(prev_y, prev_m)[1]
    prior_start = datetime.date(prev_y, prev_m, 1)
    prior_end = datetime.date(prev_y, prev_m, min(as_of.day, prev_days_in_month))

    query = (
        select(AccountingTransaction, col(AccountingAccount.currency))
        .join(
            AccountingAccount,
            col(AccountingTransaction.account_id) == col(AccountingAccount.id),
        )
        .where(AccountingTransaction.transaction_type == TransactionType.EXPENSE)
        .where(
            or_(
                (
                    (AccountingTransaction.transaction_date >= curr_start)
                    & (AccountingTransaction.transaction_date <= curr_end)
                ),
                (
                    (AccountingTransaction.transaction_date >= prior_start)
                    & (AccountingTransaction.transaction_date <= prior_end)
                ),
            )
        )
    )
    if currency is not None:
        query = query.where(AccountingAccount.currency == currency)
    if not include_pending:
        query = query.where(AccountingTransaction.status != TransactionStatus.PENDING)
    rows = list(session.exec(query).all())

    curr_by_day: dict[Currency, dict[int, Decimal]] = {}
    prior_by_day: dict[Currency, dict[int, Decimal]] = {}
    currencies_seen: set[Currency] = set()

    for tx, tx_currency in rows:
        currencies_seen.add(tx_currency)
        day = tx.transaction_date.day
        if curr_start <= tx.transaction_date <= curr_end:
            day_map = curr_by_day.setdefault(tx_currency, {})
            day_map[day] = day_map.get(day, ZERO) + tx.amount
        elif prior_start <= tx.transaction_date <= prior_end:
            day_map = prior_by_day.setdefault(tx_currency, {})
            day_map[day] = day_map.get(day, ZERO) + tx.amount

    target_currencies = (
        [currency]
        if currency is not None and currency not in currencies_seen
        else sorted(currencies_seen, key=lambda c: c.value)
    )

    responses: list[PacingResponse] = []
    for curr in target_currencies:
        c_map = curr_by_day.get(curr, {})
        p_map = prior_by_day.get(curr, {})
        curr_cum = ZERO
        prior_cum = ZERO
        series: list[PacingDayPoint] = []
        for day in range(1, as_of.day + 1):
            curr_cum += c_map.get(day, ZERO)
            if day <= prev_days_in_month:
                prior_cum += p_map.get(day, ZERO)
            series.append(
                PacingDayPoint(
                    day=day,
                    current_cumulative=curr_cum,
                    prior_cumulative=prior_cum,
                )
            )

        delta_amount = curr_cum - prior_cum
        daily_avg = (curr_cum / Decimal(as_of.day)).quantize(Decimal("0.01"))
        projected = (
            curr_cum / Decimal(as_of.day) * Decimal(curr_days_in_month)
        ).quantize(Decimal("0.01"))

        responses.append(
            PacingResponse(
                currency=curr,
                current_period_start=curr_start,
                current_period_end=curr_end,
                prior_period_start=prior_start,
                prior_period_end=prior_end,
                current_spend=curr_cum,
                prior_spend=prior_cum,
                delta_amount=delta_amount,
                delta_pct=_pct(delta_amount, prior_cum),
                daily_average_current=daily_avg,
                projected_month_end_spend=projected,
                daily_series=series,
            )
        )

    return responses
