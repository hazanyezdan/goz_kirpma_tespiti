"""MediaPipe FaceLandmarker model dosyasını (face_landmarker.task) indirir.

Kullanım:
    python scripts/download_model.py [--force]
"""

from __future__ import annotations

import argparse
import shutil
import ssl
import urllib.request

import _bootstrap  # noqa: F401  (src/ yolunu ekler)

from blink.config import MODEL_PATH, MODEL_URL


def download_model(force: bool = False) -> None:
    """Model yoksa (veya --force verildiyse) Google'ın resmi deposundan indirir."""
    if MODEL_PATH.exists() and not force:
        print(f"Model zaten var: {MODEL_PATH} ({MODEL_PATH.stat().st_size / 1e6:.1f} MB)")
        return
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODEL_PATH.with_suffix(".part")
    print(f"İndiriliyor: {MODEL_URL}")
    # macOS'ta python.org kurulumları sistem sertifikalarını görmez ve indirme SSL hatası
    # verir. certifi (Streamlit ile birlikte kurulur) varsa onun sertifika listesi kullanılır.
    try:
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(MODEL_URL, context=ctx, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    # Önce geçici dosyaya yazıp sonra taşıyoruz: yarım kalan indirme bozuk model bırakmasın.
    tmp.replace(MODEL_PATH)
    print(f"Kaydedildi: {MODEL_PATH} ({MODEL_PATH.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="Varsa da yeniden indir")
    download_model(ap.parse_args().force)
