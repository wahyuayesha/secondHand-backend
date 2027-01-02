"""Aktivitas pengecekan milik pengguna (dari inspection_sessions)."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, func, select

from app.auth.dependencies import get_current_user
from app.db.models import Device, FileRecord, FileType, InspectionSession, InspectionType, User
from app.db.session import get_session
from app.routes.files import require_cloudinary, to_public

router = APIRouter(prefix="/activities", tags=["activities"])


class ActivityPublic(BaseModel):
    id: str
    kind: Literal["buyer", "seller"]
    title: str
    description: str
    status: str
    image_url: str | None
    created_at: datetime | None


def photo_url(device_id: str, user: User, session: Session) -> str | None:
    record = session.exec(
        select(FileRecord)
        .where(
            FileRecord.device_id == device_id,
            FileRecord.owner_id == user.id,
            FileRecord.file_type == FileType.device_photo,
        )
        .order_by(FileRecord.created_at.desc())
    ).first()
    if record is None:
        return None
    try:
        require_cloudinary()
    except HTTPException:
        return None
    return to_public(record).url


@router.get("", response_model=list[ActivityPublic])
def list_activities(
    kind: Literal["buyer", "seller"] | None = None,
    q: str = Query("", max_length=100),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    query = (
        select(InspectionSession, Device)
        .join(Device, Device.id == InspectionSession.device_id)
        .where(InspectionSession.user_id == user.id, Device.created_by == user.id)
    )
    if kind == "seller":
        query = query.where(InspectionSession.inspection_type == InspectionType.seller)
    elif kind == "buyer":
        query = query.where(InspectionSession.inspection_type != InspectionType.seller)

    # Sama dengan judul yang ditampilkan: "merek model", atau kategori jika kosong.
    title = func.coalesce(
        func.nullif(func.trim(func.coalesce(Device.brand, "") + " " + func.coalesce(Device.model, "")), ""),
        Device.category,
    )
    if q.strip():
        query = query.where(func.lower(title).contains(q.strip().lower(), autoescape=True))

    # id sebagai penentu kedua supaya urutan antarhalaman tetap stabil
    rows = session.exec(
        query.order_by(InspectionSession.created_at.desc(), InspectionSession.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        ActivityPublic(
            id=check.id,
            kind="seller" if check.inspection_type == InspectionType.seller else "buyer",
            title=f"{device.brand or ''} {device.model or ''}".strip() or device.category,
            description=(device.specs or {}).get("catatan", ""),
            status=check.status.value,
            image_url=photo_url(device.id, user, session),
            created_at=check.created_at,
        )
        for check, device in rows
    ]
