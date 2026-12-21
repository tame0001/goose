import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.services.accounting_ledger import (
    LedgerResourceNotFoundError,
    LedgerValidationError,
)
from app.services.accounting_recurring import (
    RecurringConflictError,
    RecurringNotFoundError,
    RecurringValidationError,
    create_recurring_rule,
    deactivate_recurring_rule,
    get_upcoming_occurrences,
    list_recurring_rules,
    post_recurring_occurrence,
    sync_due_recurring_rules,
    update_recurring_rule,
)
from shared.enums import Currency
from shared.schemas.accounting import (
    RecurringCreateRequest,
    RecurringPostNowRequest,
    RecurringResponse,
    RecurringSyncSummary,
    RecurringUpdateRequest,
    TransactionResponse,
    UpcomingOccurrence,
)

router = APIRouter()


@router.post("/sync-due", response_model=RecurringSyncSummary)
def sync_due(
    as_of_date: datetime.date | None = Query(
        default=None, description="Post due auto_post rules up to this date"
    ),
    db: Session = Depends(get_db),
):
    """Idempotently auto-post all due auto_post=True recurring occurrences."""
    return sync_due_recurring_rules(db, as_of_date=as_of_date)


@router.get("/upcoming", response_model=list[UpcomingOccurrence])
def read_upcoming(
    days: int = Query(default=30, ge=1, le=365, description="Lookahead window in days"),
    as_of_date: datetime.date | None = Query(
        default=None, description="Reference date (defaults to today)"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    subscriptions_only: bool = Query(
        default=False, description="Only include subscription rules"
    ),
    db: Session = Depends(get_db),
):
    """List upcoming scheduled recurring occurrences and renewal alerts."""
    return get_upcoming_occurrences(
        db,
        days=days,
        as_of_date=as_of_date,
        currency=currency,
        subscriptions_only=subscriptions_only,
    )


@router.get("", response_model=list[RecurringResponse])
def read_recurring_rules(
    include_inactive: bool = Query(
        default=False, description="Include deactivated recurring rules"
    ),
    subscriptions_only: bool = Query(
        default=False, description="Only include subscription rules"
    ),
    currency: Currency | None = Query(default=None, description="Filter by currency"),
    db: Session = Depends(get_db),
):
    """List recurring rules and subscriptions with MEC and annual cost."""
    return list_recurring_rules(
        db,
        include_inactive=include_inactive,
        subscriptions_only=subscriptions_only,
        currency=currency,
    )


@router.post("", response_model=RecurringResponse, status_code=201)
def add_recurring_rule(
    rule_in: RecurringCreateRequest,
    db: Session = Depends(get_db),
):
    """Create a new recurring transaction rule or subscription."""
    try:
        return create_recurring_rule(db, rule_in)
    except LedgerResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (RecurringValidationError, LedgerValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/{rule_id}", response_model=RecurringResponse)
def patch_recurring_rule(
    rule_id: int,
    rule_in: RecurringUpdateRequest,
    db: Session = Depends(get_db),
):
    """Partially update an existing recurring rule."""
    try:
        return update_recurring_rule(db, rule_id, rule_in)
    except (RecurringNotFoundError, LedgerResourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (RecurringValidationError, LedgerValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{rule_id}", response_model=RecurringResponse)
def remove_recurring_rule(rule_id: int, db: Session = Depends(get_db)):
    """Soft-deactivate a recurring rule."""
    try:
        return deactivate_recurring_rule(db, rule_id)
    except RecurringNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{rule_id}/post-now", response_model=TransactionResponse, status_code=201)
def post_now(
    rule_id: int,
    post_in: RecurringPostNowRequest | None = None,
    db: Session = Depends(get_db),
):
    """Idempotently post one occurrence of a recurring rule."""
    try:
        return post_recurring_occurrence(db, rule_id, post_in)
    except (RecurringNotFoundError, LedgerResourceNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RecurringConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (RecurringValidationError, LedgerValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
