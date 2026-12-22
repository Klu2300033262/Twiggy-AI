from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserAddress
from app.schemas import AddressCreateRequest, AddressResponse, AddressUpdateRequest
from app.security import ensure_owner, get_current_user

router = APIRouter(prefix="/api/addresses", tags=["addresses"])


def _get_address_or_404(address_id: str, current_user: User, db: Session) -> UserAddress:
    address = db.get(UserAddress, address_id)
    if address is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    ensure_owner(address.user_id, current_user)
    return address


@router.post("", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.is_default:
        db.execute(
            update(UserAddress)
            .where(UserAddress.user_id == current_user.id)
            .values(is_default=False)
        )
    address = UserAddress(
        user_id=current_user.id,
        label=payload.label.strip(),
        address_line=payload.address_line.strip(),
        city=payload.city,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )
    db.add(address)
    db.commit()
    db.refresh(address)
    return AddressResponse.model_validate(address)


@router.get("", response_model=list[AddressResponse])
def list_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(UserAddress)
        .where(UserAddress.user_id == current_user.id)
        .order_by(UserAddress.is_default.desc(), UserAddress.created_at.desc())
    ).all()
    return [AddressResponse.model_validate(r) for r in rows]


@router.patch("/{address_id}", response_model=AddressResponse)
def update_address(
    address_id: str,
    payload: AddressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    address = _get_address_or_404(address_id, current_user, db)

    if payload.is_default is True:
        db.execute(
            update(UserAddress)
            .where(UserAddress.user_id == current_user.id)
            .values(is_default=False)
        )
    if payload.label is not None:
        address.label = payload.label.strip()
    if payload.address_line is not None:
        address.address_line = payload.address_line.strip()
    if payload.city is not None:
        address.city = payload.city
    if payload.lat is not None:
        address.lat = payload.lat
    if payload.lng is not None:
        address.lng = payload.lng
    if payload.is_default is not None:
        address.is_default = payload.is_default

    db.commit()
    db.refresh(address)
    return AddressResponse.model_validate(address)


@router.post("/{address_id}/default", response_model=AddressResponse)
def set_default_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    address = _get_address_or_404(address_id, current_user, db)
    db.execute(
        update(UserAddress)
        .where(UserAddress.user_id == current_user.id)
        .values(is_default=False)
    )
    address.is_default = True
    db.commit()
    db.refresh(address)
    return AddressResponse.model_validate(address)


@router.delete("/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_address(
    address_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    address = _get_address_or_404(address_id, current_user, db)
    db.delete(address)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
