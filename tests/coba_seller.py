"""Jalankan: python -m tests.coba_seller [path_foto.jpg]"""
import logging
import sys

from dotenv import load_dotenv

from ai.inspection import buat_checklist, cek_foto, cek_jawaban
from ai.schemas import AnalisisInput, Langkah, Perangkat
from ai.seller import analisis

load_dotenv()
logging.basicConfig(format="%(message)s")
logging.getLogger("ai").setLevel(logging.INFO)

print(analisis(AnalisisInput(
    deskripsi="Kamera mirrorless, normal, pemakaian pribadi"
)).model_dump_json(indent=2))

print(buat_checklist(Perangkat(category="camera"), "seller").model_dump_json(indent=2))

langkah = Langkah(item_key="baterai_terbaca", input_type="text",
                  instruction="Masukkan baterai, lalu cek apakah terbaca")
print(cek_jawaban(langkah, "baterainya tidak bisa terbaca",
                  "buyer_live_cod").model_dump_json(indent=2))

if len(sys.argv) > 1:
    foto_lcd = Langkah(item_key="foto_lcd", input_type="image", instruction="Foto layar LCD")
    with open(sys.argv[1], "rb") as f:
        print(cek_foto(foto_lcd, f.read()).model_dump_json(indent=2))
