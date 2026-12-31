"""Pemeriksaan adaptif satu item per giliran, dipakai penjual dan pembeli."""
import base64
import json

from ai import prompts
from ai.client import tanya_llm
from ai.schemas import (
    FaktaBaru, HasilPemeriksaan, InspectionStep, InspectionType, LangkahBerikut,
    PenilaianFoto, PenilaianJawaban, Perangkat,
)

MAKS_ITEM = 8
TIDAK_BISA = {"lewati", "tidak bisa dicek"}


def buat_langkah(perangkat: Perangkat, inspection_type: InspectionType,
                 sudah: list[dict] | None = None) -> InspectionStep | None:
    """Item berikutnya, atau None kalau pemeriksaan selesai.

    sudah: [{"item_key": ..., "result": ..., "notes": ...}] dari item sebelumnya
    """
    sudah = sudah or []
    if len(sudah) >= MAKS_ITEM:
        return None
    dipakai = {s["item_key"] for s in sudah}
    prompt = prompts.LANGKAH.format(
        peran=prompts.PERAN[inspection_type],
        perangkat=perangkat.model_dump_json(),
        sudah=json.dumps(sudah, ensure_ascii=False),
    )
    hasil = tanya_llm(prompt, LangkahBerikut)
    if hasil.selesai or hasil.langkah is None or hasil.langkah.item_key in dipakai:
        return None
    hasil.langkah.can_skip = True  # pengguna selalu boleh melewati
    return hasil.langkah


def teks_instruksi(langkah: InspectionStep) -> str:
    """Untuk kolom inspection_items.instruction."""
    nomor = [f"{i}. {s}" for i, s in enumerate(langkah.steps, 1)]
    return "\n".join([langkah.title, *nomor, langkah.question])


def lewati(catatan: str = "Tidak diperiksa") -> HasilPemeriksaan:
    return HasilPemeriksaan(result="unknown", status="skipped", notes=catatan, facts=[])


def _belum_jelas(hint: str) -> HasilPemeriksaan:
    return HasilPemeriksaan(
        result="unknown", status="in_progress", notes=hint, facts=[]
    )


def cek_foto(langkah: InspectionStep, foto: bytes,
             mime_type: str = "image/jpeg") -> HasilPemeriksaan:
    masukan = [
        {"type": "text",
         "text": prompts.CEK_FOTO.format(instruction=teks_instruksi(langkah))},
        {
            "type": "image",
            "data": base64.b64encode(foto).decode("utf-8"),
            "mime_type": mime_type,
        },
    ]
    nilai = tanya_llm(masukan, PenilaianFoto)
    if not nilai.sesuai:
        return _belum_jelas(nilai.hint)
    return HasilPemeriksaan(
        result=nilai.result,
        status="completed",
        notes=nilai.hint,
        facts=[
            FaktaBaru(fact_key=langkah.item_key, fact_value=t, source="ai_inference")
            for t in nilai.temuan
        ],
    )


def cek_jawaban(langkah: InspectionStep, jawaban: str,
                inspection_type: InspectionType) -> HasilPemeriksaan:
    if jawaban.strip().lower() in TIDAK_BISA:
        return lewati()
    prompt = prompts.CEK_JAWABAN.format(
        instruction=teks_instruksi(langkah), jawaban=jawaban
    )
    nilai = tanya_llm(prompt, PenilaianJawaban)
    if not nilai.jelas:
        return _belum_jelas(nilai.hint)
    # Saat Pre-COD, informasinya berasal dari penjual.
    source = "buyer_observation" if inspection_type == "buyer_live_cod" else "seller_claim"
    return HasilPemeriksaan(
        result=nilai.result,
        status="completed",
        notes=nilai.hint,
        facts=[FaktaBaru(fact_key=langkah.item_key,
                         fact_value=nilai.fact_value, source=source)],
    )
