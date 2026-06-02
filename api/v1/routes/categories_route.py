"""
Categories Route
File: api/v1/routes/categories_route.py
"""

from typing import Optional
from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.utils.jwt_handler import require_system_role
from api.utils.success_response import success_response
from api.v1.models.category import Category

categories = APIRouter(prefix="/categories", tags=["Categories"])

admin_only = require_system_role("admin")


def _tree(cats: list, parent_id=None) -> list:
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "sort_order": c.sort_order,
            "children": _tree(cats, c.id),
        }
        for c in cats
        if c.parent_id == parent_id
    ]


@categories.get("", status_code=status.HTTP_200_OK, summary="List all active categories")
def list_categories(db: Session = Depends(get_db)):
    cats = (
        db.query(Category)
        .filter(Category.is_active == True)
        .order_by(Category.sort_order.asc(), Category.name.asc())
        .all()
    )
    return success_response(
        status_code=200,
        message="Categories retrieved.",
        data={"categories": _tree(cats)},
    )


@categories.post("", status_code=status.HTTP_201_CREATED, summary="Create category (admin)")
def create_category(
    name: str = Query(...),
    slug: str = Query(...),
    parent_id: Optional[str] = Query(None),
    sort_order: int = Query(0),
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    existing = db.query(Category).filter(Category.slug == slug).first()
    if existing:
        from fastapi import HTTPException
        raise HTTPException(status_code=409, detail="A category with this slug already exists.")
    cat = Category(name=name, slug=slug, parent_id=parent_id, sort_order=sort_order)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return success_response(
        status_code=201,
        message="Category created.",
        data={"id": cat.id, "name": cat.name, "slug": cat.slug},
    )


@categories.patch("/{category_id}", status_code=status.HTTP_200_OK, summary="Update category (admin)")
def update_category(
    category_id: str,
    name: Optional[str] = Query(None),
    slug: Optional[str] = Query(None),
    sort_order: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    from fastapi import HTTPException
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    if name:
        cat.name = name
    if slug:
        cat.slug = slug
    if sort_order is not None:
        cat.sort_order = sort_order
    if is_active is not None:
        cat.is_active = is_active
    db.commit()
    return success_response(status_code=200, message="Category updated.", data={"id": cat.id})


@categories.delete("/{category_id}", status_code=status.HTTP_200_OK, summary="Deactivate category (admin)")
def deactivate_category(
    category_id: str,
    _=Depends(admin_only),
    db: Session = Depends(get_db),
):
    from fastapi import HTTPException
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    cat.is_active = False
    db.commit()
    return success_response(status_code=200, message="Category deactivated.")
