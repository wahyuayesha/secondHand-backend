"""Endpoint AI. Logika dan prompt ada di paket `ai/`."""
import logging
import os
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlmodel import Session

from ai.device import MAKS_PUTARAN, kenali
from ai.schemas import DeviceGuess
from app.auth.dependencies import get_current_user
from app.db.models import User
from app.db.session import get_session
from app.routes.files import get_own_file, require_cloudinary, to_public

router = APIRouter(prefix="/ai", tags=["ai"])
log = logging.getLogger("ai")


class Turn(BaseModel):
    """Satu permintaan lanjutan dari AI beserta jawaban pengguna."""

    request: str = Field(max_length=300)
    answer: str = Field(max_length=1000)


class IdentifyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str | None = Field(default=None, max_length=5000)
    photo_ids: list[str] = Field(default_factory=list, max_length=5)  # files.id
    history: list[Turn] = Field(default_factory=list, max_length=MAKS_PUTARAN)

    @model_validator(mode="after")
    def need_text_or_photo(self):
        if not (self.text or self.photo_ids):
            raise ValueError("Isi teks atau unggah foto")
        return self


def load_photos(photo_ids: list[str], user: User, session: Session) -> list[tuple[bytes, str]]:
    if not photo_ids:
        return []
    require_cloudinary()
    # get_own_file menolak foto yang tidak ada atau milik orang lain
    records = [get_own_file(photo_id, user, session) for photo_id in photo_ids]
    photos = []
    for record in records:
        try:
            with urlopen(to_public(record).url, timeout=20) as response:
                photos.append((response.read(), record.content_type or "image/jpeg"))
        except OSError:
            raise HTTPException(502, "Gagal mengambil foto, coba lagi")
    return photos


@router.post("/devices/identify", response_model=DeviceGuess)
def identify_device(
    body: IdentifyRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Tebakan perangkat. Tidak disimpan: pengguna harus mengonfirmasi dulu."""
    if not (os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL")):
        raise HTTPException(503, "Gemini belum dikonfigurasi di .env")

    photos = load_photos(body.photo_ids, user, session)
    session.close()  # jangan tahan koneksi database selama menunggu AI

    history = [{"permintaan": t.request, "jawaban": t.answer} for t in body.history]
    try:
        return kenali(body.text, photos, history)
    except Exception:
        log.exception("identify gagal")
        raise HTTPException(502, "AI sedang tidak bisa dihubungi, coba lagi")
