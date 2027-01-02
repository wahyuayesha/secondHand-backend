"""Upload foto ke Cloudinary. File bersifat "authenticated": hanya bisa dibuka lewat URL bertanda tangan."""
import os
from uuid import uuid4

import cloudinary
import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth.dependencies import ensure_owner, get_current_user
from app.db.models import Device, FileRecord, FileType, User
from app.db.session import get_session

load_dotenv()
router = APIRouter(prefix="/files", tags=["files"])

MAX_BYTES = 10 * 1024 * 1024
FOLDER = "secondlife"


def require_cloudinary() -> None:
    keys = {
        "cloud_name": os.getenv("CLOUDINARY_CLOUD_NAME"),
        "api_key": os.getenv("CLOUDINARY_API_KEY"),
        "api_secret": os.getenv("CLOUDINARY_API_SECRET"),
    }
    if not all(keys.values()):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Cloudinary belum dikonfigurasi di .env")
    cloudinary.config(**keys, secure=True)


def detect_image(data: bytes) -> tuple[str, str] | None:
    """Cek isi file, bukan nama atau header dari pengirim."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


class FilePublic(BaseModel):
    id: str
    device_id: str | None
    file_type: FileType
    content_type: str | None
    url: str


def to_public(record: FileRecord) -> FilePublic:
    url, _ = cloudinary_url(
        record.storage_key,
        type="authenticated",
        sign_url=True,
        secure=True,
        format=(record.meta or {}).get("format"),
    )
    return FilePublic(
        id=record.id,
        device_id=record.device_id,
        file_type=record.file_type,
        content_type=record.content_type,
        url=url,
    )


def get_own_file(file_id: str, user: User, session: Session) -> FileRecord:
    record = session.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Data tidak ditemukan")
    ensure_owner(record.owner_id, user)
    return record


@router.post(
    "",
    response_model=FilePublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_cloudinary)],
)
def upload_file(
    file: UploadFile = File(...),
    device_id: str | None = Form(default=None),
    file_type: FileType = Form(default=FileType.device_photo),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if device_id:
        device = session.get(Device, device_id)
        if device is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Perangkat tidak ditemukan")
        ensure_owner(device.created_by, user)

    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Ukuran foto maksimal 10 MB")
    detected = detect_image(data)
    if detected is None:
        raise HTTPException(415, "Hanya menerima JPG, PNG, atau WEBP")
    content_type, extension = detected

    try:
        result = cloudinary.uploader.upload(
            data,
            public_id=f"{FOLDER}/{user.id}/{uuid4()}",
            type="authenticated",
            resource_type="image",
            # Perkecil foto besar agar hemat kuota
            transformation=[{"width": 2000, "height": 2000, "crop": "limit"}],
        )
    except Exception:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Gagal mengunggah foto, coba lagi")

    record = FileRecord(
        owner_id=user.id,
        device_id=device_id or None,
        storage_key=result["public_id"],
        content_type=content_type,
        file_type=file_type,
        meta={"format": result.get("format", extension), "bytes": result.get("bytes")},
    )
    session.add(record)
    try:
        session.commit()
    except Exception:
        session.rollback()
        cloudinary.uploader.destroy(result["public_id"], type="authenticated")
        raise
    session.refresh(record)
    return to_public(record)


@router.get("", response_model=list[FilePublic], dependencies=[Depends(require_cloudinary)])
def list_files(
    device_id: str | None = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    query = select(FileRecord).where(
        FileRecord.owner_id == user.id, ~FileRecord.storage_key.like("%/avatar-%")
    )
    if device_id:
        query = query.where(FileRecord.device_id == device_id)
    records = session.exec(query.order_by(FileRecord.created_at.desc()).limit(100)).all()
    return [to_public(r) for r in records]


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_cloudinary)])
def delete_file(
    file_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    record = get_own_file(file_id, user, session)
    key = record.storage_key
    session.delete(record)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Foto masih dipakai oleh data lain")
    try:
        cloudinary.uploader.destroy(key, type="authenticated", invalidate=True)
    except Exception:
        # Data sudah terhapus; sisa file di cloud bisa dibersihkan manual
        pass


class AvatarPublic(BaseModel):
    url: str | None


def avatar_records(user: User, session: Session) -> list[FileRecord]:
    query = select(FileRecord).where(
        FileRecord.owner_id == user.id,
        FileRecord.storage_key.like(f"{FOLDER}/{user.id}/avatar-%"),
    )
    return list(session.exec(query.order_by(FileRecord.created_at.desc())).all())


@router.get("/avatar", response_model=AvatarPublic)
def get_avatar(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    records = avatar_records(user, session)
    if not records:
        return AvatarPublic(url=None)
    require_cloudinary()
    return AvatarPublic(url=to_public(records[0]).url)


@router.post("/avatar", response_model=AvatarPublic, dependencies=[Depends(require_cloudinary)])
def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Ukuran foto maksimal 10 MB")
    detected = detect_image(data)
    if detected is None:
        raise HTTPException(415, "Hanya menerima JPG, PNG, atau WEBP")
    content_type, extension = detected
    old = avatar_records(user, session)

    try:
        result = cloudinary.uploader.upload(
            data,
            public_id=f"{FOLDER}/{user.id}/avatar-{uuid4()}",
            type="authenticated",
            resource_type="image",
            transformation=[{"width": 512, "height": 512, "crop": "fill", "gravity": "auto"}],
        )
    except Exception:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Gagal mengunggah foto, coba lagi")

    record = FileRecord(
        owner_id=user.id,
        storage_key=result["public_id"],
        content_type=content_type,
        file_type=FileType.other,
        meta={"format": result.get("format", extension), "bytes": result.get("bytes")},
    )
    old_keys = [r.storage_key for r in old]
    for r in old:
        session.delete(r)
    session.add(record)
    try:
        session.commit()
    except Exception:
        session.rollback()
        cloudinary.uploader.destroy(result["public_id"], type="authenticated")
        raise
    session.refresh(record)
    # Foto lama dibuang setelah yang baru tersimpan
    for key in old_keys:
        try:
            cloudinary.uploader.destroy(key, type="authenticated", invalidate=True)
        except Exception:
            pass
    return AvatarPublic(url=to_public(record).url)
