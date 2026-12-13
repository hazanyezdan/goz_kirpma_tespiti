"""Otomatik Göz Kırpma Tespiti — Streamlit arayüzü.

Çalıştırma:
    streamlit run app.py

Arayüz yalnızca gösterim katmanıdır: tüm algılama `src/blink` paketindeki
BlinkPipeline / analyze_video / match_blinks ile yapılır (komut satırı
scriptleriyle birebir aynı kod).

Sekmeler: Canlı Kamera · Video Analizi · Sonuçlar · Yöntem
"""

from __future__ import annotations

import hashlib
import math
import os
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import altair as alt
import cv2
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from blink.expression import REASON_TR  # noqa: E402
from blink.config import (  # noqa: E402
    DATA_DIR, LEFT_EYE_IDX, MODEL_PATH, RESULTS_DIR, RIGHT_EYE_IDX, DetectorConfig, EvalConfig,
)
from blink.metrics import match_blinks  # noqa: E402
from blink.pipeline import BlinkPipeline, VideoAnalysis, analyze_video  # noqa: E402

st.set_page_config(page_title="Göz Kırpma Tespiti", page_icon="👁️", layout="wide")

DEFAULTS = DetectorConfig()
COLORS = {"signal": "#1d3557", "threshold": "#e63946", "pred": "#2a9d8f", "label": "#f4a261"}


# =============================================================================
# Kenar çubuğu: ayarlar
# =============================================================================

@dataclass
class Settings:
    method: str
    cfg: DetectorConfig
    mirror: bool = True
    source: str = "webrtc"
    expr_filter: bool = False


def sidebar() -> Settings:
    sb = st.sidebar
    sb.title("⚙️ Ayarlar")
    method_label = sb.radio("Yöntem", ["EAR (MediaPipe)", "Haar Cascade (baseline)"],
                            help="EAR: göz noktalarından geometrik oran. "
                                 "Haar: klasik Viola-Jones göz dedektörü (karşılaştırma için).")
    method = "EAR" if method_label.startswith("EAR") else "Haar"

    mode_label = sb.radio("Eşik modu", ["Kalibrasyon (kişiye özel)", "Sabit eşik"],
                          disabled=(method == "Haar"),
                          help="Kalibrasyon: ilk saniyelerde açık göz EAR'ı ölçülür, "
                               "eşik = oran × açık göz EAR. Haar yönteminde eşik sabittir (0 göz = kapalı).")
    mode = "calibrated" if mode_label.startswith("Kalibrasyon") else "fixed"
    ratio = sb.slider("Eşik oranı (× açık göz EAR)", 0.40, 0.90, DEFAULTS.threshold_ratio, 0.05,
                      disabled=(method == "Haar" or mode == "fixed"))
    calib_s = sb.slider("Kalibrasyon süresi (s)", 1.0, 10.0, DEFAULTS.calib_seconds, 0.5,
                        disabled=(method == "Haar" or mode == "fixed"))
    fixed = sb.slider("Sabit eşik (EAR)", 0.08, 0.30, DEFAULTS.fixed_threshold, 0.01,
                      disabled=(method == "Haar" or mode == "calibrated"))
    n = sb.slider("Ardışık kapalı kare (N)", 1, 8, DEFAULTS.consec_frames,
                  help="Göz en az N kare art arda kapalı görünüp tekrar açılırsa 1 kırpma sayılır; "
                       "daha kısa kapanmalar titreme sayılıp atılır. 30 fps'de normal bir kırpmada göz "
                       "4–8 kare kapalı kalır: 1–3 arası çoğu kırpmayı sayar, 5 ve üstü hızlı "
                       "kırpmaları kaçırmaya başlar. Canlı panelde son kırpmanın kaç kare sürdüğü ve "
                       "N yüzünden sayılmayan kapanmalar görünür.")
    long_s = sb.slider("Uzun kapanma uyarısı (s)", 0.2, 2.0, DEFAULTS.long_closure_s, 0.1)

    cfg = DetectorConfig(threshold_mode=mode, fixed_threshold=fixed, threshold_ratio=ratio,
                         calib_seconds=calib_s, consec_frames=n, long_closure_s=long_s)

    sb.divider()
    sb.subheader("📷 Canlı kamera")
    source = sb.radio("Kamera kaynağı", ["Tarayıcı (WebRTC)", "Sunucu kamerası (OpenCV)"],
                      help="Tarayıcı: kameranız tarayıcıdan sunucuya akar (önerilen). "
                           "Sunucu kamerası: uygulama kendi bilgisayarınızda çalışıyorsa, "
                           "WebRTC bağlanamazsa yedek yol.")
    mirror = sb.checkbox("Görüntüyü aynala", value=True)
    expr_filter = sb.toggle(
        "😊 İfade filtresi (gülümseme / aşağı bakma)", value=False, disabled=(method == "Haar"),
        help="Açıkken: gülümserken gözün kısılması ya da aşağı bakarken kapağın inmesi kırpma "
             "sayılmaz ve bunlar yorgunluk uyarısı vermez (görüntüde turuncu 'Sayılmadı' çıkar). "
             "Göz gerçekten tam kapanırsa kırpma yine sayılır. Eyeblink8'de yanlış alarmları 55'ten "
             "19'a indirip 408 kırpmadan 5'ini fazladan kaçırıyor. Yalnızca canlı kamerada çalışır; "
             "Haar yönteminde kullanılamaz.")
    return Settings(method, cfg, mirror, "webrtc" if source.startswith("Tarayıcı") else "opencv",
                    expr_filter)


# =============================================================================
# Canlı işleme (WebRTC ve OpenCV kaynakları ortak kullanır)
# =============================================================================

@dataclass
class LiveSnapshot:
    """Arayüzün göstereceği anlık durum (işleme thread'inden kopyalanır)."""

    running: bool = False
    face: bool = False
    calibrating: bool = True
    calib_progress: float = 0.0
    threshold: float = float("nan")
    state: str = "OPEN"
    blinks: int = 0
    bpm: float = float("nan")
    last_duration: float = float("nan")
    long_closure: bool = False
    long_count: int = 0
    signal_name: str = "EAR"
    fps: float = 0.0
    history: list = field(default_factory=list)
    error: str | None = None
    calib_remaining: float = 0.0       # kalibrasyonun bitmesine kalan süre (s)
    since_blink: float = math.inf      # son sayılan kırpmadan bu yana geçen süre (s)
    expr_filter: bool = False
    suppressed: int = 0                # ifade filtresinin saymadığı alarm sayısı
    since_suppressed: float = math.inf
    suppressed_reason: str = ""
    n: int = 2                         # ayarlı N (ardışık kapalı kare)
    last_blink_frames: int = 0         # son kırpmada göz kaç kare kapalı kaldı
    short_rejected: int = 0            # N'ye ulaşmadığı için sayılmayan kısa kapanma sayısı
    since_short: float = math.inf
    last_short_frames: int = 0


# --- Kare üstü görsel geri bildirim ------------------------------------------
# OpenCV'nin putText'i Türkçe karakter (ı, ş, ğ) çizemez; büyük ve okunaklı yazılar
# için matplotlib ile gelen DejaVu yazı tipi PIL ile kullanılır.

BLINK_FLASH_S = 0.35     # kırpma anında yeşil çerçevenin görünme süresi
SUPPRESS_FLASH_S = 1.0   # ifade filtresi alarm bastırınca turuncu çerçevenin süresi
SHORT_FLASH_S = 0.6      # N'den kısa kapanmada sarı çerçevenin süresi


@st.cache_resource
def _font(size: int):
    from matplotlib import font_manager
    from PIL import ImageFont
    try:
        return ImageFont.truetype(font_manager.findfont("DejaVu Sans:bold"), size)
    except Exception:  # yazı tipi bulunamazsa varsayılan (küçük ama çalışır)
        return ImageFont.load_default()


def draw_banner(img: np.ndarray, text: str, sub: str = "", color=(29, 53, 87)) -> np.ndarray:
    """Karenin altına yarı saydam bir şerit ve büyük Türkçe yazı çizer."""
    from PIL import Image, ImageDraw
    h, w = img.shape[:2]
    band = int(h * (0.24 if sub else 0.16))
    overlay = img.copy()
    cv2.rectangle(overlay, (0, h - band), (w, h), color[::-1], -1)  # renk RGB, kare BGR
    img = cv2.addWeighted(overlay, 0.78, img, 0.22, 0)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(pil)
    big, small = _font(max(18, int(h * 0.075))), _font(max(12, int(h * 0.042)))
    y = h - band + int(band * 0.12)
    tw = d.textlength(text, font=big)
    d.text(((w - tw) / 2, y), text, font=big, fill=(255, 255, 255))
    if sub:
        sw = d.textlength(sub, font=small)
        d.text(((w - sw) / 2, y + int(h * 0.095)), sub, font=small, fill=(230, 230, 230))
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def draw_border(img: np.ndarray, color_bgr: tuple, thickness: int = 14) -> np.ndarray:
    h, w = img.shape[:2]
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), color_bgr, thickness)
    return img


class LiveEngine:
    """Kareleri BlinkPipeline'dan geçirir; ayar değişimi ve komutları thread-güvenli yönetir.

    NEDEN kilit: WebRTC kareleri ayrı bir thread'de işlenir, Streamlit ise ana
    thread'de durumu okur. Kilit olmadan yarım güncellenmiş durum okunabilir.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.pipe: BlinkPipeline | None = None
        self._key: tuple | None = None
        self.cfg = DEFAULTS
        self.method = "EAR"
        self.mirror = True
        self.expr_filter = False
        self._last_blink_t = -math.inf      # monotonic saat: son sayılan kırpma
        self._last_suppressed_t = -math.inf
        self._n_suppressed_seen = 0
        self._last_short_t = -math.inf
        self._n_short_seen = 0
        self._cmd: str | None = None
        self._t0 = time.monotonic()
        self._idx = 0
        self._last_t = None
        self._fps = 0.0
        self.error: str | None = None

    def configure(self, cfg: DetectorConfig, method: str, mirror: bool, expr_filter: bool = False) -> None:
        with self.lock:
            self.cfg, self.method, self.mirror, self.expr_filter = cfg, method, mirror, expr_filter

    def command(self, cmd: str) -> None:
        with self.lock:
            self._cmd = cmd

    def process(self, img: np.ndarray) -> np.ndarray:
        """Bir kareyi işler ve üzerine çizim yapılmış kareyi döndürür. Asla istisna fırlatmaz."""
        with self.lock:
            try:
                if self.mirror:
                    img = cv2.flip(img, 1)
                key = (self.cfg, self.method, self.expr_filter)
                if self.pipe is None or key != self._key:
                    if self.pipe is not None:
                        self.pipe.close()
                    self.pipe = BlinkPipeline(self.cfg, self.method, expression_filter=self.expr_filter)
                    self._key, self._t0, self._idx = key, time.monotonic(), 0
                    self._n_suppressed_seen = self._n_short_seen = 0
                if self._cmd == "reset":
                    self.pipe.det.reset_counts()
                elif self._cmd == "recalibrate":
                    self.pipe.det.restart_calibration()
                self._cmd = None
                now = time.monotonic()
                if self._last_t is not None and now > self._last_t:
                    self._fps = 0.9 * self._fps + 0.1 / (now - self._last_t)
                self._last_t = now
                # Webcam'de fps sabit değil: zaman gerçek saatten alınır.
                info, blinks = self.pipe.step(img, self._idx, now - self._t0)
                self._idx += 1
                if blinks:
                    self._last_blink_t = now
                sm = self.pipe.det.sm
                if sm is not None and sm.short_rejected != self._n_short_seen:
                    if sm.short_rejected > self._n_short_seen:
                        self._last_short_t = now
                    self._n_short_seen = sm.short_rejected
                if len(self.pipe.suppressed) > self._n_suppressed_seen:
                    self._n_suppressed_seen = len(self.pipe.suppressed)
                    self._last_suppressed_t = now
                img = self._decorate(self.pipe.draw(img, info), info, now)
                self.error = None
            except FileNotFoundError as e:
                self.error = str(e)
            except Exception as e:  # arayüz çökmesin; hata metni gösterilir
                self.error = f"{type(e).__name__}: {e}"
        return img

    def _decorate(self, img: np.ndarray, info, now: float) -> np.ndarray:
        """Demo için kare üstü geri bildirim: kalibrasyon mesajı, kırpma ve filtre çerçevesi."""
        d = self.pipe.det
        if d.calibrating:
            if info.landmarks is None:
                return draw_banner(img, "Yüz bulunamadı", "Kameraya önden bakın, ışığı artırın",
                                   color=(180, 90, 20))
            left = max(1, math.ceil(d.cfg.calib_seconds * (1 - d.calibrator.progress)))
            return draw_banner(img, f"Kameraya bakın, {left} sn", "Kalibrasyon: gözleriniz açık, normal bakın")
        if self.pipe.long_closure_active:
            return draw_banner(draw_border(img, (0, 0, 255), 18), "UYANIK KALIN!",
                               "Gözler uzun süredir kapalı", color=(200, 30, 45))
        if now - self._last_blink_t < BLINK_FLASH_S:
            return draw_border(img, (80, 220, 60), 16)
        if now - self._last_suppressed_t < SUPPRESS_FLASH_S and self.pipe.suppressed:
            reason = REASON_TR.get(self.pipe.suppressed[-1][1], "ifade")
            return draw_banner(draw_border(img, (0, 150, 255), 10), "Sayılmadı",
                               f"İfade filtresi: {reason}", color=(200, 110, 20))
        if now - self._last_short_t < SHORT_FLASH_S and d.sm is not None and d.sm.last_short:
            k = d.sm.last_short[1]
            return draw_banner(draw_border(img, (0, 215, 255), 8), "Sayılmadı",
                               f"Göz {k} kare kapalı kaldı, N = {d.cfg.consec_frames}", color=(150, 120, 0))
        return img

    def snapshot(self) -> LiveSnapshot:
        with self.lock:
            if self.pipe is None:
                return LiveSnapshot(error=self.error)
            d = self.pipe.det
            info = self.pipe.last_info
            return LiveSnapshot(
                running=True,
                face=info is not None and info.landmarks is not None,
                calibrating=d.calibrating,
                calib_progress=d.calibrator.progress if d.calibrator else 1.0,
                threshold=d.threshold, state=d.state.value, blinks=d.blink_count,
                bpm=d.blinks_per_minute,
                last_duration=d.blinks[-1].duration if d.blinks else float("nan"),
                long_closure=self.pipe.long_closure_active,
                long_count=sum(b.long_closure for b in d.blinks),
                signal_name=self.pipe.signal_name, fps=self._fps,
                history=list(self.pipe.history), error=self.error,
                calib_remaining=(d.cfg.calib_seconds * (1 - d.calibrator.progress)
                                 if d.calibrating and d.calibrator else 0.0),
                since_blink=time.monotonic() - self._last_blink_t,
                expr_filter=self.pipe.expr is not None,
                suppressed=len(self.pipe.suppressed),
                since_suppressed=time.monotonic() - self._last_suppressed_t,
                suppressed_reason=(REASON_TR.get(self.pipe.suppressed[-1][1], "")
                                   if self.pipe.suppressed else ""),
                n=d.cfg.consec_frames,
                last_blink_frames=d.sm.last_blink_frames if d.sm else 0,
                short_rejected=d.sm.short_rejected if d.sm else 0,
                since_short=time.monotonic() - self._last_short_t,
                last_short_frames=d.sm.last_short[1] if d.sm and d.sm.last_short else 0,
            )

    def close(self) -> None:
        with self.lock:
            if self.pipe is not None:
                self.pipe.close()
                self.pipe = None


def fmt(v: float, spec: str = ".1f", empty: str = "—") -> str:
    return empty if v is None or (isinstance(v, float) and math.isnan(v)) else format(v, spec)


def live_chart(snap: LiveSnapshot) -> alt.Chart | None:
    """Son ~10 sn sinyal grafiği + eşik çizgisi."""
    if not snap.history:
        return None
    h = pd.DataFrame(snap.history, columns=["t", "signal", "threshold"])
    h["t"] = h["t"] - h["t"].iloc[-1]  # şimdi = 0, geçmiş negatif
    ymax = 1.1 if snap.signal_name == "Haar" else 0.45
    base = alt.Chart(h).encode(x=alt.X("t:Q", title="zaman (s, şimdi = 0)",
                                       scale=alt.Scale(domain=[-10, 0])))
    line = base.mark_line(color=COLORS["signal"], strokeWidth=2).encode(
        y=alt.Y("signal:Q", title=snap.signal_name, scale=alt.Scale(domain=[0, ymax])))
    layers = [line]
    if not math.isnan(snap.threshold):
        layers.append(alt.Chart(pd.DataFrame({"y": [snap.threshold]})).mark_rule(
            color=COLORS["threshold"], strokeDash=[6, 4], strokeWidth=2).encode(y="y:Q"))
    return alt.layer(*layers).properties(height=220)


def blink_counter_html(n: int, flash: bool, bpm: str) -> str:
    """Demo için büyük, uzaktan okunur kırpma sayacı. Kırpma anında kısa süre yeşile döner."""
    bg = "#2a9d8f" if flash else "#1d3557"
    return f"""
<div style="background:{bg};border-radius:18px;padding:14px 18px 10px;text-align:center;
            color:#fff;transition:background .15s;margin-bottom:.6rem">
  <div style="font-size:1.05rem;letter-spacing:.12em;opacity:.85">KIRPMA SAYISI</div>
  <div style="font-size:6.5rem;font-weight:800;line-height:1.05;font-variant-numeric:tabular-nums">{n}</div>
  <div style="font-size:1.1rem;opacity:.9">{bpm} kırpma / dk</div>
</div>"""


def render_live_panel(snap: LiveSnapshot, ph: dict) -> None:
    """Metrikleri, uyarıları ve grafiği yer tutuculara çizer."""
    alert = ph["alert"]
    # İlerleme çubuğu ayrı yer tutucuda: tek bir container'a farklı sayıda öğe yazmak,
    # canlı döngüde eski öğelerin ekranda kalmasına yol açıyor.
    prog = ph.get("progress")
    if prog is not None:
        if snap.running and snap.calibrating and snap.face and not snap.error:
            prog.progress(min(1.0, snap.calib_progress))
        else:
            prog.empty()
    if snap.error:
        alert.error(f"İşleme hatası: {snap.error}")
    elif not snap.running:
        alert.info("Kamera akışı bekleniyor…")
    elif snap.long_closure:
        alert.error("⚠️ **YORGUNLUK UYARISI** — gözler uzun süredir kapalı!")
    elif not snap.face:
        alert.warning("🙂 Yüz bulunamadı. Kameraya önden bakın, ışığı artırın.")
    elif snap.calibrating:
        alert.info(f"👀 **Kameraya bakın, {max(1, math.ceil(snap.calib_remaining))} sn** — "
                   "kalibrasyon: gözleriniz açık, normal bakın.")
    elif snap.since_suppressed < 1.5:
        alert.warning(f"😊 İfade filtresi: **{snap.suppressed_reason}** algılandı, kırpma sayılmadı.")
    elif snap.since_short < 1.5:
        alert.warning(f"Kısa kapanma: göz **{snap.last_short_frames} kare** kapalı kaldı, "
                      f"**N = {snap.n}** olduğu için kırpma sayılmadı.")
    else:
        alert.success(f"Durum: **{'KAPALI' if snap.state == 'CLOSED' else 'AÇIK'}**")

    m = ph["metrics"].container()
    m.markdown(blink_counter_html(snap.blinks, snap.since_blink < 0.8, fmt(snap.bpm)),
               unsafe_allow_html=True)
    c3, c4 = m.columns(2)
    c3.metric("Son kırpma süresi", f"{fmt(snap.last_duration * 1000, '.0f')} ms"
              if not math.isnan(snap.last_duration) else "—",
              help="Gözün kapalı kaldığı süre. Normal kırpma 100–400 ms.")
    c4.metric("Uzun kapanma", snap.long_count, help="Uzun kapanma uyarısı süresini aşan kapanmalar.")
    c5, c6 = m.columns(2)
    c5.metric(f"Son kırpma (N = {snap.n})",
              f"{snap.last_blink_frames} kare" if snap.blinks else "—",
              help="Son sayılan kırpmada göz kaç kare art arda kapalı kaldı. "
                   "Sayılması için en az N kare gerekir.")
    c6.metric("N'den kısa, sayılmadı", snap.short_rejected,
              help="Göz kapanıp N kareye ulaşmadan açıldığı için kırpma sayılmayan kısa kapanmalar "
                   "(titreme ya da çok hızlı kırpma). N'yi büyütünce bu sayı artar.")
    calib = ("devam ediyor %" + f"{snap.calib_progress * 100:.0f}") if snap.calibrating else "tamam"
    extra = (f" · ifade filtresi: **açık** ({snap.suppressed} alarm sayılmadı)" if snap.expr_filter
             else " · ifade filtresi: kapalı")
    m.caption(f"Kalibrasyon: **{calib}** · eşik: **{fmt(snap.threshold, '.3f')}** · "
              f"{snap.signal_name} · {snap.fps:.0f} fps{extra}")
    chart = live_chart(snap)
    if chart is not None:
        ph["chart"].altair_chart(chart, width="stretch")


CAMERA_HELP = """
**Kamera kutusunun üstünde kırmızı (İngilizce) bir hata mı var?** Tarayıcının verdiği hata adı:

| Hata | Anlamı | Çözüm |
|---|---|---|
| `NotAllowedError`, `Permission denied` | Kamera izni verilmedi | adım 1, 3, 4 |
| `NotReadableError`, `Could not start video source` | Kamera başka bir uygulamada açık | adım 2 |
| `NotFoundError`, `Requested device not found` | Kamera bulunamadı / takılı değil | kamerayı takın, *Kamera seç* |
| `NotSupportedError`, `getUserMedia` / `undefined` | Adres güvenli değil ya da tarayıcı desteklemiyor | adım 5 |

**Kamera açılmıyorsa sırayla deneyin:**

1. **Tarayıcı izni:** adres çubuğundaki 🔒 / kamera simgesine tıklayın → *Kamera: İzin ver* →
   sayfayı yenileyin (F5 / ⌘R). Daha önce "Engelle" dediyseniz tarayıcı bir daha sormaz.
2. **Başka uygulama:** Zoom, Teams, FaceTime, başka bir tarayıcı sekmesi kamerayı kullanıyorsa
   kapatın. Kamera aynı anda tek uygulamaya açılır.
3. **Windows:** *Ayarlar → Gizlilik ve güvenlik → Kamera* → "Kamera erişimi" ve
   "Masaüstü uygulamalarının kameraya erişmesine izin ver" açık olmalı.
4. **macOS:** *Sistem Ayarları → Gizlilik ve Güvenlik → Kamera* → kullandığınız tarayıcıyı
   (Chrome / Safari / Firefox) açın, tarayıcıyı kapatıp yeniden başlatın.
5. **Adres:** tarayıcı kamerayı yalnızca `http://localhost:8501` ya da `https://` adreste açar.
   Başka bir bilgisayarın IP adresiyle (`http://192.168…`) açtıysanız kamera çalışmaz.
6. **Yedek yol:** kenar çubuğunda **Kamera kaynağı → Sunucu kamerası (OpenCV)** seçin. Uygulama
   kendi bilgisayarınızda çalışıyorsa kamerayı tarayıcı yerine doğrudan okur.
"""

OPENCV_HELP = """
**Sunucu kamerası açılamadı.** Olası nedenler:
- Kamera başka bir uygulamada açık (Zoom, Teams, tarayıcı sekmesi) → kapatın.
- **macOS:** *Sistem Ayarları → Gizlilik ve Güvenlik → Kamera* → **Terminal**'i (ya da uygulamayı
  başlattığınız VS Code / iTerm'i) açın, terminali kapatıp `run.sh`'i yeniden çalıştırın.
- **Windows:** *Ayarlar → Gizlilik ve güvenlik → Kamera* → "Masaüstü uygulamalarının kameraya
  erişmesine izin ver" açık olmalı.
- Birden fazla kamera varsa **Kamera numarası**nı 1 ya da 2 yapın.
- Uygulama uzak bir sunucuda çalışıyorsa bu mod sizin kameranızı göremez; **Tarayıcı (WebRTC)** kullanın.
"""


def rtc_configuration() -> dict:
    # STUN, kamera ile sunucu farklı ağlardaysa bağlantı için gerekir. Yerel kullanımda
    # (localhost) gerekmez; BLINK_STUN="" ile kapatılabilir.
    stun = os.environ.get("BLINK_STUN", "stun:stun.l.google.com:19302")
    return {"iceServers": [{"urls": [stun]}]} if stun else {"iceServers": []}


def tab_live(s: Settings) -> None:
    st.subheader("Canlı kamera ile kırpma tespiti")
    if not MODEL_PATH.exists():
        st.error("MediaPipe modeli bulunamadı. Önce `python scripts/download_model.py` çalıştırın.")
        return
    left, right = st.columns([3, 2], gap="large")
    ph = {"alert": right.empty(), "progress": right.empty(), "metrics": right.empty(), "chart": st.empty()}

    if s.source == "webrtc":
        try:
            from streamlit_webrtc import VideoProcessorBase, WebRtcMode, webrtc_streamer
        except ImportError:
            st.warning("`streamlit-webrtc` kurulu değil; kenar çubuğundan **Sunucu kamerası** "
                       "seçeneğini kullanın ya da `pip install streamlit-webrtc` çalıştırın.")
            return

        class Processor(VideoProcessorBase):
            def __init__(self) -> None:
                self.engine = LiveEngine()

            def recv(self, frame):
                import av
                img = self.engine.process(frame.to_ndarray(format="bgr24"))
                return av.VideoFrame.from_ndarray(img, format="bgr24")

            def on_ended(self) -> None:
                self.engine.close()

        with left:
            ctx = webrtc_streamer(
                key="blink-live", mode=WebRtcMode.SENDRECV,
                video_processor_factory=Processor,
                media_stream_constraints={"video": {"width": 640, "height": 480}, "audio": False},
                rtc_configuration=rtc_configuration(), async_processing=True,
                translations={
                    "start": "▶ Kamerayı başlat", "stop": "■ Durdur", "select_device": "Kamera seç",
                    "media_api_not_available":
                        "Bu tarayıcı kameraya erişemiyor. Sayfayı http://localhost:8501 adresinden "
                        "açın (başka bir IP adresinden açılınca kamera çalışmaz) ya da Chrome / Edge / "
                        "Safari'nin güncel sürümünü kullanın.",
                    "device_ask_permission":
                        "Tarayıcı kamera izni istiyor: açılan pencerede “İzin ver”e tıklayın.",
                    "device_not_available":
                        "Kamera bulunamadı. Kamera takılı mı? Başka bir uygulama (Zoom, Teams) "
                        "kullanıyorsa kapatıp tekrar deneyin.",
                    "device_access_denied":
                        "Kamera izni reddedildi. Adres çubuğundaki kamera / kilit simgesinden "
                        "“İzin ver”i seçip sayfayı yenileyin. Ayrıntılar aşağıda.",
                },
            )
            st.caption("**Kamerayı başlat**'a basın; tarayıcı kamera izni isteyecek. "
                       "İlk 3 saniye kalibrasyon: kameraya normal bakın.")
            with st.expander("📷 Kamera açılmıyor mu?"):
                st.markdown(CAMERA_HELP)
        engine = ctx.video_processor.engine if ctx.video_processor else None
        if engine is None:
            render_live_panel(LiveSnapshot(), ph)
            if ctx.state.signalling:
                # Bağlantı kurulunca Streamlit betiği yeniden çalıştırır; bekleme döngüsündeki
                # her st çağrısında bu kontrol edildiği için döngü hemen kesilir. Kurulamazsa
                # ~10 sn sonra yardım gösterilir.
                for i in range(40):
                    ph["alert"].info("Kameraya bağlanılıyor… Tarayıcı izin isterse **İzin ver**'e "
                                     f"tıklayın. {'.' * (i % 4)}")
                    time.sleep(0.25)
                ph["alert"].error("Kamera bağlantısı kurulamadı. Tarayıcının kamera iznini kontrol "
                                  "edin ve aşağıdaki **Kamera açılmıyor mu?** adımlarını deneyin. "
                                  "Olmazsa kenar çubuğundan **Sunucu kamerası (OpenCV)** seçin.")
            else:
                ph["alert"].info("Kamera kapalı. Soldaki **▶ Kamerayı başlat** butonuna basın. "
                                 "Basınca kırmızı bir hata çıkarsa soldaki **📷 Kamera açılmıyor mu?** "
                                 "bölümünde Türkçe açıklaması ve çözümü var.")
            return
        engine.configure(s.cfg, s.method, s.mirror, s.expr_filter)
        if cmd := st.session_state.pop("live_cmd", None):
            engine.command(cmd)
        # Ana thread döngüsü: durum ~4 kez/sn okunur. Kullanıcı bir ayara
        # dokunduğunda Streamlit betiği yeniden çalıştırır ve döngü kendiliğinden biter.
        t_start = time.monotonic()
        while ctx.state.playing:
            snap = engine.snapshot()
            if not snap.running and time.monotonic() - t_start > 8:
                # Bağlantı var ama kare gelmiyor: kamera başka uygulamada ya da izin yarım kaldı.
                snap.error = None
                render_live_panel(snap, ph)
                ph["alert"].error("Kameradan görüntü gelmiyor. Kamera başka bir uygulamada açık "
                                  "olabilir ya da izin verilmemiş olabilir. **Durdur**'a basıp "
                                  "aşağıdaki adımları deneyin.")
            else:
                render_live_panel(snap, ph)
            time.sleep(0.25)
        return

    # --- Yedek yol: sunucu kamerası (OpenCV döngüsü + st.image) ---
    run = left.toggle("Kamerayı başlat", key="opencv_run")
    frame_ph = left.empty()
    if not run:
        frame_ph.info("Bu mod, uygulamanın çalıştığı bilgisayarın kamerasını kullanır.")
        render_live_panel(LiveSnapshot(), ph)
        return
    cam_idx = left.number_input("Kamera numarası", 0, 10, 0)
    try:
        cap = cv2.VideoCapture(int(cam_idx))
    except Exception:
        cap = None
    if cap is None or not cap.isOpened():
        frame_ph.error(f"Kamera {cam_idx} açılamadı.")
        left.markdown(OPENCV_HELP)
        render_live_panel(LiveSnapshot(), ph)
        ph["alert"].error("Kamera açılamadı. Soldaki olası nedenlere bakın.")
        return
    engine = st.session_state.setdefault("opencv_engine", LiveEngine())
    engine.configure(s.cfg, s.method, s.mirror, s.expr_filter)
    if cmd := st.session_state.pop("live_cmd", None):
        engine.command(cmd)
    last_panel = 0.0
    try:
        while True:
            ok, img = cap.read()
            if not ok:
                # macOS'ta izin verilmemişse kamera "açılır" ama kare gelmez.
                frame_ph.error("Kameradan görüntü alınamadı.")
                left.markdown(OPENCV_HELP)
                ph["alert"].error("Kameradan görüntü gelmiyor. Soldaki olası nedenlere bakın.")
                break
            out = engine.process(img)
            frame_ph.image(out, channels="BGR", width="stretch")
            if time.monotonic() - last_panel > 0.25:
                render_live_panel(engine.snapshot(), ph)
                last_panel = time.monotonic()
    finally:
        cap.release()


# =============================================================================
# Video analizi
# =============================================================================

def read_labels(file) -> pd.DataFrame:
    """Etiket CSV'sini okur ve doğrular (blink_id, start_frame, end_frame [, full_closure])."""
    df = pd.read_csv(file)
    missing = {"start_frame", "end_frame"} - set(df.columns)
    if missing:
        raise ValueError(f"Etiket CSV'sinde eksik sütun: {', '.join(sorted(missing))}")
    return df


def sample_videos() -> pd.DataFrame | None:
    idx = DATA_DIR / "labels" / "index.csv"
    if not idx.exists():
        return None
    df = pd.read_csv(idx)
    df = df[[(ROOT / p).exists() for p in df.video_path]]
    return df if len(df) else None


def signal_chart(res: VideoAnalysis, labels: pd.DataFrame | None) -> alt.Chart:
    """EAR-zaman grafiği: tespitler (yeşil) ve etiketler (turuncu) işaretli, yakınlaştırılabilir."""
    f = res.frames[["time", "signal"]].copy()
    name = "EAR" if res.method == "EAR" else "Haar skoru"
    ymax = 1.1 if res.method == "Haar" else max(0.45, float(np.nanmax(f.signal)) * 1.05 if f.signal.notna().any() else 0.45)
    zoom = alt.selection_interval(bind="scales", encodings=["x"])
    layers = []
    if labels is not None and len(labels):
        lab = pd.DataFrame({"start": labels.start_frame / res.fps, "end": (labels.end_frame + 1) / res.fps})
        layers.append(alt.Chart(lab).mark_rect(color=COLORS["label"], opacity=0.35).encode(
            x="start:Q", x2="end:Q", tooltip=[alt.Tooltip("start:Q", title="etiket başı (s)", format=".2f")]))
    if len(res.blinks):
        b = res.blinks.assign(end=res.blinks.end_time + 1 / res.fps)
        layers.append(alt.Chart(b).mark_rect(color=COLORS["pred"], opacity=0.8).encode(
            x="start_time:Q", x2="end:Q", y=alt.datum(0), y2=alt.datum(ymax * 0.05),
            tooltip=["blink_id", alt.Tooltip("start_time:Q", format=".2f"),
                     alt.Tooltip("duration:Q", title="süre (s)", format=".3f")]))
    layers.append(alt.Chart(f).mark_line(color=COLORS["signal"], strokeWidth=1).encode(
        x=alt.X("time:Q", title="zaman (s) — fare tekerleği ile yakınlaştır, sürükle"),
        y=alt.Y("signal:Q", title=name, scale=alt.Scale(domain=[0, ymax]))).add_params(zoom))
    if not math.isnan(res.threshold):
        layers.append(alt.Chart(pd.DataFrame({"y": [res.threshold]})).mark_rule(
            color=COLORS["threshold"], strokeDash=[6, 4]).encode(y="y:Q"))
    return alt.layer(*layers).properties(height=320)


def tab_video(s: Settings) -> None:
    st.subheader("Video dosyasında kırpma analizi")
    if not MODEL_PATH.exists():
        st.error("MediaPipe modeli bulunamadı. Önce `python scripts/download_model.py` çalıştırın.")
        return
    samples = sample_videos()
    c1, c2 = st.columns(2)
    src_opts = ["Video yükle"] + (["Eyeblink8 örnek videosu"] if samples is not None else [])
    src = c1.radio("Kaynak", src_opts, horizontal=True)
    video_path, labels, valid_range, name = None, None, None, None
    tmp_dir = Path(tempfile.gettempdir()) / "blink_app"
    tmp_dir.mkdir(exist_ok=True)

    if src == "Video yükle":
        up = c1.file_uploader("Video (mp4, avi, mov, mkv, webm)", type=["mp4", "avi", "mov", "mkv", "webm"])
        lab_up = c2.file_uploader("İsteğe bağlı: etiket CSV'si (blink_id, start_frame, end_frame)",
                                  type=["csv"])
        if up is not None:
            data = up.getvalue()
            digest = hashlib.md5(data).hexdigest()[:12]
            video_path = tmp_dir / f"{digest}{Path(up.name).suffix.lower()}"
            if not video_path.exists():
                video_path.write_bytes(data)
            name = up.name
        if lab_up is not None:
            try:
                labels = read_labels(lab_up)
            except Exception as e:
                c2.error(f"Etiket dosyası okunamadı: {e}")
    else:
        vid = c1.selectbox("Video", samples.video_id,
                           format_func=lambda v: f"{v} ({int(samples.set_index('video_id').loc[v, 'n_blinks'])} etiketli kırpma)")
        row = samples.set_index("video_id").loc[vid]
        video_path, name = ROOT / row.video_path, vid
        labels = pd.read_csv(ROOT / row.label_path)
        # Etiketleme her videoda kare 0'dan başlamıyor; etiketsiz bölge değerlendirilmez.
        valid_range = (int(row.annot_start), int(row.annot_end))
        c2.info(f"Etiketler otomatik yüklendi ({len(labels)} kırpma, etiketli kareler "
                f"{valid_range[0]}–{valid_range[1]}). Uzun video: işlem birkaç dakika sürebilir.")

    make_video = c1.checkbox("İşaretli çıktı video üret", value=True)
    if video_path is None:
        st.info("Başlamak için bir video yükleyin.")
        return

    key = (str(video_path), s.method, s.cfg, make_video)
    if c1.button("▶️ Analiz et", type="primary"):
        bar = st.progress(0.0, text="İşleniyor…")
        out_video = tmp_dir / f"annotated_{hashlib.md5(str(key).encode()).hexdigest()[:10]}.mp4"
        t0 = time.time()

        def progress(done: int, total: int) -> None:
            el = time.time() - t0
            eta = el / max(done, 1) * (total - done)
            bar.progress(min(done / max(total, 1), 1.0),
                         text=f"İşleniyor… {done}/{total} kare · {done / max(el, 1e-6):.0f} kare/s · "
                              f"kalan ~{eta:.0f} s")
        try:
            res = analyze_video(video_path, s.cfg, s.method, out_video if make_video else None, progress)
        except Exception as e:
            bar.empty()
            st.error(f"Video işlenemedi: {e}")
            return
        bar.empty()
        st.session_state["video_result"] = (key, res, out_video if make_video else None, name)

    stored = st.session_state.get("video_result")
    if not stored or stored[0] != key:
        st.caption("Ayarlar kenar çubuğundan değiştirilebilir. **Analiz et** ile başlatın.")
        return
    _, res, out_video, name = stored
    show_video_result(res, out_video, name, labels, valid_range)


def show_video_result(res: VideoAnalysis, out_video: Path | None, name: str,
                      labels: pd.DataFrame | None, valid_range: tuple[int, int] | None) -> None:
    s = res.summary()
    if s["kare"] == 0:
        st.error("Videodan hiç kare okunamadı.")
        return
    if s["yüz_bulunan_%"] < 1:
        st.warning("Videonun hiçbir karesinde yüz bulunamadı; kırpma tespiti yapılamadı.")
    st.markdown(f"#### Sonuç: {name}  ·  yöntem: {res.method}")
    cols = st.columns(6)
    cols[0].metric("Kırpma", s["kırpma"])
    cols[1].metric("Kırpma / dk", fmt(s["kırpma_dk"]))
    cols[2].metric("Ort. süre", f"{fmt(s['ort_süre_ms'], '.0f')} ms")
    cols[3].metric("Uzun kapanma", s["uzun_kapanma"])
    cols[4].metric("Eşik", fmt(s["eşik"], ".3f"))
    cols[5].metric("Yüz bulunan", f"%{s['yüz_bulunan_%']:.1f}")

    if labels is not None:
        tol_s = st.slider("Eşleştirme toleransı (s)", 0.0, 0.5, EvalConfig().tolerance_s, 0.05)
        preds = list(zip(res.blinks.start_frame, res.blinks.end_frame))
        gts = list(zip(labels.start_frame, labels.end_frame))
        m = match_blinks(preds, gts, int(round(tol_s * res.fps)), valid_range=valid_range)
        st.markdown("##### Etiketlere göre başarı")
        mc = st.columns(6)
        for c, (k, v) in zip(mc, [("Precision", f"{m.precision:.3f}"), ("Recall", f"{m.recall:.3f}"),
                                  ("F1", f"{m.f1:.3f}"), ("TP", m.tp), ("FP", m.fp), ("FN", m.fn)]):
            c.metric(k, v)

    st.markdown("##### EAR – zaman")
    st.altair_chart(signal_chart(res, labels), width="stretch")
    st.caption("Lacivert: sinyal · kırmızı kesikli: eşik · yeşil: tespit edilen kırpma"
               + (" · turuncu: etiketli kırpma" if labels is not None else ""))

    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("##### Tespit edilen kırpmalar")
        st.dataframe(res.blinks.round(3), width="stretch", height=300, hide_index=True)
        d1, d2, d3 = st.columns(3)
        d1.download_button("⬇️ blinks.csv", res.blinks.round(4).to_csv(index=False), "blinks.csv", "text/csv")
        d2.download_button("⬇️ frame_ear.csv", res.frames.to_csv(index=False, float_format="%.5f"),
                           "frame_ear.csv", "text/csv")
        if out_video is not None and Path(out_video).exists():
            d3.download_button("⬇️ işaretli video", Path(out_video).read_bytes(), "annotated.mp4", "video/mp4")
    with c2:
        if out_video is not None and Path(out_video).exists():
            st.markdown("##### İşaretli çıktı video")
            st.video(str(out_video))


# =============================================================================
# Sonuçlar
# =============================================================================

FAMILY_TR = {"EAR kalibre": "EAR – kalibre eşik", "EAR sabit": "EAR – sabit eşik", "Haar": "Haar Cascade"}


def tab_results() -> None:
    st.subheader("Eyeblink8 değerlendirme sonuçları")
    if not (RESULTS_DIR / "best_settings.csv").exists():
        st.info("Henüz değerlendirme yapılmamış. `python scripts/evaluate.py` çalıştırın.")
        return
    best = pd.read_csv(RESULTS_DIR / "best_settings.csv")
    cv = pd.read_csv(RESULTS_DIR / "cv_results.csv") if (RESULTS_DIR / "cv_results.csv").exists() else None
    grid = pd.read_csv(RESULTS_DIR / "eval_grid.csv")
    idx = pd.read_csv(DATA_DIR / "labels" / "index.csv") if (DATA_DIR / "labels" / "index.csv").exists() else None
    if idx is not None:
        st.caption(f"{len(idx)} video · {int(idx.n_blinks.sum())} etiketli kırpma "
                   f"({int(idx.n_partial.sum())} yarım) · tolerans {EvalConfig().tolerance_s} s · mikro ortalama")

    policy = st.radio("Etiket politikası", ["all", "full_only"], horizontal=True,
                      format_func=lambda p: "Tüm etiketler (ana sonuç)" if p == "all"
                      else "Yarım kırpmalar hariç")
    d = DEFAULTS
    dflt = grid[(grid.policy == policy) & (grid.method == "EAR") & (grid["mode"] == "calibrated")
                & np.isclose(grid.param, d.threshold_ratio) & (grid.N == d.consec_frames)]
    rows = []
    if len(dflt):
        r = dflt.iloc[0]
        rows.append({"Yöntem": "EAR – kalibre (varsayılan)", "Ayar": f"oran {r.param:.2f}, N={int(r.N)}",
                     "TP": r.TP, "FP": r.FP, "FN": r.FN, "Precision": r.precision, "Recall": r.recall, "F1": r.F1})
    for r in best[best.policy == policy].itertuples():
        ayar = f"N={int(r.N)}" if r.family == "Haar" else (
            f"oran {r.param:.2f}, N={int(r.N)}" if "kalibre" in r.family else f"eşik {r.param:.2f}, N={int(r.N)}")
        rows.append({"Yöntem": FAMILY_TR[r.family] + " (en iyi)", "Ayar": ayar, "TP": r.TP, "FP": r.FP,
                     "FN": r.FN, "Precision": r.precision, "Recall": r.recall, "F1": r.F1})
    st.markdown("##### EAR vs Haar (tüm veri, en iyi ayarlar)")
    st.dataframe(pd.DataFrame(rows).style.format({"Precision": "{:.3f}", "Recall": "{:.3f}", "F1": "{:.3f}",
                                                  "TP": "{:.0f}", "FP": "{:.0f}", "FN": "{:.0f}"})
                 .background_gradient(subset=["F1"], cmap="Greens", vmin=0.2, vmax=1.0),
                 width="stretch", hide_index=True)

    if cv is not None:
        _render_cv(cv, policy)
    _render_default_choice()

    figs = RESULTS_DIR / "figures"
    c1, c2 = st.columns(2)
    if (figs / "ear_vs_haar_per_video.png").exists():
        c1.image(str(figs / "ear_vs_haar_per_video.png"), caption="Video bazında F1: EAR vs Haar")
    if (figs / "ear_distribution.png").exists():
        c2.image(str(figs / "ear_distribution.png"), caption="Açık göz ve kırpma EAR dağılımı")
    if (figs / "f1_heatmap.png").exists():
        st.markdown("##### Eşik taraması")
        st.image(str(figs / "f1_heatmap.png"), caption="F1: eşik (oran / sabit) × N")
    if (RESULTS_DIR / "calib_sensitivity.csv").exists():
        st.markdown("##### Kalibrasyon süresi duyarlılığı")
        cs = pd.read_csv(RESULTS_DIR / "calib_sensitivity.csv").rename(columns={
            "calib_seconds": "kalibrasyon (s)", "default_F1": "varsayılan ayar F1",
            "best_param": "en iyi oran", "best_N": "en iyi N", "best_F1": "en iyi F1",
            "LOVO_F1": "LOVO F1", "LOSO_F1": "LOSO F1", "LOSO_worst_subject_F1": "LOSO en kötü kişi F1"})
        fmts = {c: "{:.3f}" for c in cs.columns} | {"kalibrasyon (s)": "{:g}", "en iyi N": "{:d}",
                                                     "en iyi oran": "{:.2f}"}
        st.dataframe(cs.style.format(fmts), width="stretch", hide_index=True)
        st.caption("Uzun kalibrasyon açık göz EAR'ını daha iyi tahmin eder; 3 s kullanım kolaylığı için seçildi.")
    ears = sorted(figs.glob("ear_time_*.png"))
    if ears:
        st.markdown("##### EAR – zaman grafikleri (etiketli kırpmalar işaretli)")
        pick = st.selectbox("Video", [p.stem.replace("ear_time_", "") for p in ears])
        st.image(str(figs / f"ear_time_{pick}.png"))
    if (RESULTS_DIR / "per_video_best.csv").exists():
        with st.expander("Video bazında ayrıntılı tablo"):
            st.dataframe(pd.read_csv(RESULTS_DIR / "per_video_best.csv").style.format(precision=3),
                         width="stretch", hide_index=True)
    _render_paper_comparison()
    _render_error_analysis()


def _render_cv(cv: pd.DataFrame, policy: str) -> None:
    """LOVO ve LOSO'yu ayrı tablolarda gösterir.

    Eyeblink8'de 8 video 4 kişiye aittir (her kişiden 2 video). LOVO'da test videosunun
    sahibi eğitimde de bulunur; LOSO bu sızıntıyı kaldırdığı için yeni kullanıcıya daha
    dürüst bir tahmindir.
    """
    fmt = {"precision": "{:.3f}", "recall": "{:.3f}", "F1": "{:.3f}", "en kötü kat F1": "{:.3f}"}
    for name, title, note in [
        ("LOVO", "Video-dışarıda-bırak (LOVO)",
         "Ayar 7 videoda seçilip 8. videoda ölçülür (8 kat). Test videosunun sahibinin diğer videosu "
         "eğitimde olduğu için iyimser olabilir."),
        ("LOSO", "Kişi-dışarıda-bırak (LOSO)",
         "Ayar 3 kişinin 6 videosunda seçilip 4. kişinin 2 videosunda ölçülür (4 kat). Hiç görülmemiş "
         "bir kullanıcıdaki başarıyı en dürüst biçimde tahmin eder."),
    ]:
        d = cv[(cv.cv == name) & (cv.policy == policy)].assign(Yöntem=lambda x: x.family.map(FAMILY_TR))
        if d.empty:
            continue
        st.markdown(f"##### {title}")
        st.dataframe(d[["Yöntem", "TP", "FP", "FN", "precision", "recall", "F1", "worst_fold_F1",
                        "chosen_settings"]]
                     .rename(columns={"worst_fold_F1": "en kötü kat F1",
                                      "chosen_settings": "katlarda seçilen ayarlar (oran-eşik/N)"})
                     .style.format(fmt), width="stretch", hide_index=True)
        st.caption(note)
    folds = RESULTS_DIR / "cv_folds.csv"
    if folds.exists():
        with st.expander("LOSO katları (kişi bazında)"):
            f = pd.read_csv(folds)
            f = f[(f.cv == "LOSO") & (f.policy == policy)].assign(Yöntem=lambda x: x.family.map(FAMILY_TR))
            st.dataframe(f[["Yöntem", "group", "chosen_param", "chosen_N", "TP", "FP", "FN", "precision",
                            "recall", "F1"]].rename(columns={"group": "test kişisi", "chosen_param": "seçilen",
                                                             "chosen_N": "N"})
                         .style.format({"seçilen": "{:.2f}", "precision": "{:.3f}", "recall": "{:.3f}",
                                        "F1": "{:.3f}"}), width="stretch", hide_index=True)


def _render_default_choice() -> None:
    """Varsayılan ayarın neden seçildiğini kişi bazında sağlamlık tablosuyla açıklar."""
    path = RESULTS_DIR / "subject_robustness.csv"
    if not path.exists():
        return
    st.markdown("##### Varsayılan ayar neden seçildi?")
    d = DEFAULTS
    st.markdown(
        f"- **Kalibre mod:** sabit eşik tüm veride biraz daha iyi, ama LOSO'da en kötü kişide daha zayıf "
        f"(0.720'ye karşı 0.773). Göz yapısı farklı yeni bir kullanıcıya kalibrasyon daha iyi uyum sağlar.\n"
        f"- **Oran {d.threshold_ratio:.2f}:** N={d.consec_frames} sabitken **en kötü kişinin F1'ini** en yükseğe "
        f"çıkaran oran. Ortalamayı değil en kötü kişiyi korumak, yeni kullanıcıda sürprizi azaltır.\n"
        f"- **N={d.consec_frames}:** N=1 tüm veride aynı F1'i veriyor, ancak webcam'de tek karelik landmark "
        f"titremesini kırpma saymamak için 2 kare istenir.\n"
        "- Seçim tüm veriyle yapıldığından gerçekçi beklenti **LOSO F1**'dir, aşağıdaki tablodaki değil.")
    r = pd.read_csv(path)
    r = r[r["mode"] == "calibrated"].sort_values("subject_min_F1", ascending=False).head(8)
    cols = ["param", "N", "precision", "recall", "F1", "subject_min_F1"] + [c for c in r.columns
                                                                           if c.startswith("F1_K")]
    r = r[cols].rename(columns={"param": "oran", "subject_min_F1": "en kötü kişi F1"})
    st.dataframe(r.style.format({c: "{:.3f}" for c in r.columns if c not in ("oran", "N")} | {"oran": "{:.2f}"})
                 .apply(lambda row: ["background-color: #d8f3dc"
                                     if np.isclose(row["oran"], d.threshold_ratio) and row["N"] == d.consec_frames
                                     else "" for _ in row], axis=1),
                 width="stretch", hide_index=True)
    st.caption("Kalibre mod, en kötü kişi F1'ine göre ilk 8 ayar. Yeşil satır: varsayılan.")


def _render_paper_comparison() -> None:
    """Soukupová & Čech (2016) ile karşılaştırma; yalnızca kaynakta doğrulanan sayılar."""
    path = RESULTS_DIR / "paper_comparison.csv"
    if not path.exists():
        return
    st.markdown("##### Soukupová & Čech (2016) ile karşılaştırma (Eyeblink8)")
    p = pd.read_csv(path)
    # Makale satırlarında "bizim protokol" sütunu yok: boş hücre "None" değil "–" görünsün.
    p = p.rename(columns={"F1_bizim_protokol": "F1 (bizim protokol, ±0.2 s)"})
    for c in ["precision", "recall", "F1", "F1 (bizim protokol, ±0.2 s)"]:
        p[c] = p[c].map(lambda v: "–" if pd.isna(v) else f"{v:.3f}")
    st.dataframe(p, width="stretch", hide_index=True)
    st.caption(
        "Makale sayıları: Soukupová (2016), teknik rapor CTU-CMP-2016-05, Tablo 5.1 (Eyeblink8, "
        "Intraface landmark). Bizim P/R/F1 aynı protokolle hesaplandı: IoU > 0.2 olan çiftler, IoU'ya "
        "göre birebir eşleştirme. Landmark dedektörü, etiket sayısı (394'e karşı 408) ve eşik "
        "seçimi farklı olduğundan karşılaştırma yalnızca açıklayıcıdır.")


def _render_error_analysis() -> None:
    """Yanlış alarm / kaçırma nedenleri ve örnek kareler (scripts/analyze_errors.py)."""
    ea = RESULTS_DIR / "error_analysis"
    if not (ea / "summary.csv").exists():
        return
    st.markdown("##### Hata analizi (varsayılan ayar)")
    st.dataframe(pd.read_csv(ea / "summary.csv").style.format({"oran_%": "{:.1f}"}),
                 width="stretch", hide_index=True)
    st.caption("Nedenler MediaPipe blendshape skorlarıyla atandı: mouthSmile ≥ 0.5 → gülümseme, "
               "eyeLookDown ≥ 0.3 → aşağı bakma. Örneklerde sol kare 1.5 s önceki normal hâl, sağ kare alarm anı.")
    imgs = [("fp_gulumseme.png", "Gülümseme: yanaklar alt göz kapağını iter"),
            ("fp_asagi_bakma.png", "Aşağı bakma: üst kapak iner (içecek / göz ovma da bu grupta)"),
            ("fp_diger.png", "Diğer yanlış alarmlar"),
            ("fn_ornekler.png", "Kaçırılan kırpmalar: en kapalı kare")]
    pick = st.selectbox("Örnek kareler", [c for f, c in imgs if (ea / f).exists()])
    st.image(str(ea / dict((c, f) for f, c in imgs)[pick]))


# =============================================================================
# Yöntem
# =============================================================================

STATE_DOT = """
digraph {
  rankdir=LR; bgcolor="transparent";
  node [shape=circle, style=filled, fontname="Helvetica", fontsize=12, width=1.1, fixedsize=true];
  OPEN    [fillcolor="#a8dadc", label="OPEN\\naçık"];
  CLOSING [fillcolor="#ffe8a1", label="CLOSING\\nkapanıyor"];
  CLOSED  [fillcolor="#f4a5a5", label="CLOSED\\nkapalı"];
  edge [fontname="Helvetica", fontsize=10];
  OPEN -> CLOSING [label="EAR < eşik"];
  CLOSING -> CLOSING [label="EAR < eşik\\nsayaç < N"];
  CLOSING -> CLOSED [label="sayaç ≥ N"];
  CLOSING -> OPEN [label="EAR ≥ eşik\\n(gürültü, sayılmaz)"];
  CLOSED -> CLOSED [label="EAR < eşik\\n(süre > 0.4 s → uyarı)"];
  CLOSED -> OPEN [label="EAR ≥ eşik\\n+1 KIRPMA", color="#2a9d8f", fontcolor="#2a9d8f", penwidth=2];
}
"""


def tab_method() -> None:
    st.subheader("Yöntem: Eye Aspect Ratio (EAR) + durum makinesi")
    st.markdown("**1) Yüz noktaları.** Her karede MediaPipe FaceLandmarker (Tasks API) yüzde 478 nokta "
                "bulur. Her göz için 6 nokta kullanılır.")
    c1, c2 = st.columns([3, 2], gap="large")
    if (ROOT / "assets" / "eye_schema.png").exists():
        c1.image(str(ROOT / "assets" / "eye_schema.png"), caption="EAR şeması: açık ve kapalı göz")
    if (RESULTS_DIR / "index_check" / "eye_indices.png").exists():
        c2.image(str(RESULTS_DIR / "index_check" / "eye_indices.png"),
                 caption="Gerçek görüntüde MediaPipe göz noktaları (Eyeblink8)")
    st.markdown("**2) Eye Aspect Ratio** (Soukupová & Čech, 2016)")
    st.latex(r"\mathrm{EAR} = \frac{\lVert p_2 - p_6 \rVert + \lVert p_3 - p_5 \rVert}{2\,\lVert p_1 - p_4 \rVert}")
    st.markdown(
        "- Pay iki **dikey** göz açıklığıdır: göz kapanınca ~0'a iner.\n"
        "- Payda **yatay** genişliktir: kırpmada değişmez. Payda iki mesafe olduğu için 2 ile çarpılır.\n"
        "- Oran olduğundan kameraya uzaklıktan ve baş eğiminden bağımsızdır. İki gözün **ortalaması** "
        "kullanılır.\n"
        "- Mesafeler piksel cinsinden hesaplanır (normalize koordinatlar 4:3 görüntüde oranı bozar).")
    st.table(pd.DataFrame({"Göz": ["Sol (kişinin)", "Sağ (kişinin)"],
                           **{f"p{i + 1}": [LEFT_EYE_IDX[i], RIGHT_EYE_IDX[i]] for i in range(6)}}).set_index("Göz"))
    st.caption("İndeks doğrulaması: resmi MediaPipe göz konturunda ✔ · geometrik sıra 1420/1420 kare ✔ · "
               "elle işaretli göz köşelerine ortalama uzaklık 1.78 px (göz genişliği ≈ 26 px).")

    st.markdown("**3) Kalibrasyon.** İlk ~3 s'de açık göz EAR'ı ölçülür (en düşük %20 atılır, kırpmalar "
                "ortalamayı düşürmesin) ve **eşik = oran × açık göz EAR** alınır. Böylece göz yapısı "
                f"farklı kişilere uyum sağlanır. Varsayılan oran {DEFAULTS.threshold_ratio:.2f} (Eyeblink8'de kişi bazında en kötü "
                "sonucu iyileştirecek biçimde seçildi).")
    st.markdown("**4) Durum makinesi.** EAR **en az N ardışık kare** eşiğin altında kalıp tekrar açılırsa "
                "1 kırpma sayılır. Tek karelik titremeler elenir, bir kırpma iki kez sayılmaz. "
                "Yüz bulunamayan kareler durumu değiştirmez.")
    st.graphviz_chart(STATE_DOT, width="stretch")
    st.markdown("**5) Baseline: Haar Cascade.** Yüz bulunur, yüzün üst kısmında `haarcascade_eye` ile "
                "göz aranır. Kaskad açık gözü tanıdığı için *yüz var ama göz yok = kapalı* kabul edilir. "
                "Bu sinyal **aynı durum makinesine** verilir; fark yalnızca sinyal kalitesinden gelir.")
    with st.expander("Kaynaklar"):
        st.markdown(
            "- T. Soukupová, J. Čech. *Real-Time Eye Blink Detection using Facial Landmarks.* CVWW 2016.\n"
            "- T. Drutarovsky, A. Fogelton. *Eye Blink Detection Using Variance of Motion Vectors.* "
            "ECCV Workshops 2014 (Eyeblink8 veri seti).\n"
            "- MediaPipe Face Landmarker — ai.google.dev/edge/mediapipe\n"
            "- P. Viola, M. Jones. *Rapid Object Detection using a Boosted Cascade of Simple Features.* CVPR 2001.")


# =============================================================================
# Ana sayfa
# =============================================================================

def main() -> None:
    s = sidebar()
    st.title("👁️ Otomatik Göz Kırpma Tespiti")
    st.caption("MediaPipe FaceLandmarker + Eye Aspect Ratio (EAR) · Haar Cascade karşılaştırması · "
               "Görüntü İşleme dersi projesi")
    tabs = st.tabs(["📷 Canlı Kamera", "🎞️ Video Analizi", "📊 Sonuçlar", "📐 Yöntem"])
    # NOT: Canlı sekme bir döngüde bekleyebildiği için en sona çizilir; diğer
    # sekmelerin içeriği o döngüden önce hazır olur.
    with tabs[1]:
        tab_video(s)
    with tabs[2]:
        tab_results()
    with tabs[3]:
        tab_method()
    with tabs[0]:
        tab_live(s)


if __name__ == "__main__":
    main()
