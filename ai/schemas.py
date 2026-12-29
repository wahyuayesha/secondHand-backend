"""Bentuk data AI. Nama dan nilainya mengikuti secondlife.sql."""
from typing import Literal

from pydantic import BaseModel, Field

InspectionType = Literal["seller", "buyer_pre_cod", "buyer_live_cod"]
InputType = Literal["image", "text", "boolean", "number"]
Result = Literal["passed", "failed", "warning", "unknown"]
ItemStatus = Literal["pending", "in_progress", "completed", "skipped"]
Source = Literal["seller_claim", "buyer_observation", "ai_inference", "external_source"]
FactStatus = Literal["unverified", "verified", "disputed", "unknown"]
Category = Literal["camera", "smartphone", "laptop", "tablet", "other"]


class Fakta(BaseModel):
    fact_key: str      # mis. "shutter_count"
    fact_value: str


class FaktaBaru(Fakta):
    source: Source     # diisi kode, bukan AI
    status: FactStatus = "unverified"


# ---------- Penjual: listing ----------

class AnalisisInput(BaseModel):
    deskripsi: str


class AnalisisOutput(BaseModel):
    category: Category | None
    brand: str | None
    model: str | None
    fakta: list[Fakta]
    info_belum_ada: list[str]
    pertanyaan: list[str]


class DraftInput(BaseModel):
    fakta: list[Fakta]            # sudah dikonfirmasi penjual
    belum_diketahui: list[str]


class DraftOutput(BaseModel):
    title: str
    description: str


# ---------- Pemeriksaan ----------

class Perangkat(BaseModel):
    category: Category
    brand: str | None = None
    model: str | None = None


class Langkah(BaseModel):
    item_key: str = Field(description="id singkat, mis. 'baterai_terbaca'")
    instruction: str = Field(description="teks yang tampil di layar")
    input_type: InputType


class Checklist(BaseModel):
    items: list[Langkah]


class PenilaianFoto(BaseModel):
    """Jawaban mentah AI untuk foto."""
    sesuai: bool = Field(description="foto sesuai permintaan dan cukup jelas")
    result: Literal["passed", "warning", "failed"]
    hint: str
    temuan: list[str] = Field(description="dugaan kerusakan yang terlihat")


class PenilaianJawaban(BaseModel):
    """Jawaban mentah AI untuk jawaban pengguna."""
    jelas: bool = Field(description="jawaban cukup untuk dinilai")
    result: Literal["passed", "warning", "failed"]
    fact_value: str
    hint: str


class HasilPemeriksaan(BaseModel):
    """Yang disimpan backend ke inspection_items dan facts."""
    result: Result
    status: ItemStatus
    notes: str
    facts: list[FaktaBaru]
