"""Pemeriksaan bertahap: satu item per giliran. Logika AI ada di `ai/inspection.py`.

Objek langkah disimpan utuh di workflow_runs.context, tidak pernah diterima dari aplikasi.
"""
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, select

from ai.inspection import buat_langkah, cek_foto, cek_jawaban, teks_instruksi
from ai.schemas import HasilPemeriksaan, InspectionStep, Perangkat
from app.auth.dependencies import ensure_owner, get_current_user
from app.db.models import (
    Device, Fact, FactSource, FactStatus, FileType, InputType, InspectionItem,
    InspectionSession, InspectionType, ItemResult, ItemStatus, SessionStatus, User,
    WorkflowRun, WorkflowStatus,
)
from app.db.session import get_session
from app.routes.ai import load_photos
from app.routes.files import get_own_file

router = APIRouter(prefix="/inspections", tags=["inspections"])
log = logging.getLogger("ai")

OPEN = (ItemStatus.pending, ItemStatus.in_progress)
CATEGORIES = {"phone", "tablet", "laptop", "camera", "console", "other"}


class StartRequest(BaseModel):
    device_id: str
    inspection_type: InspectionType


class AnswerRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    item_id: str
    answer: str = Field(min_length=1, max_length=1000)  # "lewati" untuk melewati


class PhotoRequest(BaseModel):
    item_id: str
    photo_id: str  # files.id


class ItemPublic(BaseModel):
    id: str
    title: str
    steps: list[str]
    question: str
    input_type: Literal["text", "image", "boolean", "number", "multiple"]
    options: list[str]
    needs_photo: bool
    hint: str | None  # terisi kalau jawaban sebelumnya perlu diulang


class CheckedItem(BaseModel):
    id: str
    item_key: str
    result: ItemResult
    status: ItemStatus
    notes: str | None


class InspectionState(BaseModel):
    session_id: str
    device_id: str
    inspection_type: InspectionType
    status: SessionStatus
    item: ItemPublic | None  # item yang sedang menunggu jawaban
    checked: list[CheckedItem]


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ask_ai(function, *args):
    try:
        return function(*args)
    except Exception:
        log.exception("pemeriksaan: panggilan AI gagal")
        raise HTTPException(502, "AI sedang tidak bisa dihubungi, coba lagi")


def own_session(session_id: str, user_id: str, session: Session, lock: bool = False) -> InspectionSession:
    query = select(InspectionSession).where(
        InspectionSession.id == session_id, InspectionSession.user_id == user_id
    )
    if lock:
        query = query.with_for_update()
    inspection = session.exec(query).first()
    if inspection is None:
        raise HTTPException(404, "Data tidak ditemukan")
    return inspection


def items_of(session_id: str, session: Session) -> list[InspectionItem]:
    query = select(InspectionItem).where(InspectionItem.session_id == session_id)
    return list(session.exec(query.order_by(InspectionItem.created_at)).all())


def run_of(inspection: InspectionSession, session: Session) -> WorkflowRun:
    query = select(WorkflowRun).where(
        WorkflowRun.user_id == inspection.user_id,
        WorkflowRun.device_id == inspection.device_id,
        WorkflowRun.workflow_type == "inspection",
    )
    for run in session.exec(query).all():
        if (run.context or {}).get("session_id") == inspection.id:
            return run
    raise HTTPException(409, "Data pemeriksaan tidak lengkap, mulai pemeriksaan baru")


def to_device_info(device: Device) -> Perangkat:
    category = device.category if device.category in CATEGORIES else "other"
    return Perangkat(category=category, brand=device.brand, model=device.model)


def state(inspection_id: str, user_id: str, session: Session) -> InspectionState:
    inspection = own_session(inspection_id, user_id, session)
    items = items_of(inspection.id, session)
    current = next((i for i in items if i.status in OPEN), None)
    public = None
    if current:
        step = InspectionStep.model_validate(run_of(inspection, session).context["langkah"])
        public = ItemPublic(
            id=current.id,
            hint=current.notes,
            **step.model_dump(include={"title", "steps", "question", "input_type", "options", "needs_photo"}),
        )
    return InspectionState(
        session_id=inspection.id,
        device_id=inspection.device_id,
        inspection_type=inspection.inspection_type,
        status=inspection.status,
        item=public,
        checked=[
            CheckedItem(id=i.id, item_key=i.item_key, result=i.result, status=i.status, notes=i.notes)
            for i in items
            if i.status not in OPEN
        ],
    )


def advance(inspection_id: str, user_id: str, session: Session) -> None:
    """Minta item berikutnya ke AI. Tidak melakukan apa-apa kalau masih ada item terbuka."""
    inspection = own_session(inspection_id, user_id, session)
    items = items_of(inspection.id, session)
    if inspection.status != SessionStatus.in_progress or any(i.status in OPEN for i in items):
        return
    device = to_device_info(session.get(Device, inspection.device_id))
    kind = inspection.inspection_type.value
    done = [{"item_key": i.item_key, "result": i.result.value, "notes": i.notes} for i in items]

    session.close()  # jangan tahan koneksi database selama menunggu AI
    step = ask_ai(buat_langkah, device, kind, done)

    inspection = own_session(inspection_id, user_id, session, lock=True)
    # Permintaan lain mungkin sudah membuat item selama AI berjalan
    if inspection.status != SessionStatus.in_progress or any(
        i.status in OPEN for i in items_of(inspection.id, session)
    ):
        session.rollback()
        return
    run = run_of(inspection, session)
    if step is None:
        inspection.status = SessionStatus.completed
        inspection.completed_at = run.completed_at = utc_now()
        run.status = WorkflowStatus.completed
        run.current_step = None
    else:
        item = InspectionItem(
            session_id=inspection.id,
            item_key=step.item_key,
            instruction=teks_instruksi(step),
            input_type=InputType(step.input_type),
        )
        session.add(item)
        session.flush()
        run.context = {"session_id": inspection.id, "item_id": item.id, "langkah": step.model_dump()}
        run.current_step = step.item_key
        run.status = WorkflowStatus.waiting_for_user
        session.add(item)
    session.add(inspection)
    session.add(run)
    session.commit()


def open_item(inspection_id: str, item_id: str, user_id: str, session: Session, lock: bool = False):
    inspection = own_session(inspection_id, user_id, session)
    query = select(InspectionItem).where(
        InspectionItem.id == item_id, InspectionItem.session_id == inspection.id
    )
    if lock:
        query = query.with_for_update()
    item = session.exec(query).first()
    if item is None:
        raise HTTPException(404, "Item tidak ditemukan")
    if inspection.status != SessionStatus.in_progress or item.status not in OPEN:
        raise HTTPException(409, "Item ini sudah selesai diperiksa")
    return inspection, item


def save_result(
    inspection_id: str,
    item_id: str,
    user_id: str,
    result: HasilPemeriksaan,
    session: Session,
    answer: str | None = None,
    photo_id: str | None = None,
) -> None:
    inspection, item = open_item(inspection_id, item_id, user_id, session, lock=True)
    item.result = ItemResult(result.result)
    item.status = ItemStatus(result.status)
    item.notes = result.notes
    item.user_input = answer or item.user_input
    session.add(item)
    if photo_id:
        record = get_own_file(photo_id, session.get(User, user_id), session)
        record.inspection_item_id = item.id
        record.device_id = inspection.device_id
        record.file_type = FileType.inspection_evidence
        session.add(record)
    for fact in result.facts:
        session.add(
            Fact(
                device_id=inspection.device_id,
                inspection_item_id=item.id,
                evidence_file_id=photo_id,
                recorded_by=user_id,
                fact_key=fact.fact_key,
                fact_value=fact.fact_value,
                source=FactSource(fact.source),
                status=FactStatus(fact.status),
            )
        )
    session.commit()


def step_for(inspection_id: str, item_id: str, user_id: str, session: Session):
    inspection, _ = open_item(inspection_id, item_id, user_id, session)
    context = run_of(inspection, session).context
    if context.get("item_id") != item_id:
        raise HTTPException(409, "Item ini bukan item yang sedang diperiksa")
    return InspectionStep.model_validate(context["langkah"]), inspection.inspection_type.value


@router.post("", response_model=InspectionState, status_code=201)
def start(
    body: StartRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    device = session.get(Device, body.device_id)
    if device is None:
        raise HTTPException(404, "Perangkat tidak ditemukan")
    ensure_owner(device.created_by, user)
    user_id = user.id

    inspection = InspectionSession(
        device_id=device.id,
        user_id=user_id,
        inspection_type=body.inspection_type,
        status=SessionStatus.in_progress,
    )
    session.add(inspection)
    session.flush()
    inspection_id = inspection.id
    session.add(
        WorkflowRun(
            user_id=user_id,
            device_id=device.id,
            workflow_type="inspection",
            context={"session_id": inspection_id},
        )
    )
    session.commit()
    try:
        advance(inspection_id, user_id, session)
    except HTTPException as error:
        # Sesi sudah tersimpan: kirim id-nya supaya bisa dilanjutkan lewat /next
        if error.status_code != 502:
            raise
    return state(inspection_id, user_id, session)


@router.get("/{session_id}", response_model=InspectionState)
def get_inspection(
    session_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return state(session_id, user.id, session)


@router.post("/{session_id}/next", response_model=InspectionState)
def next_item(
    session_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Coba lagi kalau item berikutnya gagal dibuat."""
    user_id = user.id
    advance(session_id, user_id, session)
    return state(session_id, user_id, session)


@router.post("/{session_id}/answer", response_model=InspectionState)
def answer_item(
    session_id: str,
    body: AnswerRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    user_id = user.id
    step, kind = step_for(session_id, body.item_id, user_id, session)
    session.close()
    result = ask_ai(cek_jawaban, step, body.answer, kind)
    save_result(session_id, body.item_id, user_id, result, session, answer=body.answer)
    return continue_after(session_id, user_id, session)


@router.post("/{session_id}/photo", response_model=InspectionState)
def photo_item(
    session_id: str,
    body: PhotoRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    user_id = user.id
    step, _ = step_for(session_id, body.item_id, user_id, session)
    [(data, mime_type)] = load_photos([body.photo_id], user, session)
    session.close()
    result = ask_ai(cek_foto, step, data, mime_type)
    save_result(session_id, body.item_id, user_id, result, session, photo_id=body.photo_id)
    return continue_after(session_id, user_id, session)


def continue_after(session_id: str, user_id: str, session: Session) -> InspectionState:
    """Hasil item sudah tersimpan. Kalau item berikutnya gagal dibuat, klien memakai /next."""
    try:
        advance(session_id, user_id, session)
    except HTTPException as error:
        if error.status_code != 502:
            raise
    return state(session_id, user_id, session)
