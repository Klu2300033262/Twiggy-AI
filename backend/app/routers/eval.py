import secrets
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import normalize_allergens
from app.models import User, UserProfile
from app.schemas import EvalTokenRequest, EvalTokenResponse
from app.security import create_access_token, hash_password

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    eval_uid = uuid.uuid4().hex
    email = f"eval-{eval_uid}@eval.twiggy-genie.local"
    random_secret = secrets.token_urlsafe(32)

    user = User(
        name=f"Eval User {eval_uid[:8]}",
        email=email,
        password_hash=hash_password(random_secret),
        is_eval_user=True,
    )
    db.add(user)
    db.flush()

    normalized_allergens, raw_allergens = normalize_allergens(payload.allergens)
    budget_paise = (
        int((payload.budget * 100).quantize(Decimal("1")))
        if payload.budget is not None
        else None
    )

    profile = UserProfile(
        user_id=user.id,
        city=payload.city,
        diet=payload.diet,
        allergens=normalized_allergens,
        allergens_raw=raw_allergens,
        default_budget_paise=budget_paise,
    )
    db.add(profile)
    db.commit()

    token = create_access_token(user.id)
    return EvalTokenResponse(token=token)
