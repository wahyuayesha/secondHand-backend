"""Chatbot pemeriksaan di terminal. Jalankan: python -m tests.chat"""
import logging
import mimetypes
import os

from dotenv import load_dotenv

from ai.inspection import buat_checklist, cek_foto, cek_jawaban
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


def periksa(langkah, jawaban: str, mode: str):
    if langkah.input_type != "image":
        return cek_jawaban(langkah, jawaban, mode)
    path = jawaban.strip("\"'")
    mime = mimetypes.guess_type(path)[0]
    if not os.path.isfile(path) or not (mime or "").startswith("image/"):
        print("AI: Langkah ini butuh foto. Ketik nama file fotonya, mis. foto.jpg")
        return None
    with open(path, "rb") as f:
        return cek_foto(langkah, f.read(), mime)


def obrolan(ringkasan: list) -> None:
    mode = MODE[pilih("Pilih mode: 1) penjual  2) Pre-COD  3) Live COD", MODE)]
    category = pilih(f"Perangkat apa? ({'/'.join(KATEGORI)})", KATEGORI)
    model = tanya("Merek dan model? (Enter kalau tidak tahu)") or None

    print("AI: Sebentar, aku susun langkah pemeriksaannya...")
    checklist = buat_checklist(Perangkat(category=category, model=model), mode)
    total = len(checklist.items)
    print("AI: Ketik 'lewati' untuk melompati, 'keluar' untuk berhenti.")

    for nomor, langkah in enumerate(checklist.items, 1):
        petunjuk = " (ketik nama file foto)" if langkah.input_type == "image" else ""
        while True:
            jawaban = tanya(f"\nAI: [{nomor}/{total}] {langkah.instruction}{petunjuk}")
            if jawaban.lower() == "lewati":
                ringkasan.append((langkah.item_key, "dilewati"))
                break
            if not jawaban:
                continue
            try:
                hasil = periksa(langkah, jawaban, mode)
            except Exception:
                print("AI: Gagal menghubungi Gemini. Coba kirim lagi atau ketik 'lewati'.")
                continue
            if hasil is None:
                continue
            print(f"AI: ({hasil.result}) {hasil.notes}")
            if hasil.status == "completed":
                ringkasan.append((langkah.item_key, hasil.result))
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
        print(f"AI: Gagal menyusun langkah ({type(e).__name__}). Coba jalankan lagi.")
    if ringkasan:
        print("\n=== Ringkasan ===")
        for item_key, result in ringkasan:
            print(f"- {item_key}: {result}")


if __name__ == "__main__":
    main()
