"""Pemeriksaan adaptif, dipakai penjual dan pembeli."""
import base64

from ai import prompts
from ai.client import tanya_llm
from ai.schemas import (
    Checklist, FaktaBaru, HasilPemeriksaan, InspectionType, Langkah,
    PenilaianFoto, PenilaianJawaban, Perangkat,
)


def buat_checklist(perangkat: Perangkat, inspection_type: InspectionType) -> Checklist:
    prompt = prompts.CHECKLIST.format(
        peran=prompts.PERAN[inspection_type], data=perangkat.model_dump_json()
    )
    return tanya_llm(prompt, Checklist)


def _belum_jelas(hint: str) -> HasilPemeriksaan:
    return HasilPemeriksaan(
        result="unknown", status="in_progress", notes=hint, facts=[]
    )


def cek_foto(langkah: Langkah, foto: bytes, mime_type: str = "image/jpeg") -> HasilPemeriksaan:
    masukan = [
        {"type": "text", "text": prompts.CEK_FOTO.format(instruction=langkah.instruction)},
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


def cek_jawaban(langkah: Langkah, jawaban: str,
                inspection_type: InspectionType) -> HasilPemeriksaan:
    prompt = prompts.CEK_JAWABAN.format(
        instruction=langkah.instruction, jawaban=jawaban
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
