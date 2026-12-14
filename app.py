"""Otomatik Göz Kırpma Tespiti — Streamlit arayüzü.

Çalıştırma:
    streamlit run app.py

Arayüz yalnızca gösterim katmanıdır: tüm algılama `src/blink` paketindeki
BlinkPipeline / analyze_video / match_blinks ile yapılır (komut satırı
scriptleriyle birebir aynı kod).

Sekmeler: Canlı Kamera · Video Analizi
"""

from __future__ import annotations

import functools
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

import blink.pipeline as pipeline_mod  # noqa: E402
from blink.config import (  # noqa: E402
    DATA_DIR,
    LEFT_EYE_IDX,
    MODEL_PATH,
    RIGHT_EYE_IDX,
    DetectorConfig,
    EvalConfig,
    LandmarkerConfig,
)
from blink.detector import EyeState  # noqa: E402
from blink.expression import REASON_TR  # noqa: E402
from blink.labels import LabelError, read_labels  # noqa: E402
from blink.metrics import match_blinks  # noqa: E402
from blink.pipeline import BlinkPipeline, VideoAnalysis, analyze_video  # noqa: E402

st.set_page_config(page_title="Göz Kırpma Tespiti", page_icon="👀", layout="wide")

DEFAULTS = DetectorConfig()
# Pembe tema renkleri (.streamlit/config.toml ile uyumlu). Grafiklerde projeksiyonda
# da ayırt edilsin diye koyu mürdüm sinyal, mercan eşik, fuşya tespit, şeftali etiket.
COLORS = {"signal": "#4A2340", "threshold": "#E8505B", "pred": "#D6457F", "label": "#F5A66E"}
PLUM, PINK, FUCHSIA = "#4A2340", "#EC6FA0", "#C9306F"


def _bgr(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return b, g, r


# Görüntü üstü renkler (RGB onaltılık; OpenCV için BGR'ye çevrilir).
FX = {
    "eye_open": "#FF6FB5",  # göz konturu, açık: sıcak pembe
    "eye_closed": "#B5174F",  # kapalı: koyu fuşya
    "blink_glow": "#FF4FA3",  # kırpma anı parıltısı
    "long": "#F0625D",  # uzun kapanma: yumuşak mercan
    "skip": "#F9B48A",  # "Sayılmadı" şeridi: şeftali
    "calib": "#B04A86",  # kalibrasyon şeridi: gül kurusu
    "noface": "#9C6ADE",  # yüz yok: lavanta
}

THEME_CSS = f"""
<style>
/* Başlık ve genel yazı: yuvarlak, sevimli */
h1 {{ color: {PLUM}; letter-spacing: .01em; }}
h1 span, h2, h3 {{ color: {PLUM}; }}
/* Açıklama yazıları: soluk değil, okunur mürdüm-gri (zemine ~6:1) */
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{
  color: #74466A !important; opacity: 1 !important;
}}
[data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] div {{
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
  color: #74466A; font-weight: 600;
}}

/* Kartlar: beyaz, yuvarlak köşe, yumuşak pembe gölge */
[data-testid="stMetric"] {{
  background: #FFFFFF; border: 1px solid #F6C9DA; border-radius: 20px;
  padding: .6rem .8rem; box-shadow: 0 4px 14px rgba(214, 69, 127, .10);
}}
[data-testid="stMetricValue"] div {{
  white-space: nowrap; overflow: visible !important; text-overflow: clip !important;
}}
[data-testid="stMetricValue"] {{ color: {PLUM}; }}
[data-testid="stExpander"] details, [data-testid="stAlertContainer"], [data-testid="stFileUploaderDropzone"] {{
  border-radius: 18px !important;
}}
[data-testid="stExpander"] details {{ background: #FFFFFF; box-shadow: 0 2px 10px rgba(214, 69, 127, .08); }}
[data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"] {{
  background: #FFFFFF; border-radius: 20px; padding: .6rem .4rem .2rem;
  box-shadow: 0 4px 14px rgba(214, 69, 127, .10);
}}
/* Kamera görüntüsü (WebRTC iframe) ve videolar */
iframe[title*="streamlit_webrtc"], [data-testid="stVideo"] video, [data-testid="stImage"] img {{
  border-radius: 20px; box-shadow: 0 6px 20px rgba(214, 69, 127, .16);
}}

/* Sekmeler */
[data-baseweb="tab-list"] {{ gap: .4rem; }}
[data-baseweb="tab"] {{ border-radius: 999px 999px 0 0; padding: .3rem .9rem; font-weight: 700; }}

/* Butonlar: hap şeklinde, hafif gölge */
[data-testid="stBaseButton-secondary"] {{
  border: 1.5px solid #F2A7C3; background: #FFFFFF; color: {PLUM}; font-weight: 700;
  box-shadow: 0 2px 8px rgba(214, 69, 127, .10);
}}
[data-testid="stBaseButton-secondary"]:hover {{ border-color: #D6457F; color: #D6457F; background: #FFF0F6; }}
[data-testid="stBaseButton-primary"] {{ font-weight: 800; box-shadow: 0 4px 12px rgba(214, 69, 127, .30); }}

/* Kenar çubuğu başlıkları */
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h3 {{ color: {PLUM}; }}
[data-testid="stSidebar"] h3 {{
  font-size: 1.05rem; padding: .25rem .8rem; margin-top: .6rem; background: #FFFFFF;
  border-radius: 999px; display: inline-block; box-shadow: 0 1px 6px rgba(214, 69, 127, .12);
}}
</style>
"""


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
    sb.title("🎀 Ayarlar")

    sb.subheader("Yöntem")
    method_label = sb.radio(
        "Algılama yöntemi",
        ["EAR (MediaPipe)", "Haar Cascade (karşılaştırma)"],
        help=(
            "EAR: göz çevresindeki noktalardan gözün ne kadar açık olduğunu ölçer "
            "(önerilen). Haar: eski bir yöntem, sadece karşılaştırma için."
        ),
    )
    method = "EAR" if method_label.startswith("EAR") else "Haar"
    expr_filter = sb.toggle(
        "İfade filtresi (gülümseme / aşağı bakma)",
        value=False,
        disabled=(method == "Haar"),
        help=(
            "Açıkken gülümseyince ya da aşağı bakınca gözün kısılması kırpma sayılmaz. "
            "Göz tam kapanırsa yine sayılır. Sadece canlı kamerada çalışır."
        ),
    )

    sb.subheader("Eşik ayarları")
    mode_label = sb.radio(
        "Eşik modu",
        ["Kalibrasyon (kişiye özel)", "Sabit eşik"],
        disabled=(method == "Haar"),
        help=(
            "Kalibrasyon: ilk saniyelerde açık gözünüz ölçülür ve eşik size göre "
            "ayarlanır (önerilen). Sabit: herkese aynı eşik."
        ),
    )
    mode = "calibrated" if mode_label.startswith("Kalibrasyon") else "fixed"
    ratio = sb.slider(
        "Eşik oranı",
        0.40,
        0.90,
        DEFAULTS.threshold_ratio,
        0.05,
        disabled=(method == "Haar" or mode == "fixed"),
        help=(
            "Göz, açık hâlinin bu oranının altına inince 'kapalı' sayılır. "
            "Büyütürseniz daha çok kırpma yakalanır ama yanlış alarm da artar."
        ),
    )
    calib_s = sb.slider(
        "Kalibrasyon süresi (s)",
        1.0,
        10.0,
        DEFAULTS.calib_seconds,
        0.5,
        disabled=(method == "Haar" or mode == "fixed"),
        help="Başta açık gözünüzün ölçüleceği süre. Bu sürede kameraya normal bakın.",
    )
    fixed = sb.slider(
        "Sabit eşik",
        0.08,
        0.30,
        DEFAULTS.fixed_threshold,
        0.01,
        disabled=(method == "Haar" or mode == "calibrated"),
        help="Sabit eşik modunda kullanılır: göz açıklık değeri bunun altına inince göz 'kapalı' sayılır.",
    )
    n = sb.slider(
        "Ardışık kapalı kare (N)",
        1,
        8,
        DEFAULTS.consec_frames,
        help=(
            "Kırpma sayılması için gözün en az kaç kare kapalı kalması gerektiği. "
            "Daha kısa kapanmalar titreme sayılır. Normal kırpma 4–8 kare sürer."
        ),
    )
    long_s = sb.slider(
        "Uzun kapanma uyarısı (s)",
        0.20,
        2.00,
        DEFAULTS.long_closure_s,
        0.10,
        format="%.2f",
        help="Göz bu süreden uzun kapalı kalırsa yorgunluk uyarısı verilir.",
    )

    cfg = DetectorConfig(
        threshold_mode=mode,
        fixed_threshold=fixed,
        threshold_ratio=ratio,
        calib_seconds=calib_s,
        consec_frames=n,
        long_closure_s=long_s,
    )

    sb.subheader("Kamera")
    source = sb.radio(
        "Kamera kaynağı",
        ["Tarayıcı (önerilen)", "Bilgisayar kamerası (yedek)"],
        help=(
            "Tarayıcı: kamera tarayıcı üzerinden açılır. Bilgisayar kamerası: "
            "tarayıcıda kamera açılmazsa kamerayı doğrudan açar (uygulama kendi "
            "bilgisayarınızda çalışıyorsa)."
        ),
    )
    mirror = sb.checkbox("Görüntüyü aynala", value=True, help="Görüntüyü ayna gibi gösterir.")
    if sb.button(
        "🔄 Kalibrasyonu yeniden başlat",
        width="stretch",
        help="Açık gözü yeniden ölçer ve sayacı sıfırlar. Kişi, ışık ya da kamera açısı değişince kullanın.",
    ):
        st.session_state["live_cmd"] = "recalibrate"
    if sb.button("0️⃣ Sayacı sıfırla", width="stretch", help="Kırpma sayacını sıfırlar; eşik korunur."):
        st.session_state["live_cmd"] = "reset"
    sb.caption("Ayar değişince sayaç korunur; yalnızca yöntem değişince sıfırlanır.")
    return Settings(method, cfg, mirror, "webrtc" if source.startswith("Tarayıcı") else "opencv", expr_filter)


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
    calib_remaining: float = 0.0  # kalibrasyonun bitmesine kalan süre (s)
    since_blink: float = math.inf  # son sayılan kırpmadan bu yana geçen süre (s)
    expr_filter: bool = False
    suppressed: int = 0  # ifade filtresinin saymadığı alarm sayısı
    since_suppressed: float = math.inf
    suppressed_reason: str = ""
    n: int = 2  # ayarlı N (ardışık kapalı kare)
    last_blink_frames: int = 0  # son kırpmada göz kaç kare kapalı kaldı
    short_rejected: int = 0  # N'ye ulaşmadığı için sayılmayan kısa kapanma sayısı
    since_short: float = math.inf
    last_short_frames: int = 0
    no_face_s: float = 0.0  # yüz kaç saniyedir görünmüyor
    dark: bool = False  # görüntü çok karanlık mı (yüz bulunamayınca bakılır)
    frame_age: float = 0.0  # son kareden bu yana geçen süre (kamera koptu mu?)


# --- Kare üstü görsel geri bildirim ------------------------------------------
# OpenCV'nin putText'i Türkçe karakter (ı, ş, ğ) çizemez; büyük ve okunaklı yazılar
# için matplotlib ile gelen DejaVu yazı tipi PIL ile kullanılır.

BLINK_FLASH_S = 0.35  # kırpma anında pembe parıltının görünme süresi
SUPPRESS_FLASH_S = 1.0  # ifade filtresi alarm bastırınca şeftali şeridin süresi
SHORT_FLASH_S = 0.6  # N'den kısa kapanmada şeftali şeridin süresi
NO_FACE_WARN_S = 0.5  # yüz bu kadar süre görünmezse uyarı (tek karelik kayıplarda titremesin)
DARK_LEVEL = 40  # ortalama parlaklık (0-255) bunun altındaysa "ortam karanlık" denir
STALE_FRAME_S = 3.0  # bu kadar süre kare gelmezse "kamera bağlantısı koptu" denir


@st.cache_resource
def _font(size: int):
    from matplotlib import font_manager
    from PIL import ImageFont

    try:
        return ImageFont.truetype(font_manager.findfont("DejaVu Sans:bold"), size)
    except Exception:  # yazı tipi bulunamazsa varsayılan (küçük ama çalışır)
        return ImageFont.load_default()


def draw_banner(
    img: np.ndarray, text: str, sub: str = "", color: str = FX["calib"], text_color: tuple = (255, 255, 255)
) -> np.ndarray:
    """Karenin altına yarı saydam bir şerit ve büyük Türkçe yazı çizer.

    `color`: şerit rengi ("#RRGGBB"). Açık zeminli şeritte (şeftali) koyu yazı verilir.
    """
    from PIL import Image, ImageDraw

    h, w = img.shape[:2]
    band = int(h * (0.24 if sub else 0.16))
    overlay = img.copy()
    cv2.rectangle(overlay, (0, h - band), (w, h), _bgr(color), -1)
    img = cv2.addWeighted(overlay, 0.84, img, 0.16, 0)
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(pil)
    big, small = _font(max(18, int(h * 0.075))), _font(max(12, int(h * 0.042)))
    y = h - band + int(band * 0.12)
    tw = d.textlength(text, font=big)
    d.text(((w - tw) / 2, y), text, font=big, fill=text_color)
    if sub:
        sw = d.textlength(sub, font=small)
        d.text(((w - sw) / 2, y + int(h * 0.095)), sub, font=small, fill=text_color)
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


STATE_TR = {EyeState.OPEN: "AÇIK", EyeState.CLOSING: "KAPANIYOR", EyeState.CLOSED: "KAPALI"}


def draw_compact_overlay(img: np.ndarray, info, pipe: BlinkPipeline) -> np.ndarray:
    """Canlı görüntü için sade çizim: göz çevresi + küçük "EAR / Durum" kutusu.

    Kırpma sayısı kasıtlı olarak çizilmez; tek sayaç sağ paneldedir. (Komut
    satırı ve video çıktıları src/blink/video.py'deki ayrıntılı çizimi kullanır.)
    """
    from PIL import Image, ImageDraw

    det = pipe.det
    closed = det.state == EyeState.CLOSED
    if info.landmarks is not None:
        color = _bgr(FX["eye_closed"] if closed else FX["eye_open"])
        for idx_set in (LEFT_EYE_IDX, RIGHT_EYE_IDX):
            pts = info.landmarks[list(idx_set)].astype(int)
            cv2.polylines(img, [pts.reshape(-1, 1, 2)], True, color, 2, cv2.LINE_AA)
    if pipe.method == "Haar" and info.haar_face is not None:
        x, y, w, h = info.haar_face
        cv2.rectangle(img, (x, y), (x + w, y + h), _bgr(FX["skip"]), 2)
        for ex, ey, ew, eh in info.haar_eyes or []:
            cv2.rectangle(img, (ex, ey), (ex + ew, ey + eh), _bgr(FX["skip"]), 2)

    val = pipe.signal_of(info)
    val_txt = "–" if val is None or math.isnan(val) else f"{val:.2f}"
    plum = (74, 35, 64)
    if info.landmarks is None and pipe.method != "Haar":
        state_txt, state_rgb = "yüz yok", (110, 60, 170)
    elif det.calibrating:
        state_txt, state_rgb = "kalibrasyon", (150, 50, 110)
    else:
        state_txt = STATE_TR.get(det.state, str(det.state.value))
        state_rgb = (181, 23, 79) if closed else plum
    name = "EAR" if pipe.signal_name == "EAR" else "Skor"
    h = img.shape[0]
    f = _font(max(12, int(h * 0.036)))
    line = int(h * 0.05)
    bw, bh = int(h * 0.40), 2 * line + 14
    # Yarı saydam beyaz-pembe, yuvarlak köşeli kutu; koyu mürdüm yazı.
    # Yalnızca kutunun bulunduğu bölge dönüştürülür (tüm kareyi PIL'e çevirmek ~4 ms sürüyordu).
    rh, rw = min(img.shape[0], bh + 16), min(img.shape[1], bw + 16)
    roi = img[:rh, :rw]
    pil = Image.fromarray(cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)).convert("RGBA")
    layer = Image.new("RGBA", pil.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(
        (8, 8, 8 + bw, 8 + bh), radius=int(bh * 0.3), fill=(255, 240, 246, 215), outline=(236, 111, 160, 255), width=2
    )
    d.text((20, 14), f"{name}: {val_txt}", font=f, fill=(*plum, 255))
    d.text((20, 14 + line), f"Durum: {state_txt}", font=f, fill=(*state_rgb, 255))
    pil = Image.alpha_composite(pil, layer).convert("RGB")
    img[:rh, :rw] = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)
    return img


def draw_border(img: np.ndarray, color: str, thickness: int = 14) -> np.ndarray:
    """Kenarlardan içeri doğru sönen yumuşak bir parıltı çizer (sert çerçeve yerine).

    Maske kenardan `thickness` piksel içeride sıfırdır; bu yüzden yalnızca dört kenar
    şeridi hesaplanır (tüm kareyi işlemek ~6 ms sürüyordu).
    """
    h, w = img.shape[:2]
    t = max(1, min(thickness, h // 2, w // 2))
    alpha = _glow_mask(h, w, t)
    tint = np.array(_bgr(color), dtype=np.float32)
    out = img.copy()
    for sl in (np.s_[:t, :], np.s_[h - t :, :], np.s_[t : h - t, :t], np.s_[t : h - t, w - t :]):
        a = alpha[sl][..., None]
        out[sl] = (img[sl].astype(np.float32) * (1 - a) + tint * a).astype(np.uint8)
    return out


@functools.lru_cache(maxsize=16)
def _glow_mask(h: int, w: int, width: int) -> np.ndarray:
    """Kenara uzaklığa göre saydamlık: kenarda ~0.9, `width` piksel içeride 0."""
    ys, xs = np.arange(h)[:, None], np.arange(w)[None, :]
    dist = np.minimum(np.minimum(ys, h - 1 - ys), np.minimum(xs, w - 1 - xs)).astype(np.float32)
    return (0.9 * np.clip(1 - dist / max(width, 1), 0, 1) ** 1.6).astype(np.float32)


class LiveEngine:
    """Kareleri BlinkPipeline'dan geçirir; ayar değişimi ve komutları thread-güvenli yönetir.

    NEDEN kilit: WebRTC kareleri ayrı bir thread'de işlenir, Streamlit ise ana
    thread'de durumu okur. Kilit olmadan yarım güncellenmiş durum okunabilir.

    NEDEN tek motor: Tarayıcı oturumu başına tek bir LiveEngine vardır
    (st.session_state). Görüntüdeki çizim ve sağ paneldeki sayaç aynı nesneden
    okunur. Eskiden her WebRTC işleyicisi kendi motorunu kuruyordu; işleyici
    yeniden kurulunca eski akış eski motoru (ör. 149) beslerken panel yeni motoru
    (ör. 12) gösterebiliyordu. Şimdi aynı anda yalnızca bir akış (`owner`) sayar.

    NEDEN model bir kez kurulur: MediaPipe modeli (FrameProcessor) motorda saklanır ve
    ayar değişince, sayaç sıfırlanınca ya da kalibrasyon yenilenince yeniden kullanılır.
    """

    OWNER_TIMEOUT_S = 1.0  # sahibi bu kadar süre kare göndermezse başka akış devralır

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.pipe: BlinkPipeline | None = None
        self.cfg = DEFAULTS
        self.method = "EAR"
        self.mirror = True
        self.expr_filter = False
        self._applied: tuple | None = None  # pipe'a son uygulanan (cfg, method, expr_filter)
        self._procs: dict[tuple[bool, bool], object] = {}  # (ifade skorları, Haar) -> FrameProcessor
        self._last_blink_t = -math.inf  # monotonic saat: son sayılan kırpma
        self._last_suppressed_t = -math.inf
        self._n_suppressed_seen = 0
        self._last_short_t = -math.inf
        self._n_short_seen = 0
        self._cmd: str | None = None
        # Zaman ve kare numarası motor ömrü boyunca artmaya devam eder (sıfırlanmaz):
        # aynı MediaPipe modeli yeniden kullanıldığı için zaman damgaları geri gidemez.
        self._t0 = time.monotonic()
        self._idx = 0
        self._last_t: float | None = None
        self._fps = 0.0
        self._face_seen_t = -math.inf
        self._dark = False
        self.error: str | None = None
        self._owner: object | None = None
        self._owner_t = -math.inf

    # -- ayarlar ve komutlar (Streamlit thread'i) ---------------------------------
    def configure(self, cfg: DetectorConfig, method: str, mirror: bool, expr_filter: bool = False) -> str | None:
        """Yeni ayarları kaydeder (bir sonraki karede uygulanır).

        Returns:
            Kamera çalışıyorsa kullanıcıya gösterilecek kısa açıklama (sayaç sıfırlandı mı,
            korunuyor mu); bir şey değişmediyse ya da kamera kapalıysa None.
        """
        with self.lock:
            old = (self.cfg, self.method, self.expr_filter)
            self.cfg, self.method, self.mirror, self.expr_filter = cfg, method, mirror, expr_filter
            if self.pipe is None or old == (cfg, method, expr_filter):
                return None
            if method != old[1]:
                return "Yöntem değişti: sayaç sıfırlandı, ölçüm baştan başlıyor."
            if cfg.threshold_mode != old[0].threshold_mode and cfg.threshold_mode == "calibrated" and method == "EAR":
                return f"Eşik modu değişti: kalibrasyon yeniden yapılıyor ({cfg.calib_seconds:g} sn). Sayaç korunuyor."
            return "Ayar uygulandı; sayaç korunuyor."

    def command(self, cmd: str) -> None:
        with self.lock:
            self._cmd = cmd

    # -- iç yardımcılar (kilit altında çağrılır) -------------------------------------
    def _processor(self, method: str, expr_filter: bool):
        """Gereken ayarda MediaPipe işlemcisini döndürür; yoksa bir kez kurar."""
        key = (expr_filter and method == "EAR", method == "Haar")
        if key not in self._procs:
            self._procs[key] = pipeline_mod.FrameProcessor(
                LandmarkerConfig(output_blendshapes=key[0]), with_haar=key[1]
            )
        return self._procs[key]

    def _restart(self) -> None:
        """Ölçümü sıfırdan başlatır: kalibrasyon, sayaç, filtre ve uyarı zamanlayıcıları.

        Model yeniden yüklenmez (motordaki işlemci kullanılır).
        """
        if self.pipe is not None:
            self.pipe.close()
        self.pipe = BlinkPipeline(
            self.cfg,
            self.method,
            expression_filter=self.expr_filter,
            processor=self._processor(self.method, self.expr_filter),
        )
        self._applied = (self.cfg, self.method, self.expr_filter)
        self._last_t, self._fps = None, 0.0
        self._n_suppressed_seen = self._n_short_seen = 0
        self._last_blink_t = self._last_suppressed_t = self._last_short_t = -math.inf

    def _apply_settings(self) -> None:
        """Değişen ayarları uygular. Yalnızca yöntem değişince sıfırlanır; diğerlerinde sayaç kalır."""
        if self.pipe is None or self.method != self.pipe.method:
            self._restart()
            return
        self.pipe.retune(self.cfg, self.expr_filter, self._processor(self.method, self.expr_filter))
        self._applied = (self.cfg, self.method, self.expr_filter)

    def _reset_counts(self) -> None:
        """Sayacı ve 'sayılmadı' sayaçlarını sıfırlar; eşik korunur."""
        self.pipe.det.reset_counts()
        self.pipe.suppressed.clear()
        self._n_suppressed_seen = self._n_short_seen = 0
        self._last_blink_t = self._last_suppressed_t = self._last_short_t = -math.inf

    # -- kare işleme (WebRTC thread'i) ------------------------------------------------
    def process(self, img: np.ndarray, source: object = None) -> np.ndarray:
        """Bir kareyi işler ve üzerine çizim yapılmış kareyi döndürür. Asla istisna fırlatmaz.

        `source`: kareyi gönderen akış. Aynı anda iki akış gelirse yalnızca sahibi
        sayılır; diğerinin karesi işlenmeden (sadece aynalanarak) geri döner.
        """
        with self.lock:
            try:
                if self.mirror:
                    img = cv2.flip(img, 1)
                now = time.monotonic()
                if source is not self._owner:
                    if now - self._owner_t < self.OWNER_TIMEOUT_S:
                        return img  # başka bir akış zaten sayıyor
                    if self._owner is not None or self.pipe is None:
                        # Yeni akış (kamera yeniden başlatıldı): temiz başlangıç.
                        self._restart()
                    self._owner = source
                self._owner_t = now
                if self.pipe is None or (self.cfg, self.method, self.expr_filter) != self._applied:
                    self._apply_settings()
                if self._cmd == "reset":
                    self._reset_counts()
                elif self._cmd == "recalibrate":
                    self._restart()  # yeni eşik + sayaç sıfır (görüntü ve panel birlikte)
                self._cmd = None
                if self._last_t is not None and now > self._last_t:
                    self._fps = 0.9 * self._fps + 0.1 / (now - self._last_t)
                self._last_t = now
                # Webcam'de fps sabit değil: zaman gerçek saatten alınır.
                info, blinks = self.pipe.step(img, self._idx, now - self._t0)
                self._idx += 1
                if info.landmarks is not None or self.pipe.method == "Haar":
                    self._face_seen_t, self._dark = now, False
                else:
                    # Yüz yok: karanlık mı? Küçültülmüş gri karenin ortalaması yeterli (~0.1 ms).
                    small = cv2.resize(img, (32, 24), interpolation=cv2.INTER_AREA)
                    self._dark = float(small.mean()) < DARK_LEVEL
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
                img = self._decorate(draw_compact_overlay(img, info, self.pipe), info, now)
                self.error = None
            except FileNotFoundError as e:
                self.error = str(e)
            except Exception as e:  # arayüz çökmesin; hata metni gösterilir
                self.error = f"{type(e).__name__}: {e}"
        return img

    def _no_face_s(self, now: float) -> float:
        if self.pipe is None or self.pipe.last_info is None or self.pipe.last_info.landmarks is not None:
            return 0.0
        if self.pipe.method == "Haar":
            return 0.0
        return now - self._face_seen_t if self._face_seen_t > -math.inf else now - self._t0

    def _decorate(self, img: np.ndarray, info, now: float) -> np.ndarray:
        """Demo için kare üstü geri bildirim: kalibrasyon, yüz yok, kırpma ve filtre işaretleri."""
        d = self.pipe.det
        if (
            info.landmarks is None
            and self.pipe.method == "EAR"
            and (d.calibrating or self._no_face_s(now) >= NO_FACE_WARN_S)
        ):
            if self._dark:
                return draw_banner(
                    img, "Ortam çok karanlık", "Işığı açın ya da yüzünüzü aydınlatın", color=FX["noface"]
                )
            return draw_banner(img, "Yüzünüzü kameraya getirin", "Kameraya önden bakın", color=FX["noface"])
        if d.calibrating:
            left = max(1, math.ceil(d.cfg.calib_seconds * (1 - d.calibrator.progress)))
            return draw_banner(img, f"Kameraya bakın, {left} sn", "Kalibrasyon: gözleriniz açık, normal bakın")
        if self.pipe.long_closure_active:
            return draw_banner(
                draw_border(img, FX["long"], 36), "UYANIK KALIN!", "Gözler uzun süredir kapalı", color=FX["long"]
            )
        if now - self._last_blink_t < BLINK_FLASH_S:
            return draw_border(img, FX["blink_glow"], 40)
        if now - self._last_suppressed_t < SUPPRESS_FLASH_S and self.pipe.suppressed:
            reason = REASON_TR.get(self.pipe.suppressed[-1][1], "ifade")
            return draw_banner(
                draw_border(img, FX["skip"], 24),
                "Sayılmadı",
                f"İfade filtresi: {reason}",
                color=FX["skip"],
                text_color=(90, 40, 20),
            )
        if now - self._last_short_t < SHORT_FLASH_S and d.sm is not None and d.sm.last_short:
            k = d.sm.last_short[1]
            return draw_banner(
                draw_border(img, FX["skip"], 18),
                "Sayılmadı",
                f"Göz {k} kare kapalı kaldı, N = {d.cfg.consec_frames}",
                color=FX["skip"],
                text_color=(90, 40, 20),
            )
        return img

    # -- durum okuma (Streamlit thread'i) ---------------------------------------------
    def snapshot(self) -> LiveSnapshot:
        with self.lock:
            if self.pipe is None:
                return LiveSnapshot(error=self.error)
            d = self.pipe.det
            info = self.pipe.last_info
            now = time.monotonic()
            return LiveSnapshot(
                running=True,
                face=info is not None and (info.landmarks is not None or self.pipe.method == "Haar"),
                calibrating=d.calibrating,
                calib_progress=d.calibrator.progress if d.calibrator else 1.0,
                threshold=d.threshold,
                state=d.state.value,
                blinks=d.blink_count,
                bpm=d.blinks_per_minute,
                last_duration=d.blinks[-1].duration if d.blinks else float("nan"),
                long_closure=self.pipe.long_closure_active,
                long_count=sum(b.long_closure for b in d.blinks),
                signal_name=self.pipe.signal_name,
                fps=self._fps,
                history=list(self.pipe.history),
                error=self.error,
                calib_remaining=(
                    d.cfg.calib_seconds * (1 - d.calibrator.progress) if d.calibrating and d.calibrator else 0.0
                ),
                since_blink=now - self._last_blink_t,
                expr_filter=self.pipe.expr is not None,
                suppressed=len(self.pipe.suppressed),
                since_suppressed=now - self._last_suppressed_t,
                suppressed_reason=(REASON_TR.get(self.pipe.suppressed[-1][1], "") if self.pipe.suppressed else ""),
                n=d.cfg.consec_frames,
                last_blink_frames=d.sm.last_blink_frames if d.sm else 0,
                short_rejected=d.sm.short_rejected if d.sm else 0,
                since_short=now - self._last_short_t,
                last_short_frames=d.sm.last_short[1] if d.sm and d.sm.last_short else 0,
                no_face_s=self._no_face_s(now),
                dark=self._dark,
                frame_age=now - self._last_t if self._last_t is not None else 0.0,
            )

    def release(self, source: object) -> None:
        """Akış bittiğinde çağrılır: sahibi bıraktıysa başka akış hemen devralabilir."""
        with self.lock:
            if source is self._owner:
                self._owner_t = -math.inf
                self._last_t = None  # "görüntü gelmiyor" uyarısı eski akış için çıkmasın

    def close(self) -> None:
        """Ölçümü ve yüklü modelleri kapatır."""
        with self.lock:
            if self.pipe is not None:
                self.pipe.close()
                self.pipe = None
            for proc in self._procs.values():
                proc.close()
            self._procs.clear()


def fmt(v: float, spec: str = ".1f", empty: str = "—") -> str:
    return empty if v is None or (isinstance(v, float) and math.isnan(v)) else format(v, spec)


def live_chart(snap: LiveSnapshot) -> alt.Chart | None:
    """Son ~10 sn sinyal grafiği + eşik çizgisi."""
    if not snap.history:
        return None
    h = pd.DataFrame(snap.history, columns=["t", "signal", "threshold"])
    h["t"] = h["t"] - h["t"].iloc[-1]  # şimdi = 0, geçmiş negatif
    ymax = 1.1 if snap.signal_name == "Haar" else 0.45
    base = alt.Chart(h).encode(x=alt.X("t:Q", title="zaman (s, şimdi = 0)", scale=alt.Scale(domain=[-10, 0])))
    line = base.mark_line(color=COLORS["signal"], strokeWidth=2).encode(
        y=alt.Y("signal:Q", title=snap.signal_name, scale=alt.Scale(domain=[0, ymax]))
    )
    layers = [line]
    if not math.isnan(snap.threshold):
        layers.append(
            alt.Chart(pd.DataFrame({"y": [snap.threshold]}))
            .mark_rule(color=COLORS["threshold"], strokeDash=[6, 4], strokeWidth=2)
            .encode(y="y:Q")
        )
    return alt.layer(*layers).properties(height=220)


def blink_counter_html(n: int, flash: bool, bpm: str) -> str:
    """Demo için büyük, uzaktan okunur kırpma sayacı (pembe kart).

    Normalde açık pembe zemin + koyu mürdüm rakam (projeksiyonda net); kırpma anında
    kısa süre fuşyaya döner ve parlar.
    """
    if flash:
        bg, fg = f"linear-gradient(135deg, {PINK}, {FUCHSIA})", "#FFFFFF"
        glow = f"0 0 0 5px rgba(236,111,160,.35), 0 0 32px {PINK}"
    else:
        bg, fg = "linear-gradient(135deg, #FFE6F0, #FFC9DD)", PLUM
        glow = "0 6px 18px rgba(214,69,127,.18)"
    return f"""
<div style="background:{bg};border-radius:26px;padding:14px 18px 10px;text-align:center;
            color:{fg};box-shadow:{glow};border:1.5px solid #F6C9DA;
            transition:all .15s;margin-bottom:.8rem">
  <div style="font-size:1.05rem;font-weight:700;letter-spacing:.14em;opacity:.9">♡ KIRPMA SAYISI ♡</div>
  <div style="font-size:6.5rem;font-weight:800;line-height:1.05;font-variant-numeric:tabular-nums">{n}</div>
  <div style="font-size:1.1rem;font-weight:600;opacity:.9">{bpm} kırpma / dk</div>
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
    elif snap.frame_age > STALE_FRAME_S:
        alert.error("📷 Kameradan görüntü gelmiyor (bağlantı koptu mu?). **Durdur**'a basıp kamerayı yeniden başlatın.")
    elif snap.long_closure:
        alert.error("⚠️ **YORGUNLUK UYARISI** — gözler uzun süredir kapalı!")
    elif not snap.face and snap.dark:
        alert.warning("🌙 **Ortam çok karanlık.** Işığı açın ya da yüzünüzü aydınlatın.")
    elif not snap.face:
        alert.warning("🙂 **Yüzünüzü kameraya getirin.** Kameraya önden bakın.")
    elif snap.calibrating:
        alert.info(
            f"👀 **Kameraya bakın, {max(1, math.ceil(snap.calib_remaining))} sn** — "
            "kalibrasyon: gözleriniz açık, normal bakın."
        )
    elif snap.since_suppressed < 1.5:
        alert.warning(f"😊 İfade filtresi: **{snap.suppressed_reason}** algılandı, kırpma sayılmadı.")
    elif snap.since_short < 1.5:
        alert.warning(
            f"Kısa kapanma: göz **{snap.last_short_frames} kare** kapalı kaldı, "
            f"**N = {snap.n}** olduğu için kırpma sayılmadı."
        )
    else:
        alert.success(f"Durum: **{'KAPALI' if snap.state == 'CLOSED' else 'AÇIK'}**")

    m = ph["metrics"].container()
    m.markdown(blink_counter_html(snap.blinks, snap.since_blink < 0.8, fmt(snap.bpm)), unsafe_allow_html=True)
    c3, c4 = m.columns(2)
    c3.metric(
        "Son kırpma süresi",
        f"{fmt(snap.last_duration * 1000, '.0f')} ms" if not math.isnan(snap.last_duration) else "—",
        help="Gözün kapalı kaldığı süre. Normal kırpma 100–400 ms.",
    )
    c4.metric("Uzun kapanma", snap.long_count, help="Uzun kapanma uyarısı süresini aşan kapanmalar.")
    c5, c6 = m.columns(2)
    c5.metric(
        f"Son kırpma (N = {snap.n})",
        f"{snap.last_blink_frames} kare" if snap.blinks else "—",
        help="Son sayılan kırpmada göz kaç kare art arda kapalı kaldı. Sayılması için en az N kare gerekir.",
    )
    c6.metric(
        "N'den kısa, sayılmadı",
        snap.short_rejected,
        help=(
            "Göz kapanıp N kareye ulaşmadan açıldığı için kırpma sayılmayan kısa kapanmalar "
            "(titreme ya da çok hızlı kırpma). N'yi büyütünce bu sayı artar."
        ),
    )
    calib = ("devam ediyor %" + f"{snap.calib_progress * 100:.0f}") if snap.calibrating else "tamam"
    extra = (
        f" · ifade filtresi: **açık** ({snap.suppressed} alarm sayılmadı)"
        if snap.expr_filter
        else " · ifade filtresi: kapalı"
    )
    m.caption(
        f"Kalibrasyon: **{calib}** · eşik: **{fmt(snap.threshold, '.3f')}** · "
        f"{snap.signal_name} · {snap.fps:.0f} fps{extra}"
    )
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
6. **Yedek yol:** kenar çubuğunda **Kamera kaynağı → Bilgisayar kamerası (yedek)** seçin. Uygulama
   kendi bilgisayarınızda çalışıyorsa kamerayı tarayıcı yerine doğrudan okur.
"""

OPENCV_HELP = """
**Bilgisayar kamerası açılamadı.** Olası nedenler:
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
            st.warning(
                "`streamlit-webrtc` kurulu değil; kenar çubuğundan **Bilgisayar kamerası (yedek)** "
                "seçeneğini kullanın ya da `pip install streamlit-webrtc` çalıştırın."
            )
            return

        # Oturum başına TEK motor: işleyici (Processor) kaç kez kurulursa kurulsun
        # hepsi aynı motoru kullanır; panel de aynı motoru okur.
        shared = st.session_state.setdefault("live_engine", LiveEngine())
        # Ayarlar kamera bileşeninden ÖNCE verilir: ilk kareler de güncel ayarla işlenir.
        if msg := shared.configure(s.cfg, s.method, s.mirror, s.expr_filter):
            st.toast(msg, icon="⚙️")

        class Processor(VideoProcessorBase):
            def __init__(self) -> None:
                self.engine = shared

            def recv(self, frame):
                import av

                img = self.engine.process(frame.to_ndarray(format="bgr24"), source=self)
                return av.VideoFrame.from_ndarray(img, format="bgr24")

            def on_ended(self) -> None:
                self.engine.release(self)

        with left:
            ctx = webrtc_streamer(
                key="blink-live",
                mode=WebRtcMode.SENDRECV,
                video_processor_factory=Processor,
                media_stream_constraints={"video": {"width": 640, "height": 480}, "audio": False},
                rtc_configuration=rtc_configuration(),
                async_processing=True,
                translations={
                    "start": "▶ Kamerayı başlat",
                    "stop": "■ Durdur",
                    "select_device": "Kamera seç",
                    "media_api_not_available": (
                        "Bu tarayıcı kameraya erişemiyor. Sayfayı http://localhost:8501 adresinden "
                        "açın (başka bir IP adresinden açılınca kamera çalışmaz) ya da Chrome / Edge / "
                        "Safari'nin güncel sürümünü kullanın."
                    ),
                    "device_ask_permission": "Tarayıcı kamera izni istiyor: açılan pencerede “İzin ver”e tıklayın.",
                    "device_not_available": (
                        "Kamera bulunamadı. Kamera takılı mı? Başka bir uygulama (Zoom, Teams) "
                        "kullanıyorsa kapatıp tekrar deneyin."
                    ),
                    "device_access_denied": (
                        "Kamera izni reddedildi. Adres çubuğundaki kamera / kilit simgesinden "
                        "“İzin ver”i seçip sayfayı yenileyin. Ayrıntılar aşağıda."
                    ),
                },
            )
            st.caption(
                "**Kamerayı başlat**'a basın; tarayıcı kamera izni isteyecek. "
                "İlk 3 saniye kalibrasyon: kameraya normal bakın."
            )
            with st.expander("📷 Kamera açılmıyor mu?"):
                st.markdown(CAMERA_HELP)
        engine = shared if ctx.video_processor is not None else None
        if engine is None:
            render_live_panel(LiveSnapshot(), ph)
            if ctx.state.signalling:
                # Bağlantı kurulunca Streamlit betiği yeniden çalıştırır; bekleme döngüsündeki
                # her st çağrısında bu kontrol edildiği için döngü hemen kesilir. Kurulamazsa
                # ~10 sn sonra yardım gösterilir.
                for i in range(40):
                    ph["alert"].info(
                        f"Kameraya bağlanılıyor… Tarayıcı izin isterse **İzin ver**'e tıklayın. {'.' * (i % 4)}"
                    )
                    time.sleep(0.25)
                ph["alert"].error(
                    "Kamera bağlantısı kurulamadı. Tarayıcının kamera iznini kontrol "
                    "edin ve aşağıdaki **Kamera açılmıyor mu?** adımlarını deneyin. "
                    "Olmazsa kenar çubuğundan **Bilgisayar kamerası (yedek)** seçin."
                )
            else:
                ph["alert"].info(
                    "Kamera kapalı. Soldaki **▶ Kamerayı başlat** butonuna basın. "
                    "Basınca kırmızı bir hata çıkarsa soldaki **📷 Kamera açılmıyor mu?** "
                    "bölümünde Türkçe açıklaması ve çözümü var."
                )
            return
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
                ph["alert"].error(
                    "Kameradan görüntü gelmiyor. Kamera başka bir uygulamada açık "
                    "olabilir ya da izin verilmemiş olabilir. **Durdur**'a basıp "
                    "aşağıdaki adımları deneyin."
                )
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
    if msg := engine.configure(s.cfg, s.method, s.mirror, s.expr_filter):
        st.toast(msg, icon="⚙️")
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


def clean_old_files(folder: Path, max_age_s: float = 24 * 3600) -> None:
    """Yüklenen ve işaretlenen geçici videolardan 1 günden eski olanları siler (disk dolmasın)."""
    now = time.time()
    for f in folder.glob("*"):
        try:
            if f.is_file() and now - f.stat().st_mtime > max_age_s:
                f.unlink()
        except OSError:
            pass  # başka bir oturum kullanıyor olabilir


def sample_videos() -> pd.DataFrame | None:
    idx = DATA_DIR / "labels" / "index.csv"
    if not idx.exists():
        return None
    df = pd.read_csv(idx)
    df = df[[(ROOT / p).exists() for p in df.video_path]]
    return df if len(df) else None


def signal_chart(res: VideoAnalysis, labels: pd.DataFrame | None) -> alt.Chart:
    """EAR-zaman grafiği: tespitler (pembe) ve etiketler (şeftali) işaretli, yakınlaştırılabilir."""
    f = res.frames[["time", "signal"]].copy()
    name = "EAR" if res.method == "EAR" else "Haar skoru"
    if res.method == "Haar":
        ymax = 1.1
    else:
        ymax = max(0.45, float(np.nanmax(f.signal)) * 1.05) if f.signal.notna().any() else 0.45
    zoom = alt.selection_interval(bind="scales", encodings=["x"])
    layers = []
    if labels is not None and len(labels):
        lab = pd.DataFrame({"start": labels.start_frame / res.fps, "end": (labels.end_frame + 1) / res.fps})
        layers.append(
            alt.Chart(lab)
            .mark_rect(color=COLORS["label"], opacity=0.5)
            .encode(x="start:Q", x2="end:Q", tooltip=[alt.Tooltip("start:Q", title="etiket başı (s)", format=".2f")])
        )
    if len(res.blinks):
        b = res.blinks.assign(end=res.blinks.end_time + 1 / res.fps)
        layers.append(
            alt.Chart(b)
            .mark_rect(color=COLORS["pred"], opacity=0.8)
            .encode(
                x="start_time:Q",
                x2="end:Q",
                y=alt.datum(0),
                y2=alt.datum(ymax * 0.05),
                tooltip=[
                    "blink_id",
                    alt.Tooltip("start_time:Q", format=".2f"),
                    alt.Tooltip("duration:Q", title="süre (s)", format=".3f"),
                ],
            )
        )
    layers.append(
        alt.Chart(f)
        .mark_line(color=COLORS["signal"], strokeWidth=1)
        .encode(
            x=alt.X("time:Q", title="zaman (s) — fare tekerleği ile yakınlaştır, sürükle"),
            y=alt.Y("signal:Q", title=name, scale=alt.Scale(domain=[0, ymax])),
        )
        .add_params(zoom)
    )
    if not math.isnan(res.threshold):
        layers.append(
            alt.Chart(pd.DataFrame({"y": [res.threshold]}))
            .mark_rule(color=COLORS["threshold"], strokeDash=[6, 4])
            .encode(y="y:Q")
        )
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
    clean_old_files(tmp_dir)

    if src == "Video yükle":
        up = c1.file_uploader("Video (mp4, avi, mov, mkv, webm)", type=["mp4", "avi", "mov", "mkv", "webm"])
        lab_up = c2.file_uploader("İsteğe bağlı: etiket CSV'si (blink_id, start_frame, end_frame)", type=["csv"])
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
            except LabelError as e:
                c2.error(f"Etiket dosyası kullanılamadı: {str(e).rstrip('.')}. Analiz etiketsiz yapılacak.")
    else:
        n_blinks = samples.set_index("video_id").n_blinks
        vid = c1.selectbox("Video", samples.video_id, format_func=lambda v: f"{v} ({int(n_blinks[v])} etiketli kırpma)")
        row = samples.set_index("video_id").loc[vid]
        video_path, name = ROOT / row.video_path, vid
        labels = pd.read_csv(ROOT / row.label_path)
        # Etiketleme her videoda kare 0'dan başlamıyor; etiketsiz bölge değerlendirilmez.
        valid_range = (int(row.annot_start), int(row.annot_end))
        c2.info(
            f"Etiketler otomatik yüklendi ({len(labels)} kırpma, etiketli kareler "
            f"{valid_range[0]}–{valid_range[1]}). Uzun video: işlem birkaç dakika sürebilir."
        )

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
            bar.progress(
                min(done / max(total, 1), 1.0),
                text=f"İşleniyor… {done}/{total} kare · {done / max(el, 1e-6):.0f} kare/s · kalan ~{eta:.0f} s",
            )

        try:
            res = analyze_video(video_path, s.cfg, s.method, out_video if make_video else None, progress)
        except OSError:
            bar.empty()
            st.error(
                f"**{name}** açılamadı: dosya bozuk ya da desteklenmeyen bir biçimde olabilir. "
                "Başka bir video deneyin (mp4 / H.264 önerilir)."
            )
            return
        except Exception as e:  # beklenmeyen hata: uygulama çökmesin, kısa bilgi verilsin
            bar.empty()
            st.error(f"Video işlenemedi ({type(e).__name__}: {e}).")
            return
        bar.empty()
        st.session_state["video_result"] = (key, res, out_video if make_video else None, name)

    stored = st.session_state.get("video_result")
    if not stored or stored[0] != key:
        st.caption("Ayarlar kenar çubuğundan değiştirilebilir. **Analiz et** ile başlatın.")
        return
    _, res, out_video, name = stored
    show_video_result(res, out_video, name, labels, valid_range)


def show_video_result(
    res: VideoAnalysis,
    out_video: Path | None,
    name: str,
    labels: pd.DataFrame | None,
    valid_range: tuple[int, int] | None,
) -> None:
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
        for c, (k, v) in zip(
            mc,
            [
                ("Precision", f"{m.precision:.3f}"),
                ("Recall", f"{m.recall:.3f}"),
                ("F1", f"{m.f1:.3f}"),
                ("TP", m.tp),
                ("FP", m.fp),
                ("FN", m.fn),
            ],
        ):
            c.metric(k, v)

    st.markdown("##### EAR – zaman")
    st.altair_chart(signal_chart(res, labels), width="stretch")
    st.caption(
        "Mürdüm: sinyal · mercan kesikli: eşik · pembe: tespit edilen kırpma"
        + (" · şeftali: etiketli kırpma" if labels is not None else "")
    )

    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("##### Tespit edilen kırpmalar")
        st.dataframe(res.blinks.round(3), width="stretch", height=300, hide_index=True)
        d1, d2, d3 = st.columns(3)
        d1.download_button("⬇️ blinks.csv", res.blinks.round(4).to_csv(index=False), "blinks.csv", "text/csv")
        d2.download_button(
            "⬇️ frame_ear.csv", res.frames.to_csv(index=False, float_format="%.5f"), "frame_ear.csv", "text/csv"
        )
        if out_video is not None and Path(out_video).exists():
            d3.download_button("⬇️ işaretli video", Path(out_video).read_bytes(), "annotated.mp4", "video/mp4")
    with c2:
        if out_video is not None and Path(out_video).exists():
            st.markdown("##### İşaretli çıktı video")
            st.video(str(out_video))


# =============================================================================
# Ana sayfa
# =============================================================================


def main() -> None:
    st.markdown(THEME_CSS, unsafe_allow_html=True)
    s = sidebar()
    st.title("👀 Otomatik Göz Kırpma Tespiti")
    st.caption("Kameranızı açın, göz kırpmalarınız otomatik sayılsın.")
    tabs = st.tabs(["📷 Canlı Kamera", "🎞️ Video Analizi"])
    # NOT: Canlı sekme bir döngüde bekleyebildiği için en sona çizilir; video
    # sekmesinin içeriği o döngüden önce hazır olur.
    with tabs[1]:
        tab_video(s)
    with tabs[0]:
        tab_live(s)


if __name__ == "__main__":
    main()
