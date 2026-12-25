from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.core.database import get_db
from app.crud.accounting_category import (
    CategoryConflictError,
    CategoryNotFoundError,
    CategoryValidationError,
    create_category,
    delete_category,
    list_categories,
    seed_default_categories,
    update_category,
)
from shared.enums import CategoryType
from shared.schemas.accounting import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)

router = APIRouter()


@router.get("", response_model=list[CategoryResponse])
def read_categories(
    flat: bool = Query(default=False, description="Return flat list instead of tree"),
    category_type: CategoryType | None = Query(
        default=None, description="Filter by expense or income category type"
    ),
    db: Session = Depends(get_db),
):
    """Retrieve personal accounting categories as a 2-level tree or flat list."""
    return list_categories(db, flat=flat, category_type=category_type)


@router.post("", response_model=CategoryResponse, status_code=201)
def add_category(category_in: CategoryCreateRequest, db: Session = Depends(get_db)):
    """Create a new category or subcategory."""
    try:
        return create_category(db, category_in)
    except CategoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CategoryConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CategoryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/seed-defaults", response_model=list[CategoryResponse])
def seed_categories(db: Session = Depends(get_db)):
    """Idempotently seed standard personal finance categories."""
    return seed_default_categories(db)


@router.patch("/{category_id}", response_model=CategoryResponse)
def patch_category(
    category_id: int,
    category_in: CategoryUpdateRequest,
    db: Session = Depends(get_db),
):
    """Partially update a category."""
    try:
        return update_category(db, category_id, category_in)
    except CategoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CategoryConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except CategoryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{category_id}", status_code=204)
def remove_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a category that has no subcategories, transactions, or recurring rules."""
    try:
        delete_category(db, category_id)
    except CategoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CategoryConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
