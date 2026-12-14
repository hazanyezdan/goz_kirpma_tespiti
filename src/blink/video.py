"""Video/webcam işleme hattı ve görselleştirme (webcam, video ve değerlendirme ortak kullanır).

Hat: kare -> FaceLandmarker -> 478 nokta -> EAR (iki göz ort.) -> BlinkDetector
İsteğe bağlı olarak aynı karede Haar baseline skoru da hesaplanır.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from .baseline_haar import HaarEyeDetector
from .config import LEFT_EYE_IDX, RIGHT_EYE_IDX, LandmarkerConfig
from .detector import BlinkDetector, EyeState
from .ear import ear_both_eyes
from .landmarks import FaceLandmarkDetector

# Çizim renkleri (BGR). Not: cv2.putText Türkçe karakter (ş, ı, ğ) çizemediği için
# ekran yazıları ASCII yazılmıştır.
GREEN, RED, YELLOW, WHITE, ORANGE = (0, 200, 0), (0, 0, 255), (0, 220, 255), (255, 255, 255), (0, 140, 255)


@dataclass
class FrameInfo:
    """Bir karenin işlenmiş bilgisi."""

    frame_idx: int
    time: float
    landmarks: np.ndarray | None
    ear_left: float
    ear_right: float
    ear: float
    haar_score: float | None = None
    haar_face: tuple | None = None
    haar_eyes: list | None = None
    blendshapes: dict | None = None  # yalnızca LandmarkerConfig.output_blendshapes açıksa


def _short_windows_path(path: str) -> str:
    """Windows'ta yolun kısa (8.3, yalnızca ASCII) adını döndürür; olmazsa yolu aynen döndürür."""
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, len(buf))  # type: ignore[attr-defined]
        if 0 < n < len(buf) and buf.value.isascii():
            return buf.value
    except Exception:  # ctypes/kısa ad yoksa (ör. kısa adlar kapalı bir disk) asıl yol denenir
        pass
    return path


def open_video(path: str | Path) -> cv2.VideoCapture:
    """Videoyu açar. NEDEN ayrı fonksiyon: Windows'ta OpenCV, Türkçe karakterli yolları
    ("Masaüstü", "Ömer") bazı sürümlerde açamıyor; o durumda yolun ASCII kısa adı denenir.

    Raises:
        FileNotFoundError: Dosya yok, bozuk ya da desteklenmeyen biçimde.
    """
    p = str(path)
    if not Path(p).exists():
        raise FileNotFoundError(f"Video bulunamadı: {Path(p).name}")
    cap = cv2.VideoCapture(p)
    if not cap.isOpened() and os.name == "nt" and not p.isascii():
        cap = cv2.VideoCapture(_short_windows_path(p))
    if not cap.isOpened():
        raise FileNotFoundError(
            f"Video açılamadı: {Path(p).name} (dosya bozuk ya da desteklenmeyen bir biçimde olabilir)."
        )
    return cap


def video_info(path: str | Path) -> tuple[float, int]:
    """(fps, toplam kare) döndürür. fps okunamazsa 30 varsayılır."""
    cap = open_video(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.release()
    # Bazı dosyalarda fps 0 ya da NaN/çok büyük döner; makul aralık dışındaysa 30 kabul edilir.
    if not fps or math.isnan(fps) or not 1.0 <= fps <= 240.0:
        fps = 30.0
    return float(fps), max(total, 0)


def imwrite(path: str | Path, img: np.ndarray) -> None:
    """Resmi diske yazar. cv2.imwrite Windows'ta Türkçe karakterli yola sessizce yazamıyor;
    bu yüzden resim bellekte kodlanıp Python ile yazılır."""
    ok, buf = cv2.imencode(Path(path).suffix or ".png", img)
    if not ok:
        raise ValueError(f"Resim kodlanamadı: {path}")
    Path(path).write_bytes(buf.tobytes())


def iter_video(path: str | Path) -> Iterator[tuple[int, float, np.ndarray]]:
    """Videodan (kare_no, zaman_s, kare) üretir. Zaman = kare_no / fps.

    NEDEN kare_no/fps: kodlanmış videolarda CAP_PROP_POS_MSEC bazen 0 veya
    düzensiz döner; etiketler de kare numarasına göre olduğu için kare tabanlı
    zaman en tutarlı seçimdir.
    """
    fps, _ = video_info(path)
    cap = open_video(path)
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield idx, idx / fps, frame
            idx += 1
    finally:
        cap.release()


def video_fps(path: str | Path) -> float:
    """Videonun fps değeri (okunamazsa 30)."""
    return video_info(path)[0]


class FrameProcessor:
    """Tek bir kare için landmark + EAR (+ isteğe bağlı Haar) hesaplar."""

    def __init__(self, lm_cfg: LandmarkerConfig | None = None, with_haar: bool = False) -> None:
        self.lm_cfg = lm_cfg or LandmarkerConfig()
        self.landmarker = FaceLandmarkDetector(self.lm_cfg)
        self.haar = HaarEyeDetector() if with_haar else None

    def process(self, frame: np.ndarray, frame_idx: int, t: float) -> FrameInfo:
        lm = self.landmarker.detect(frame, int(round(t * 1000)))
        if lm is None:
            # Yüz yok: EAR tanımsız. 0 yazmak "göz kapalı" anlamına gelir ve
            # sahte kırpma üretir; bu yüzden NaN kullanıyoruz.
            el = er = e = float("nan")
        else:
            el, er, e = ear_both_eyes(lm)
        info = FrameInfo(frame_idx, t, lm, el, er, e, blendshapes=self.landmarker.last_blendshapes)
        if self.haar is not None:
            info.haar_score, info.haar_face, info.haar_eyes = self.haar.detect(frame)
        return info

    def close(self) -> None:
        self.landmarker.close()


def extract_signals(
    video_path: str | Path, with_haar: bool = True, lm_cfg: LandmarkerConfig | None = None
) -> pd.DataFrame:
    """Videonun tüm kareleri için EAR (ve Haar skoru) tablosunu çıkarır.

    Değerlendirmede bu tablo önbelleğe alınır: pahalı kısım (landmark) bir kez
    yapılır, eşik/N taraması bu tablo üzerinde hızlıca tekrarlanır.
    """
    proc = FrameProcessor(lm_cfg, with_haar=with_haar)
    rows = []
    try:
        for idx, t, frame in iter_video(video_path):
            fi = proc.process(frame, idx, t)
            rows.append(
                {
                    "frame": idx,
                    "time": t,
                    "face_found": fi.landmarks is not None,
                    "ear_left": fi.ear_left,
                    "ear_right": fi.ear_right,
                    "ear": fi.ear,
                    "haar_score": np.nan if fi.haar_score is None else fi.haar_score,
                }
            )
    finally:
        proc.close()
    return pd.DataFrame(rows)


class H264Writer:
    """İşaretli videoyu H.264 (mp4) olarak yazar.

    NEDEN: OpenCV'nin pip paketindeki 'mp4v' kodeği tarayıcılarda oynatılamaz;
    Streamlit'te video göstermek için H.264 gerekir. PyAV (ffmpeg) libx264 içerir.
    PyAV yoksa OpenCV 'mp4v' ile yazılır (dosya yine indirilebilir).
    """

    def __init__(self, path: str | Path, fps: float) -> None:
        self.path = str(path)
        self.fps = fps
        self._container = self._stream = self._cv_writer = None

    def _open(self, w: int, h: int) -> None:
        try:
            import av

            self._container = av.open(self.path, mode="w")
            self._stream = self._container.add_stream("libx264", rate=round(self.fps))
            cc = self._stream.codec_context
            # yuv420p çift sayı boyut ister; tarayıcı uyumluluğu için şart.
            cc.width, cc.height, cc.pix_fmt = w - w % 2, h - h % 2, "yuv420p"
            cc.options = {"crf": "23", "preset": "veryfast"}
        except Exception:  # PyAV yok ya da libx264 yok -> OpenCV ile devam
            self._container = self._stream = None
            self._cv_writer = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (w, h))

    def write(self, frame_bgr: np.ndarray) -> None:
        if self._container is None and self._cv_writer is None:
            self._open(frame_bgr.shape[1], frame_bgr.shape[0])
        if self._cv_writer is not None:
            self._cv_writer.write(frame_bgr)
            return
        import av

        cc = self._stream.codec_context
        frame = av.VideoFrame.from_ndarray(frame_bgr[: cc.height, : cc.width], format="bgr24")
        for packet in self._stream.encode(frame):
            self._container.mux(packet)

    def close(self) -> None:
        if self._cv_writer is not None:
            self._cv_writer.release()
        elif self._container is not None:
            for packet in self._stream.encode():  # kodlayıcı tamponunu boşalt
                self._container.mux(packet)
            self._container.close()


# --- Çizim -------------------------------------------------------------------


def draw_overlay(
    frame: np.ndarray,
    info: FrameInfo,
    det: BlinkDetector,
    show_haar: bool = False,
    signal: float | None = None,
    signal_name: str = "EAR",
) -> np.ndarray:
    """Göz noktalarını, sinyali (EAR ya da Haar skoru), durumu ve sayaçları çizer.

    `signal` verilmezse EAR gösterilir; Haar yönteminde Haar skoru verilir.
    """
    out = frame
    if info.landmarks is not None:
        color = RED if det.state == EyeState.CLOSED else GREEN
        for idx_set in (LEFT_EYE_IDX, RIGHT_EYE_IDX):
            pts = info.landmarks[list(idx_set)].astype(int)
            # p1-p2-p3-p4-p5-p6 sırası göz çevresini dolaşır -> kapalı çokgen.
            cv2.polylines(out, [pts.reshape(-1, 1, 2)], True, color, 1, cv2.LINE_AA)
            for p in pts:
                cv2.circle(out, tuple(p), 2, YELLOW, -1, cv2.LINE_AA)
    if show_haar and info.haar_face is not None:
        x, y, w, h = info.haar_face
        cv2.rectangle(out, (x, y), (x + w, y + h), ORANGE, 1)
        for ex, ey, ew, eh in info.haar_eyes or []:
            cv2.rectangle(out, (ex, ey), (ex + ew, ey + eh), ORANGE, 1)

    # Yazıların arkasına yarı saydam koyu panel: her arka planda okunur.
    # (Siyah kontur + renkli yazı yöntemi OpenCV 5'te kaymaya yol açıyor; çünkü
    # yeni font motorunda kalınlık harf genişliğini de değiştiriyor.)
    panel = out[0:160, 0:390]
    panel[:] = (panel * 0.45).astype(out.dtype)

    def put(text: str, row: int, color=WHITE) -> None:
        cv2.putText(out, text, (10, 25 + 25 * row), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 1, cv2.LINE_AA)

    val = info.ear if signal is None else signal
    val_txt = "yuz yok" if val is None or math.isnan(val) else f"{val:.3f}"
    put(f"{signal_name}: {val_txt}", 0)
    if det.calibrating:
        prog = det.calibrator.progress if det.calibrator else 0.0
        put(f"Kalibrasyon... %{prog * 100:.0f} (gozler acik, normal bakin)", 1, YELLOW)
    else:
        put(f"Esik: {det.threshold:.3f}  Durum: {det.state.value}", 1, RED if det.state == EyeState.CLOSED else WHITE)
    put(f"Kirpma: {det.blink_count}", 2, GREEN)
    bpm = det.blinks_per_minute
    put(f"Kirpma/dk: {'-' if math.isnan(bpm) else f'{bpm:.1f}'}", 3)
    if det.blinks:
        put(f"Son kirpma suresi: {det.blinks[-1].duration * 1000:.0f} ms", 4)
    if det.long_closure_active:
        h, w = out.shape[:2]
        cv2.rectangle(out, (0, 0), (w - 1, h - 1), RED, 6)
        put("UYARI: UZUN KAPANMA!", 5, RED)
    return out
