"""Deteksi perangkat dari teks dan/atau foto."""
import base64
import json

from ai import prompts
from ai.client import tanya_llm
from ai.schemas import DeviceGuess

MAKS_PUTARAN = 3  # batas permintaan lanjutan ke pengguna


def kenali(teks: str | None = None, foto: list[tuple[bytes, str]] | None = None,
           riwayat: list[dict] | None = None) -> DeviceGuess:
    """Tebak perangkat. Hasilnya WAJIB dikonfirmasi pengguna sebelum disimpan.

    foto    : daftar (isi_file, mime_type), semua foto yang sudah dikirim
    riwayat : [{"permintaan": ..., "jawaban": ...}], satu per putaran lanjutan
    """
    foto, riwayat = foto or [], riwayat or []
    if not (teks or foto):
        raise ValueError("Isi teks atau unggah foto")

    data = json.dumps({"teks": teks, "tanya_jawab": riwayat}, ensure_ascii=False)
    masukan = [{"type": "text", "text": prompts.KENALI.format(data=data)}]
    masukan += [
        {"type": "image", "data": base64.b64encode(isi).decode("utf-8"), "mime_type": mime}
        for isi, mime in foto
    ]
    tebakan = tanya_llm(masukan, DeviceGuess)

    # Batas putaran ditegakkan di kode, bukan diserahkan ke AI.
    if len(riwayat) >= MAKS_PUTARAN:
        tebakan.next_question = None
        if tebakan.confidence != "high":
            if tebakan.model and tebakan.model not in tebakan.alternatives:
                tebakan.alternatives = [tebakan.model, *tebakan.alternatives][:5]
            tebakan.model = None
    return tebakan
