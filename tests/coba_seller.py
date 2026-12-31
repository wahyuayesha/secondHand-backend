"""Jalankan: python -m tests.coba_seller [path_foto.jpg]"""
import logging
import sys

from dotenv import load_dotenv

from ai.device import kenali
from ai.inspection import buat_langkah, cek_foto, cek_jawaban
from ai.schemas import AnalisisInput, InspectionStep, Perangkat
from ai.seller import analisis

load_dotenv()
logging.basicConfig(format="%(message)s")
logging.getLogger("ai").setLevel(logging.INFO)

print(analisis(AnalisisInput(
    deskripsi="Kamera mirrorless, normal, pemakaian pribadi"
)).model_dump_json(indent=2))

print(kenali("Kamera mirrorless Sony, ada tulisan A6400 di bodi").model_dump_json(indent=2))

langkah = buat_langkah(Perangkat(category="camera"), "seller")
print(langkah.model_dump_json(indent=2) if langkah else "Selesai")

contoh = InspectionStep(item_key="baterai_terbaca", title="Baterai", input_type="text",
                        steps=["Masukkan baterai", "Nyalakan kamera"],
                        question="Apakah baterainya terbaca?")
print(cek_jawaban(contoh, "baterainya tidak bisa terbaca",
                  "buyer_live_cod").model_dump_json(indent=2))

if len(sys.argv) > 1:
    foto_lcd = InspectionStep(item_key="foto_lcd", title="Layar LCD", input_type="image",
                              steps=["Nyalakan layar"], question="Foto layar LCD",
                              needs_photo=True)
    with open(sys.argv[1], "rb") as f:
        print(cek_foto(foto_lcd, f.read()).model_dump_json(indent=2))
