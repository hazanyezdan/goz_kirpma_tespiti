#!/usr/bin/env bash
# Göz Kırpma Tespiti — tek komutla başlat (macOS / Linux).
#   ./run.sh            (ya da: bash run.sh)
# İlk çalıştırmada sanal ortamı kurar, paketleri ve modeli indirir (birkaç dakika).
# Sonraki çalıştırmalarda doğrudan uygulamayı açar: http://localhost:8501
set -e
cd "$(dirname "$0")"
PORT="${PORT:-8501}"
export PYTHONUTF8=1

# Python seçimi: 3.12 öncelikli. Intel Mac'te MediaPipe yalnızca Python 3.10–3.12 ile kurulabiliyor.
PY=""
for c in python3.12 python3.11 python3.10 python3.13 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "HATA: Python 3.10 veya üstü bulunamadı."
  echo "  macOS: https://www.python.org/downloads/ adresinden Python 3.12 kurun (ya da: brew install python@3.12)"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo ">> Sanal ortam oluşturuluyor ($("$PY" --version))"
  "$PY" -m venv .venv
fi
VPY=.venv/bin/python

# Paketler: ilk seferde ve requirements.txt değişince kurulur.
if [ ! -f .venv/.kurulum_tamam ] || [ requirements.txt -nt .venv/.kurulum_tamam ]; then
  echo ">> Paketler kuruluyor (ilk seferde birkaç dakika sürer)"
  "$VPY" -m pip install --upgrade pip
  "$VPY" -m pip install -r requirements.txt
  touch .venv/.kurulum_tamam
fi

if [ ! -f models/face_landmarker.task ]; then
  echo ">> MediaPipe modeli indiriliyor (~4 MB)"
  "$VPY" scripts/download_model.py
fi

echo ">> Uygulama açılıyor: http://localhost:$PORT   (kapatmak için Ctrl+C)"
# Tarayıcıyı sunucu hazır olunca aç (headless mod Streamlit'in ilk açılıştaki e-posta sorusunu atlar).
"$VPY" -c "import time, webbrowser; time.sleep(4); webbrowser.open('http://localhost:$PORT')" &
exec "$VPY" -m streamlit run app.py --server.headless true --server.port "$PORT"
