"""Eyeblink8 veri setini indirir ve data/eyeblink8/ altına açar.

Eyeblink8 (Fogelton & Benesova, 2016): 4 kişi, 8 video, 640x480 @30 fps,
elle etiketlenmiş ~350 kırpma. Resmi kaynak: https://www.blinkingmatters.com/research

Kullanım:
    python scripts/download_dataset.py [--force]

Başarısızlık durumunda hata nedeni açıkça yazdırılır (ağ/proxy engeli, 404, bozuk zip).
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import _bootstrap  # noqa: F401

from blink.config import DATA_DIR

EYEBLINK8_URL = "https://www.blinkingmatters.com/files/upload/research/eyeblink8.zip"
TARGET_DIR = DATA_DIR / "eyeblink8"


def _progress(block: int, block_size: int, total: int) -> None:
    done = block * block_size
    if total > 0 and block % 200 == 0:
        print(f"\r  {done / 1e6:7.1f} / {total / 1e6:.1f} MB", end="", flush=True)


def download_eyeblink8(force: bool = False) -> Path:
    """Zip'i indirir, bütünlüğünü kontrol eder ve açar. Açılan klasörü döndürür."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DATA_DIR / "eyeblink8.zip"
    if TARGET_DIR.exists() and any(TARGET_DIR.rglob("*.avi")) and not force:
        print(f"Veri seti zaten var: {TARGET_DIR}")
        return TARGET_DIR

    if not zip_path.exists() or force:
        print(f"İndiriliyor: {EYEBLINK8_URL}")
        try:
            urllib.request.urlretrieve(EYEBLINK8_URL, zip_path.with_suffix(".part"), _progress)
        except urllib.error.HTTPError as e:
            sys.exit(f"\nHATA: Sunucu HTTP {e.code} döndürdü ({e.reason}). Adres değişmiş olabilir.")
        except (urllib.error.URLError, OSError) as e:
            sys.exit(f"\nHATA: Bağlantı kurulamadı ({e}). Ağ/proxy bu hosta izin vermiyor olabilir.")
        zip_path.with_suffix(".part").replace(zip_path)
        print()

    # Zip bütünlük kontrolü: yarım inen dosya sessizce yanlış veriye yol açmasın.
    if not zipfile.is_zipfile(zip_path):
        zip_path.unlink()
        sys.exit("HATA: İndirilen dosya geçerli bir zip değil (HTML hata sayfası olabilir).")
    print(f"Açılıyor: {zip_path}")
    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad:
            sys.exit(f"HATA: Zip içinde bozuk dosya: {bad}")
        for member in zf.namelist():
            # Zip-slip koruması: arşiv dışına yazan yolları reddet.
            dest = (DATA_DIR / member).resolve()
            if not str(dest).startswith(str(DATA_DIR.resolve())):
                sys.exit(f"HATA: Güvensiz arşiv yolu: {member}")
        zf.extractall(DATA_DIR)
    print(f"Tamam: {TARGET_DIR}")
    return TARGET_DIR


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="Varsa da yeniden indir")
    download_eyeblink8(ap.parse_args().force)
