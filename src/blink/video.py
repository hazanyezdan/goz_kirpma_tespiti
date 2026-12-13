"""Video/webcam işleme hattı ve görselleştirme (webcam, video ve değerlendirme ortak kullanır).

Hat: kare -> FaceLandmarker -> 478 nokta -> EAR (iki göz ort.) -> BlinkDetector
İsteğe bağlı olarak aynı karede Haar baseline skoru da hesaplanır.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from .baseline_haar import HaarEyeDetector
from .config import LEFT_EYE_IDX, RIGHT_EYE_IDX, DetectorConfig, LandmarkerConfig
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


def iter_video(path: str | Path) -> Iterator[tuple[int, float, np.ndarray]]:
    """Videodan (kare_no, zaman_s, kare) üretir. Zaman = kare_no / fps.

    NEDEN kare_no/fps: kodlanmış videolarda CAP_PROP_POS_MSEC bazen 0 veya
    düzensiz döner; etiketler de kare numarasına göre olduğu için kare tabanlı
    zaman en tutarlı seçimdir.
    """
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Video açılamadı: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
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
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.release()
    return fps


class FrameProcessor:
    """Tek bir kare için landmark + EAR (+ isteğe bağlı Haar) hesaplar."""

    def __init__(self, lm_cfg: LandmarkerConfig | None = None, with_haar: bool = False) -> None:
        self.landmarker = FaceLandmarkDetector(lm_cfg)
        self.haar = HaarEyeDetector() if with_haar else None

    def process(self, frame: np.ndarray, frame_idx: int, t: float) -> FrameInfo:
        lm = self.landmarker.detect(frame, int(round(t * 1000)))
        if lm is None:
            # Yüz yok: EAR tanımsız. 0 yazmak "göz kapalı" anlamına gelir ve
            # sahte kırpma üretir; bu yüzden NaN kullanıyoruz.
            el = er = e = float("nan")
        else:
            el, er, e = ear_both_eyes(lm)
        info = FrameInfo(frame_idx, t, lm, el, er, e)
        if self.haar is not None:
            info.haar_score, info.haar_face, info.haar_eyes = self.haar.detect(frame)
        return info

    def close(self) -> None:
        self.landmarker.close()


def extract_signals(video_path: str | Path, with_haar: bool = True,
                    lm_cfg: LandmarkerConfig | None = None) -> pd.DataFrame:
    """Videonun tüm kareleri için EAR (ve Haar skoru) tablosunu çıkarır.

    Değerlendirmede bu tablo önbelleğe alınır: pahalı kısım (landmark) bir kez
    yapılır, eşik/N taraması bu tablo üzerinde hızlıca tekrarlanır.
    """
    proc = FrameProcessor(lm_cfg, with_haar=with_haar)
    rows = []
    try:
        for idx, t, frame in iter_video(video_path):
            fi = proc.process(frame, idx, t)
            rows.append({
                "frame": idx, "time": t, "face_found": fi.landmarks is not None,
                "ear_left": fi.ear_left, "ear_right": fi.ear_right, "ear": fi.ear,
                "haar_score": np.nan if fi.haar_score is None else fi.haar_score,
            })
    finally:
        proc.close()
    return pd.DataFrame(rows)


# --- Çizim -------------------------------------------------------------------

def draw_overlay(frame: np.ndarray, info: FrameInfo, det: BlinkDetector,
                 show_haar: bool = False) -> np.ndarray:
    """Göz noktalarını, EAR'ı, durumu ve sayaçları kare üzerine çizer."""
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

    ear_txt = "yuz yok" if math.isnan(info.ear) else f"{info.ear:.3f}"
    put(f"EAR: {ear_txt}", 0)
    if det.calibrating:
        prog = det.calibrator.progress if det.calibrator else 0.0
        put(f"Kalibrasyon... %{prog * 100:.0f} (gozler acik, normal bakin)", 1, YELLOW)
    else:
        put(f"Esik: {det.threshold:.3f}  Durum: {det.state.value}", 1,
            RED if det.state == EyeState.CLOSED else WHITE)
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
