"""Input/output agen AI (Pydantic). Disepakati bersama antara app/ dan ai/."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal["phone", "tablet", "laptop", "camera", "console", "other"]


class DeviceInput(BaseModel):
    """Data seadanya dari pembeli, misalnya disalin dari Facebook Marketplace."""

    model_config = ConfigDict(str_strip_whitespace=True)

    listing_text: str | None = Field(default=None, max_length=5000)
    photo_ids: list[str] = Field(default_factory=list, max_length=5)  # files.id
    asking_price: int = Field(gt=0, description="Harga yang diminta penjual, Rupiah")
    need: str | None = Field(default=None, max_length=300)
    budget: int | None = Field(default=None, gt=0)
    listing_url: str | None = Field(default=None, max_length=2000)  # rujukan saja

    @model_validator(mode="after")
    def butuh_teks_atau_foto(self):
        if not (self.listing_text or self.photo_ids):
            raise ValueError("Isi teks iklan atau unggah foto")
        return self


class DeviceGuess(BaseModel):
    """Tebakan agen. Wajib dikonfirmasi pengguna sebelum dipakai."""

    category: Category
    brand: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=150)
    specs: dict[str, str] = Field(default_factory=dict)
    confidence: Literal["low", "medium", "high"]
    unknowns: list[str] = Field(default_factory=list)  # hal yang belum diketahui
    next_question: str | None = Field(default=None, max_length=300)  # satu permintaan berikutnya
    alternatives: list[str] = Field(default_factory=list, max_length=5)  # kemungkinan model lain


class InspectionStep(BaseModel):
    """Satu item pemeriksaan: daftar langkah, lalu satu pertanyaan."""

    item_key: str = Field(max_length=100)  # mis. "battery_compartment"
    title: str = Field(max_length=100)
    steps: list[str] = Field(min_length=1, max_length=6)
    question: str = Field(max_length=300)
    input_type: Literal["text", "image", "boolean", "number", "multiple"]
    options: list[str] = Field(default_factory=list)  # untuk input_type "multiple"
    needs_photo: bool = False
    can_skip: bool = True
