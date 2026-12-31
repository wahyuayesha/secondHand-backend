"""Rentang harga dari data/pembanding.csv. Dihitung kode, bukan AI.

Coba: python -m ai.tools.harga "canon eos 600d"
"""
import csv
import json
import statistics
import sys
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "pembanding.csv"
MIN_DATA = 5
# Judul dengan kata ini biasanya aksesori atau suku cadang, bukan unitnya.
BUKAN_UNIT = ("baterai for", "battery for", "charger", "casing", "tempered",
              "strap", "tutup lensa", "sparepart", "flexible", "lcd for",
              "lcd untuk", "baterai untuk", "rusak", "kanibal")


def _cocok(judul: str, model: str) -> bool:
    judul = judul.lower()
    return (all(k in judul.split() for k in model.lower().split())
            and not any(k in judul for k in BUKAN_UNIT))


def _kuartil(harga: list[int]) -> tuple[float, float, float]:
    q1, q2, q3 = statistics.quantiles(harga, n=4, method="inclusive")
    return q1, q2, q3


def cari_harga(model: str, path: Path = CSV_PATH) -> dict:
    baris = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            baris = [b for b in csv.DictReader(f) if _cocok(b["judul"], model)]
    harga = [int(b["harga"]) for b in baris]

    if len(harga) >= MIN_DATA:  # buang harga yang terlalu jauh (aturan 1,5 x IQR)
        q1, _, q3 = _kuartil(harga)
        jarak = 1.5 * (q3 - q1)
        baris = [b for b in baris if q1 - jarak <= int(b["harga"]) <= q3 + jarak]
        harga = [int(b["harga"]) for b in baris]

    if len(harga) < MIN_DATA:
        return {"cukup": False, "jumlah": len(harga)}
    q1, median, q3 = _kuartil(harga)
    return {
        "cukup": True,
        "jumlah": len(harga),
        "bawah": round(q1, -4),
        "tengah": round(median, -4),
        "atas": round(q3, -4),
        "data_dari": min(b["tanggal"] for b in baris),
        "data_sampai": max(b["tanggal"] for b in baris),
        "jenis": "harga tawaran, bukan harga laku",
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Pakai: python -m ai.tools.harga "nama model"')
    print(json.dumps(cari_harga(" ".join(sys.argv[1:])), indent=2))
