"""Kumpulkan harga iklan bekas ke data/pembanding.csv (untuk riset/demo).

Pakai   : python -m scripts.crawl_harga "canon eos 600d"
Butuh   : Google Chrome, dan `python -m pip install selenium`
Catatan : syarat Tokopedia melarang crawling. Jangan dijadikan fitur di app,
          jangan dijalankan massal, dan berhenti kalau halaman diblokir.
"""
import csv
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "pembanding.csv"
KOLOM = ["model", "judul", "harga", "kondisi", "sumber", "tanggal"]
POLA_HARGA = re.compile(r"^Rp\s?([\d.]+)$")


def urai_kartu(teks: str):
    """(judul, harga) dari teks satu kartu produk, atau None."""
    baris = [b.strip() for b in teks.splitlines() if b.strip()]
    harga = next((m for b in baris if (m := POLA_HARGA.match(b))), None)
    calon = [b for b in baris if not b.startswith("Rp") and len(b) > 15]
    if not harga or not calon:
        return None
    return max(calon, key=len), int(harga.group(1).replace(".", ""))


def ambil(kata_kunci: str) -> list[dict]:
    from selenium import webdriver
    from selenium.webdriver.common.by import By

    # condition=2 : filter barang bekas (cek lagi di browser apakah filternya aktif)
    url = "https://www.tokopedia.com/search?" + urlencode(
        {"q": kata_kunci, "condition": 2, "st": "product"})
    driver = webdriver.Chrome()  # Selenium mencari chromedriver sendiri
    try:
        driver.get(url)
        time.sleep(5)
        for _ in range(6):  # scroll pelan supaya produk termuat
            driver.execute_script("window.scrollBy(0, 900)")
            time.sleep(1.5)
        hasil = {}
        # Satu tautan = satu kartu, jadi judul dan harga tidak tertukar.
        for a in driver.find_elements(By.TAG_NAME, "a"):
            link = (a.get_attribute("href") or "").split("?")[0]
            kartu = urai_kartu(a.text)
            if kartu and link:
                hasil[link] = {
                    "model": kata_kunci.lower(), "judul": kartu[0], "harga": kartu[1],
                    "kondisi": "bekas", "sumber": link,
                    "tanggal": date.today().isoformat(),
                }
        return list(hasil.values())
    finally:
        driver.quit()


def simpan(baris: list[dict], path: Path = CSV_PATH) -> int:
    """Tambahkan ke CSV, lewati tautan yang sudah ada. Kembalikan jumlah baru."""
    lama = set()
    ada_isi = path.exists() and path.stat().st_size > 0
    if ada_isi:
        with path.open(newline="", encoding="utf-8") as f:
            lama = {b["sumber"] for b in csv.DictReader(f)}
    baru = [b for b in baris if b["sumber"] not in lama]
    path.parent.mkdir(exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        penulis = csv.DictWriter(f, fieldnames=KOLOM)
        if not ada_isi:
            penulis.writeheader()
        penulis.writerows(baru)
    return len(baru)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Pakai: python -m scripts.crawl_harga "nama model"')
    kata = " ".join(sys.argv[1:])
    data = ambil(kata)
    if not data:
        sys.exit("Tidak ada produk terbaca. Halaman mungkin diblokir atau tampilannya berubah.")
    print(f"Terbaca {len(data)} iklan, {simpan(data)} baru disimpan ke {CSV_PATH}")
