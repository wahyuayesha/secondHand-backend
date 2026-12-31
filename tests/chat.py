"""Chatbot pemeriksaan di terminal. Jalankan: python -m tests.chat"""
import logging
import mimetypes
import os

from dotenv import load_dotenv

from ai.device import kenali
from ai.inspection import buat_langkah, cek_foto, cek_jawaban, lewati
from ai.schemas import Perangkat

MODE = {"1": "seller", "2": "buyer_pre_cod", "3": "buyer_live_cod"}
KATEGORI = ("phone", "tablet", "laptop", "camera", "console", "other")


def tanya(teks: str) -> str:
    jawaban = input(f"{teks}\nKamu> ").strip()
    if jawaban.lower() == "keluar":
        raise KeyboardInterrupt
    return jawaban


def pilih(teks: str, pilihan) -> str:
    while True:
        jawaban = tanya(teks).lower()
        if jawaban in pilihan:
            return jawaban
        print("Pilihannya:", ", ".join(pilihan))


def baca_foto(jawaban: str):
    """(isi, mime) kalau jawaban adalah file gambar, selain itu None."""
    path = jawaban.strip("\"'")
    mime = mimetypes.guess_type(path)[0]
    if not (os.path.isfile(path) and (mime or "").startswith("image/")):
        return None
    with open(path, "rb") as f:
        return f.read(), mime


def kenali_perangkat() -> Perangkat:
    teks, foto, riwayat = None, [], []
    while not (teks or foto):
        awal = tanya("AI: Barang apa ini? Ketik keterangannya atau nama file foto.")
        if gambar := baca_foto(awal):
            foto.append(gambar)
        else:
            teks = awal or None

    while True:
        print("AI: Sebentar, aku kenali dulu...")
        tebakan = kenali(teks, foto, riwayat)
        if not tebakan.next_question:
            break
        jawaban = tanya(f"AI: {tebakan.next_question} (atau 'lewati')")
        if jawaban.lower() == "lewati":
            break
        if gambar := baca_foto(jawaban):
            foto.append(gambar)
            jawaban = "(foto dikirim)"
        riwayat.append({"permintaan": tebakan.next_question, "jawaban": jawaban})

    nama = " ".join(x for x in (tebakan.brand, tebakan.model) if x) or "model belum diketahui"
    print(f"AI: Tebakanku: {tebakan.category}, {nama} (keyakinan {tebakan.confidence})")
    if tebakan.alternatives:
        print("    Kemungkinan lain:", ", ".join(tebakan.alternatives))

    if pilih("Sudah benar? (ya/tidak)", ("ya", "tidak")) == "ya":
        return Perangkat(category=tebakan.category, brand=tebakan.brand, model=tebakan.model)
    category = pilih(f"Kategorinya? ({'/'.join(KATEGORI)})", KATEGORI)
    model = tanya("Merek dan model? (Enter kalau tidak tahu)") or None
    return Perangkat(category=category, model=model)


def nilai_jawaban(langkah, jawaban: str, mode: str):
    if jawaban.lower() in ("lewati", "tidak bisa dicek"):
        return lewati()
    if gambar := baca_foto(jawaban):
        return cek_foto(langkah, *gambar)
    if langkah.needs_photo or langkah.input_type == "image":
        print("AI: Item ini butuh foto. Ketik nama file fotonya, mis. foto.jpg")
        return None
    return cek_jawaban(langkah, jawaban, mode)


def obrolan(ringkasan: list) -> None:
    mode = MODE[pilih("Pilih mode: 1) penjual  2) Pre-COD  3) Live COD", MODE)]
    perangkat = kenali_perangkat()
    print("AI: Ketik 'lewati' untuk melompati, 'keluar' untuk berhenti.")

    while True:
        print("AI: Sebentar, aku siapkan pemeriksaan berikutnya...")
        langkah = buat_langkah(perangkat, mode, ringkasan)
        if langkah is None:
            print("AI: Pemeriksaan selesai.")
            return
        print(f"\n=== {langkah.title} ===")
        for i, step in enumerate(langkah.steps, 1):
            print(f"{i}. {step}")
        petunjuk = " (ketik nama file foto)" if (
            langkah.needs_photo or langkah.input_type == "image") else ""
        if langkah.options:
            petunjuk += f" [{' / '.join(langkah.options)}]"

        while True:
            jawaban = tanya(f"AI: {langkah.question}{petunjuk}")
            if not jawaban:
                continue
            try:
                hasil = nilai_jawaban(langkah, jawaban, mode)
            except Exception:
                print("AI: Gagal menghubungi Gemini. Coba kirim lagi atau ketik 'lewati'.")
                continue
            if hasil is None:
                continue
            print(f"AI: ({hasil.result}) {hasil.notes}")
            if hasil.status != "in_progress":
                ringkasan.append({"item_key": langkah.item_key,
                                  "result": hasil.result, "notes": hasil.notes})
                break


def main() -> None:
    load_dotenv()
    logging.basicConfig(format="   [%(message)s]")
    logging.getLogger("ai").setLevel(logging.INFO)
    ringkasan: list = []
    try:
        obrolan(ringkasan)
    except (KeyboardInterrupt, EOFError):
        print("\nAI: Oke, berhenti di sini.")
    except Exception as e:
        print(f"AI: Gagal menghubungi Gemini ({type(e).__name__}). Coba jalankan lagi.")
    if ringkasan:
        print("\n=== Ringkasan ===")
        for item in ringkasan:
            print(f"- {item['item_key']}: {item['result']}")


if __name__ == "__main__":
    main()
