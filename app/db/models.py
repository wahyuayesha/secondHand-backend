"""
SecondLife - model database (SQLModel + MySQL, utf8mb4).
Mengikuti skema SQL `secondlife`, 13 tabel.
"""
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import CHAR, JSON, TIMESTAMP, BigInteger, CheckConstraint, Column, DateTime, Index, Text, text
from sqlmodel import Field, SQLModel

MYSQL = {"mysql_engine": "InnoDB"}  # collation ikut bawaan database


def new_id() -> str:
    return str(uuid4())


def pk():
    return Field(default_factory=new_id, primary_key=True, sa_type=CHAR(36))


def fk(target: str):
    """Foreign key wajib (NOT NULL)."""
    return Field(foreign_key=target, sa_type=CHAR(36))


def fk_opt(target: str):
    """Foreign key opsional."""
    return Field(default=None, foreign_key=target, sa_type=CHAR(36))


def created_field():
    return Field(default=None, sa_type=TIMESTAMP, sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP")})


def updated_field():
    return Field(
        default=None,
        sa_type=TIMESTAMP,
        sa_column_kwargs={"server_default": text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")},
    )


def json_field():
    return Field(default=None, sa_type=JSON(none_as_null=True))


# ---------------------------------------------------------------- Enums

class ReportStatus(str, Enum):
    draft = "draft"
    pending_approval = "pending_approval"
    approved = "approved"
    archived = "archived"


class InspectionType(str, Enum):
    seller = "seller"
    buyer_pre_cod = "buyer_pre_cod"
    buyer_live_cod = "buyer_live_cod"


class SessionStatus(str, Enum):
    not_started = "not_started"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"


class InputType(str, Enum):
    text = "text"
    image = "image"
    boolean = "boolean"
    number = "number"
    multiple = "multiple"


class ItemResult(str, Enum):
    passed = "passed"
    failed = "failed"
    warning = "warning"
    unknown = "unknown"


class ItemStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"
    skipped = "skipped"


class FileType(str, Enum):
    device_photo = "device_photo"
    inspection_evidence = "inspection_evidence"
    other = "other"


class FactSource(str, Enum):
    seller_claim = "seller_claim"
    buyer_observation = "buyer_observation"
    ai_inference = "ai_inference"
    external_source = "external_source"


class FactStatus(str, Enum):
    unverified = "unverified"
    verified = "verified"
    disputed = "disputed"
    unknown = "unknown"


class ContextType(str, Enum):
    seller_assistance = "seller_assistance"
    buyer_assistance = "buyer_assistance"


class SenderType(str, Enum):
    user = "user"
    assistant = "assistant"
    system = "system"


class WorkflowStatus(str, Enum):
    pending = "pending"
    running = "running"
    waiting_for_user = "waiting_for_user"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


# --------------------------------------------------------------- Tabel

class User(SQLModel, table=True):
    __tablename__ = "users"
    __table_args__ = (MYSQL,)

    id: str = pk()
    email: str = Field(max_length=255, unique=True)
    password_hash: str = Field(max_length=255)
    display_name: str = Field(max_length=100)
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class Device(SQLModel, table=True):
    __tablename__ = "devices"
    __table_args__ = (Index("idx_devices_created_by", "created_by"), MYSQL)

    id: str = pk()
    created_by: str = fk("users.id")
    category: str = Field(max_length=50)
    brand: Optional[str] = Field(default=None, max_length=100)
    model: Optional[str] = Field(default=None, max_length=150)
    variant: Optional[str] = Field(default=None, max_length=150)
    specs: Optional[dict[str, Any]] = json_field()
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class ItemReport(SQLModel, table=True):
    __tablename__ = "item_reports"
    __table_args__ = (
        Index("idx_reports_seller", "seller_id"),
        Index("idx_reports_device", "device_id"),
        MYSQL,
    )

    id: str = pk()
    device_id: str = fk("devices.id")
    seller_id: str = fk("users.id")
    title: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = Field(default=None, sa_type=Text)
    asking_price: Optional[int] = Field(default=None, sa_type=BigInteger)
    currency: str = Field(default="IDR", max_length=10, sa_column_kwargs={"server_default": "IDR"})
    status: ReportStatus = Field(default=ReportStatus.draft, sa_column_kwargs={"server_default": "draft"})
    external_listing_url: Optional[str] = Field(default=None, sa_type=Text)
    approved_at: Optional[datetime] = Field(default=None, sa_type=DateTime)
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class InspectionSession(SQLModel, table=True):
    __tablename__ = "inspection_sessions"
    __table_args__ = (Index("idx_inspection_user", "user_id"), MYSQL)

    id: str = pk()
    device_id: str = fk("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    user_id: str = fk("users.id")
    inspection_type: InspectionType
    status: SessionStatus = Field(
        default=SessionStatus.not_started, sa_column_kwargs={"server_default": "not_started"}
    )
    created_at: Optional[datetime] = created_field()
    completed_at: Optional[datetime] = Field(default=None, sa_type=DateTime)


class InspectionItem(SQLModel, table=True):
    __tablename__ = "inspection_items"
    __table_args__ = (Index("idx_inspection_session_items", "session_id"), MYSQL)

    id: str = pk()
    session_id: str = fk("inspection_sessions.id")
    item_key: str = Field(max_length=100)
    instruction: str = Field(sa_type=Text)
    input_type: InputType
    user_input: Optional[str] = Field(default=None, sa_type=Text)
    result: ItemResult = Field(default=ItemResult.unknown, sa_column_kwargs={"server_default": "unknown"})
    status: ItemStatus = Field(default=ItemStatus.pending, sa_column_kwargs={"server_default": "pending"})
    notes: Optional[str] = Field(default=None, sa_type=Text)
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class FileRecord(SQLModel, table=True):
    __tablename__ = "files"
    __table_args__ = (MYSQL,)

    id: str = pk()
    owner_id: str = fk("users.id")
    device_id: Optional[str] = fk_opt("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    inspection_item_id: Optional[str] = fk_opt("inspection_items.id")
    storage_key: str = Field(max_length=500)
    content_type: Optional[str] = Field(default=None, max_length=100)
    file_type: FileType = Field(default=FileType.other, sa_column_kwargs={"server_default": "other"})
    # Nama "metadata" dipakai SQLAlchemy, jadi atributnya "meta" (kolom tetap "metadata")
    meta: Optional[dict[str, Any]] = Field(default=None, sa_column=Column("metadata", JSON(none_as_null=True)))
    created_at: Optional[datetime] = created_field()


class Fact(SQLModel, table=True):
    __tablename__ = "facts"
    __table_args__ = (Index("idx_facts_device", "device_id"), MYSQL)

    id: str = pk()
    device_id: str = fk("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    inspection_item_id: Optional[str] = fk_opt("inspection_items.id")
    evidence_file_id: Optional[str] = fk_opt("files.id")
    recorded_by: Optional[str] = fk_opt("users.id")
    fact_key: str = Field(max_length=100)
    fact_value: Any = Field(sa_column=Column(JSON, nullable=False))
    source: FactSource
    status: FactStatus = Field(default=FactStatus.unverified, sa_column_kwargs={"server_default": "unverified"})
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class BuyerPreference(SQLModel, table=True):
    __tablename__ = "buyer_preferences"
    __table_args__ = (MYSQL,)

    id: str = pk()
    user_id: str = fk("users.id")
    type: str = Field(max_length=100)
    description: Optional[str] = Field(default=None, sa_type=Text)
    parsed: Optional[dict[str, Any]] = json_field()
    is_active: bool = Field(default=True, sa_column_kwargs={"server_default": text("1")})
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"
    __table_args__ = (Index("idx_conversations_user", "user_id"), MYSQL)

    id: str = pk()
    user_id: str = fk("users.id")
    device_id: Optional[str] = fk_opt("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    context_type: ContextType
    provider: Optional[str] = Field(default=None, max_length=50)
    provider_conversation_id: Optional[str] = Field(default=None, max_length=255)
    created_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()


class Message(SQLModel, table=True):
    __tablename__ = "messages"
    __table_args__ = (Index("idx_messages_conversation", "conversation_id"), MYSQL)

    id: str = pk()
    conversation_id: str = fk("conversations.id")
    sender_type: SenderType
    content: str = Field(sa_type=Text)
    meta: Optional[dict[str, Any]] = Field(default=None, sa_column=Column("metadata", JSON(none_as_null=True)))
    created_at: Optional[datetime] = created_field()


class WorkflowRun(SQLModel, table=True):
    __tablename__ = "workflow_runs"
    __table_args__ = (Index("idx_workflow_status", "status"), MYSQL)

    id: str = pk()
    user_id: str = fk("users.id")
    device_id: Optional[str] = fk_opt("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    conversation_id: Optional[str] = fk_opt("conversations.id")
    workflow_type: str = Field(max_length=100)
    current_step: Optional[str] = Field(default=None, max_length=100)
    status: WorkflowStatus = Field(default=WorkflowStatus.pending, sa_column_kwargs={"server_default": "pending"})
    context: Optional[dict[str, Any]] = json_field()
    started_at: Optional[datetime] = created_field()
    updated_at: Optional[datetime] = updated_field()
    completed_at: Optional[datetime] = Field(default=None, sa_type=DateTime)


class PriceEstimate(SQLModel, table=True):
    __tablename__ = "price_estimates"
    __table_args__ = (
        CheckConstraint("estimated_min >= 0 AND estimated_max >= estimated_min", name="chk_estimated_price"),
        Index("idx_price_device", "device_id"),
        MYSQL,
    )

    id: str = pk()
    device_id: str = fk("devices.id")
    report_id: Optional[str] = fk_opt("item_reports.id")
    user_id: str = fk("users.id")
    estimated_min: int = Field(sa_type=BigInteger)
    estimated_max: int = Field(sa_type=BigInteger)
    currency: str = Field(default="IDR", max_length=10, sa_column_kwargs={"server_default": "IDR"})
    reasoning: Optional[str] = Field(default=None, sa_type=Text)
    created_at: Optional[datetime] = created_field()


class PriceComparable(SQLModel, table=True):
    __tablename__ = "price_comparables"
    __table_args__ = (CheckConstraint("price >= 0", name="chk_comparable_price"), MYSQL)

    id: str = pk()
    price_estimate_id: str = fk("price_estimates.id")
    source_name: Optional[str] = Field(default=None, max_length=150)
    source_url: Optional[str] = Field(default=None, sa_type=Text)
    model: Optional[str] = Field(default=None, max_length=150)
    device_condition: Optional[str] = Field(default=None, max_length=100)
    price: int = Field(sa_type=BigInteger)
    currency: str = Field(default="IDR", max_length=10, sa_column_kwargs={"server_default": "IDR"})
    collected_at: Optional[datetime] = Field(default=None, sa_type=DateTime)


class SupportMessage(SQLModel, table=True):
    """Pesan "Hubungi Kami" dan "Kirim Masukan"."""

    __tablename__ = "support_messages"
    __table_args__ = (MYSQL,)

    id: str = pk()
    user_id: str = fk("users.id")  # nama dan email pengirim diambil dari tabel users
    kind: str = Field(max_length=20)
    category: Optional[str] = Field(default=None, max_length=20)
    message: str = Field(sa_type=Text)
    created_at: Optional[datetime] = created_field()


class RefreshToken(SQLModel, table=True):
    __tablename__ = "refresh_tokens"
    __table_args__ = (MYSQL,)

    id: str = pk()
    user_id: str = fk("users.id")
    token_hash: str = Field(sa_type=CHAR(64), unique=True)  # token asli tidak disimpan
    expires_at: datetime = Field(sa_type=DateTime)  # UTC
    revoked_at: Optional[datetime] = Field(default=None, sa_type=DateTime)
    created_at: Optional[datetime] = created_field()
