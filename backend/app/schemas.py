from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.domain import normalize_allergens, normalize_city, normalize_diet


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Name cannot be empty")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    is_eval_user: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ProfileResponse(BaseModel):
    user_id: str
    name: str
    email: str
    city: str
    diet: str
    allergens: list[str]
    allergens_raw: list[str]
    default_budget: Decimal | None
    default_budget_paise: int | None
    default_address_id: str | None


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: Decimal | None = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str | None) -> str | None:
        return None if v is None else normalize_city(v)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str | None) -> str | None:
        return None if v is None else normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        if len(v) > 50:
            raise ValueError("Too many allergens specified")
        return v


class AddressCreateRequest(BaseModel):
    label: str = Field(default="Home", min_length=1, max_length=64)
    address_line: str = Field(min_length=3, max_length=255)
    city: str
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool = False

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v)


class AddressUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=64)
    address_line: str | None = Field(default=None, min_length=3, max_length=255)
    city: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool | None = None

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str | None) -> str | None:
        return None if v is None else normalize_city(v)


class AddressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    label: str
    address_line: str
    city: str
    lat: float | None
    lng: float | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class EvalTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: Decimal | None = Field(default=None, gt=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        if len(v) > 50:
            raise ValueError("Too many allergens specified")
        # Ensure we fail only on truly non-string entries (handled by Pydantic)
        _ = normalize_allergens(v)
        return v


class EvalTokenResponse(BaseModel):
    token: str
