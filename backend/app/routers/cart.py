from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import get_current_user
from app.services.cart import (
    add_item_to_cart,
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


class AddCartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(default=1)
    exclude_allergens: list[str] = Field(default_factory=list)
    session_budget: Decimal | None = Field(default=None, gt=0)


class UpdateCartItemRequest(BaseModel):
    quantity: int


@router.get("")
def read_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_cart(db, current_user.id)


@router.post("/items")
def add_cart_item(
    payload: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return add_item_to_cart(
        db=db,
        user_id=current_user.id,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        extra_excluded_allergens=payload.exclude_allergens,
        session_budget_inr=payload.session_budget,
    )


@router.patch("/items/{item_id}")
def patch_cart_item(
    item_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_cart_item(db, current_user.id, item_id, payload.quantity)


@router.delete("/items/{item_id}")
def delete_cart_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return remove_cart_item(db, current_user.id, item_id)


@router.delete("")
def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return clear_cart(db, current_user.id)
