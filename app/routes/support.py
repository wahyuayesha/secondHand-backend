from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app.auth.dependencies import get_current_user
from app.db.models import SupportMessage, User
from app.db.session import get_session

router = APIRouter(prefix="/support", tags=["support"])


class SupportMessageCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["contact", "feedback"]
    category: Literal["bug", "idea", "thanks", "other"] | None = None
    message: str = Field(min_length=1, max_length=1000)


@router.post("/messages", status_code=201)
def create_message(
    body: SupportMessageCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    # Pengirim diambil dari token login, bukan dari isian aplikasi.
    item = SupportMessage(
        user_id=user.id,
        kind=body.kind,
        category=body.category if body.kind == "feedback" else None,
        message=body.message,
    )
    session.add(item)
    session.commit()
    return {"id": item.id}
