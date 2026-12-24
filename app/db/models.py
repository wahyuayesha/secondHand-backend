"""
SecondLife ID - skema database inti (Tahap 1: Fondasi)
SQLModel + PostgreSQL. Migrasi dikelola dengan Alembic.

ERD (ringkas):

  users 1---* devices            (owner_id)
  users 1---* listings           (seller_id)
  users 1---* buyer_preferences  (user_id)
  users 1---* files              (owner_id)
  devices 1---* listings
  devices 1---* facts
  devices 1---* files
  transactions *---1 devices, listings(opsional)
  transactions *---1 users (seller_id, buyer_id)
  transactions 1---* facts            (fakta/temuan khusus transaksi, mis. hasil COD)
  transactions 1---* buyer_preferences (opsional: preferensi per transaksi)
  facts *---0..1 files (evidence_file_id)

Ditunda ke tahap berikutnya: messages, seller_questions,
price_estimates, reports.
"""
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4

from sqlalchemy import Column, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- Enums

class Role(str, Enum):
    seller = "seller"
    buyer = "buyer"
    both = "both"


class DeviceCategory(str, Enum):
    smartphone = "smartphone"
    camera = "camera"
    # ekspansi nanti: laptop, tablet


class TransactionState(str, Enum):
    draft = "draft"                # penjual menyiapkan listing
    seller_ready = "seller_ready"  # listing disetujui penjual
    pre_cod = "pre_cod"            # pembeli analisis + klarifikasi
    live_cod = "live_cod"          # pemeriksaan langsung
    decided = "decided"            # pembeli memutuskan
    completed = "completed"        # hasil dikonfirmasi
    cancelled = "cancelled"


# Transisi yang sah; dicek di service layer, bukan di DB.
ALLOWED_TRANSITIONS: dict[TransactionState, set[TransactionState]] = {
    TransactionState.draft: {TransactionState.seller_ready, TransactionState.cancelled},
    TransactionState.seller_ready: {TransactionState.pre_cod, TransactionState.cancelled},
    TransactionState.pre_cod: {TransactionState.live_cod, TransactionState.cancelled},
    TransactionState.live_cod: {TransactionState.decided, TransactionState.cancelled},
    TransactionState.decided: {TransactionState.completed, TransactionState.cancelled},
    TransactionState.completed: set(),
    TransactionState.cancelled: set(),
}


class PreferenceType(str, Enum):
    must_have = "must_have"
    priority = "priority"
    constraint = "constraint"


class FactSource(str, Enum):
    """Asal informasi. Kunci prinsip 'bedakan klaim, tes, bukti, data eksternal'."""
    seller_claim = "seller_claim"
    user_test = "user_test"
    visual_evidence = "visual_evidence"
    external_data = "external_data"


class FactStatus(str, Enum):
    verified = "verified"
    unverified = "unverified"
    contradicted = "contradicted"
    unknown = "unknown"  # ditandai belum diketahui, bukan diasumsikan


# --------------------------------------------------------------- Tabel

class User(SQLModel, table=True):
    __tablename__ = "users"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    email: str = Field(index=True, unique=True)
    password_hash: str
    display_name: str
    role: Role = Field(default=Role.both)
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class Device(SQLModel, table=True):
    __tablename__ = "devices"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID = Field(foreign_key="users.id", index=True)
    category: DeviceCategory
    brand: Optional[str] = None
    model: Optional[str] = None
    variant: Optional[str] = None  # mis. 8/256GB
    # Spesifikasi awal dari identify_device; bentuk beda per kategori
    specs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB))
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class Listing(SQLModel, table=True):
    __tablename__ = "listings"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    seller_id: UUID = Field(foreign_key="users.id", index=True)
    device_id: UUID = Field(foreign_key="devices.id", index=True)
    title: Optional[str] = None
    description: Optional[str] = None  # draf AI, wajib disetujui penjual
    asking_price: Optional[int] = None  # rupiah
    approved_by_seller: bool = False
    # Opsional: asal listing bila pembeli menempel tautan/teks manual
    source_url: Optional[str] = None
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class Transaction(SQLModel, table=True):
    __tablename__ = "transactions"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    device_id: UUID = Field(foreign_key="devices.id", index=True)
    listing_id: Optional[UUID] = Field(default=None, foreign_key="listings.id")
    seller_id: UUID = Field(foreign_key="users.id", index=True)
    buyer_id: Optional[UUID] = Field(default=None, foreign_key="users.id", index=True)
    state: TransactionState = Field(default=TransactionState.draft, index=True)
    final_price: Optional[int] = None  # diisi bila hasil dikonfirmasi
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )
    updated_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class BuyerPreference(SQLModel, table=True):
    __tablename__ = "buyer_preferences"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    transaction_id: Optional[UUID] = Field(
        default=None, foreign_key="transactions.id", index=True
    )
    type: PreferenceType
    text: str  # kalimat asli, mis. "harus ada built-in flash"
    # Hasil parsing AI, mis. {"feature": "built_in_flash"} atau {"max_price": 5000000}
    parsed: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB))
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class FileRecord(SQLModel, table=True):
    __tablename__ = "files"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID = Field(foreign_key="users.id", index=True)
    device_id: Optional[UUID] = Field(default=None, foreign_key="devices.id", index=True)
    storage_key: str  # path/key di object storage S3-compatible
    content_type: str
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )


class Fact(SQLModel, table=True):
    """
    Satu informasi tentang perangkat (kondisi, kelengkapan, hasil tes).
    Baris fleksibel supaya checklist smartphone dan kamera bisa beda
    tanpa ubah skema.
    """
    __tablename__ = "facts"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    device_id: UUID = Field(foreign_key="devices.id", index=True)
    transaction_id: Optional[UUID] = Field(
        default=None, foreign_key="transactions.id", index=True
    )
    key: str = Field(index=True)  # mis. "shutter_count", "autofocus", "battery_health"
    value: Any = Field(default=None, sa_column=Column(JSONB))
    source: FactSource
    status: FactStatus = Field(default=FactStatus.unverified)
    evidence_file_id: Optional[UUID] = Field(default=None, foreign_key="files.id")
    recorded_by: Optional[UUID] = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(
        default_factory=utcnow, sa_column=Column(DateTime(timezone=True))
    )
