@echo off
rem Goz Kirpma Tespiti - tek tikla baslat (Windows).
rem   run.bat dosyasina cift tiklayin ya da PowerShell / cmd'de:  .\run.bat
rem Ilk calistirmada sanal ortami kurar, paketleri ve modeli indirir (birkac dakika).
rem Sonraki calistirmalarda dogrudan uygulamayi acar: http://localhost:8501
setlocal
cd /d "%~dp0"
set "PORT=8501"
rem Python dosya okuma/yazmada ve konsolda UTF-8 kullansin (Turkce karakterler bozulmasin).
set "PYTHONUTF8=1"

rem Python secimi: once "py" baslaticisi ile 3.12, 3.11, 3.10, 3.13; yoksa "python".
set "PY="
for %%V in (3.12 3.11 3.10 3.13) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo HATA: Python 3.10 veya ustu bulunamadi.
  echo https://www.python.org/downloads/ adresinden Python 3.12 kurun.
  echo Kurulumda "Add python.exe to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo ^>^> Sanal ortam olusturuluyor
  %PY% -m venv .venv || goto :hata
)
set "VPY=.venv\Scripts\python.exe"

rem Paketler: ilk seferde ve requirements.txt degisince kurulur
rem (kurulan surumun kopyasi .venv\requirements.kurulu dosyasinda tutulur).
set "KUR=1"
if exist ".venv\requirements.kurulu" (
  fc /b requirements.txt ".venv\requirements.kurulu" >nul 2>&1 && set "KUR="
)
if defined KUR (
  echo ^>^> Paketler kuruluyor - ilk seferde birkac dakika surer
  "%VPY%" -m pip install --upgrade pip
  "%VPY%" -m pip install -r requirements.txt || goto :hata
  copy /y requirements.txt ".venv\requirements.kurulu" >nul
)

if not exist "models\face_landmarker.task" (
  echo ^>^> MediaPipe modeli indiriliyor
  "%VPY%" scripts\download_model.py || goto :hata
)

echo ^>^> Uygulama aciliyor: http://localhost:%PORT%   - kapatmak icin bu pencereyi kapatin ya da Ctrl+C
start "" /b "%VPY%" -c "import time, webbrowser; time.sleep(5); webbrowser.open('http://localhost:%PORT%')"
"%VPY%" -m streamlit run app.py --server.headless true --server.port %PORT%
goto :eof

:hata
echo.
echo HATA: kurulum tamamlanamadi. Yukaridaki mesaji okuyun.
echo Paketleri bastan kurmak icin .venv klasorunu silip run.bat'i tekrar calistirin.
pause
exit /b 1
