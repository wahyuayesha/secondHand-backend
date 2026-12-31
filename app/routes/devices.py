"""Device management: setiap pengguna hanya mengakses perangkatnya sendiri."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ai.schemas import Category
from app.auth.dependencies import ensure_owner, get_current_user
from app.db.models import Device, User
from app.db.session import get_session

router = APIRouter(prefix="/devices", tags=["devices"])


class DeviceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category: Category = "other"
    brand: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=150)
    variant: str | None = Field(default=None, max_length=150)
    specs: dict[str, str] | None = None


class DeviceUpdate(DeviceCreate):
    category: Category | None = None

    @field_validator("category")
    @classmethod
    def category_tidak_null(cls, value):
        if value is None:
            raise ValueError("category tidak boleh null")
        return value


class DevicePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category: str
    brand: str | None
    model: str | None
    variant: str | None
    specs: dict | None
    created_at: datetime | None
    updated_at: datetime | None


def get_own_device(
    device_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Device:
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Data tidak ditemukan")
    ensure_owner(device.created_by, user)
    return device


@router.post("", response_model=DevicePublic, status_code=status.HTTP_201_CREATED)
def create_device(
    data: DeviceCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    device = Device(created_by=user.id, **data.model_dump())
    session.add(device)
    session.commit()
    session.refresh(device)
    return device


@router.get("", response_model=list[DevicePublic])
def list_devices(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    query = (
        select(Device)
        .where(Device.created_by == user.id)
        .order_by(Device.created_at.desc(), Device.id)
        .offset(offset)
        .limit(limit)
    )
    return session.exec(query).all()


@router.get("/{device_id}", response_model=DevicePublic)
def get_device(device: Device = Depends(get_own_device)):
    return device


@router.patch("/{device_id}", response_model=DevicePublic)
def update_device(
    data: DeviceUpdate,
    device: Device = Depends(get_own_device),
    session: Session = Depends(get_session),
):
    # Hanya field yang dikirim yang diubah
    device.sqlmodel_update(data.model_dump(exclude_unset=True))
    session.add(device)
    session.commit()
    session.refresh(device)
    return device


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    device: Device = Depends(get_own_device),
    session: Session = Depends(get_session),
):
    session.delete(device)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Perangkat masih dipakai oleh data lain")
