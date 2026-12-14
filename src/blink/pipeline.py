"""Uygulama katmanı: kare -> sinyal -> dedektör hattı ve tam video analizi.

Komut satırı scriptleri (run_video.py) ve Streamlit arayüzü (app.py) aynı kodu
kullanır; algılama mantığı tek yerde kalır.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline_haar import HAAR_THRESHOLD
from .config import DetectorConfig, LandmarkerConfig
from .detector import Blink, BlinkDetector, EyeState
from .expression import ExpressionFilter, expression_scores
from .video import FrameInfo, FrameProcessor, H264Writer, draw_overlay, iter_video, video_info

METHODS = ("EAR", "Haar")


def detector_config_for(method: str, cfg: DetectorConfig) -> DetectorConfig:
    """Yönteme göre dedektör ayarı.

    Haar sinyali ikili (0/0.5/1 göz) olduğu için kalibrasyon anlamsızdır;
    sabit eşik 0.25 (= "hiç göz yok") kullanılır. N ve süre ayarları ortaktır.
    """
    if method == "Haar":
        return replace(cfg, threshold_mode="fixed", fixed_threshold=HAAR_THRESHOLD)
    if method != "EAR":
        raise ValueError(f"Bilinmeyen yöntem: {method}")
    return cfg


class BlinkPipeline:
    """Bir kare akışını (webcam ya da video) uçtan uca işler.

    Son `history_s` saniyenin sinyal geçmişini de tutar (canlı grafik için).
    """

    def __init__(
        self,
        cfg: DetectorConfig | None = None,
        method: str = "EAR",
        lm_cfg: LandmarkerConfig | None = None,
        history_s: float = 10.0,
        expression_filter: bool = False,
        processor: FrameProcessor | None = None,
    ) -> None:
        """
        Args:
            processor: Hazır bir FrameProcessor (MediaPipe modeli yüklü). Verilirse yeniden
                kullanılır ve `close()` onu kapatmaz; canlı kamerada ayar değişince modelin
                yeniden kurulmaması için. Verilmezse yenisi kurulur.
        """
        self.method = method
        self.base_cfg = cfg or DetectorConfig()
        # İfade filtresi (gülümseme / aşağı bakma) yalnızca EAR yönteminde anlamlı:
        # karar için normalize EAR gerekir. Açıksa MediaPipe'tan ifade skorları da istenir.
        # "Uzun olay" sınırı uzun kapanma uyarısıyla aynı: ifadeyi tutarken uyarı da çıkmasın.
        self.expr = (
            ExpressionFilter(held_s=self.base_cfg.long_closure_s) if (expression_filter and method == "EAR") else None
        )
        if self.expr is not None:
            lm_cfg = replace(lm_cfg or LandmarkerConfig(), output_blendshapes=True)
        self.suppressed: list[tuple[float, str]] = []  # (zaman, neden) — sayılmayan alarmlar
        # MediaPipe her iki yöntemde de çalışır: Haar modunda da göz noktaları
        # ekranda görünsün diye. Haar yalnızca seçilince çalıştırılır (yavaş).
        self._owns_proc = processor is None
        self.proc = processor or FrameProcessor(lm_cfg, with_haar=(method == "Haar"))
        self.det = BlinkDetector(detector_config_for(method, self.base_cfg))
        self.history_s = history_s
        self.history: deque[tuple[float, float, float]] = deque()  # (t, sinyal, eşik)
        self.last_info: FrameInfo | None = None

    @property
    def signal_name(self) -> str:
        return "EAR" if self.method == "EAR" else "Haar"

    def signal_of(self, info: FrameInfo) -> float | None:
        """Seçili yöntemin kare sinyali; yüz yoksa None."""
        val = info.ear if self.method == "EAR" else info.haar_score
        return None if val is None or math.isnan(val) else float(val)

    def step(self, frame: np.ndarray, frame_idx: int, t: float) -> tuple[FrameInfo, list[Blink]]:
        """Bir kareyi işler; kare bilgisini ve bu adımda tamamlanan kırpmaları döndürür."""
        info = self.proc.process(frame, frame_idx, t)
        sig = self.signal_of(info)
        was_calibrating = self.det.calibrating
        blinks = self.det.update(sig, frame_idx, t)
        if self.expr is not None and not was_calibrating:
            blinks = self._apply_expression_filter(info, sig, blinks, t)
        self.history.append((t, np.nan if sig is None else sig, self.det.threshold))
        while self.history and self.history[0][0] < t - self.history_s:
            self.history.popleft()
        self.last_info = info
        return info, blinks

    def _open_ear(self) -> float:
        """Açık göz EAR'ı: kalibrasyondan; sabit eşik modunda son 10 sn'nin üst yüzdeliği."""
        if not math.isnan(self.det.open_ear):
            return self.det.open_ear
        vals = np.array([v for _, v, _ in self.history], dtype=float)
        vals = vals[~np.isnan(vals)]
        return float(np.percentile(vals, 80)) if len(vals) else float("nan")

    def _apply_expression_filter(
        self, info: FrameInfo, sig: float | None, blinks: list[Blink], t: float
    ) -> list[Blink]:
        """Göz kapalı göründüğü sürece ifade skorlarını toplar; ifade kaynaklı kırpmayı geri alır.

        Not: kalibrasyon sırasında tamponlanıp sonradan sayılan kırpmalara uygulanmaz
        (o karelerin ifade skorları tutulmuyor); bu yalnızca ilk birkaç saniyeyi etkiler.
        """
        assert self.expr is not None
        smile, down = expression_scores(info.blendshapes)
        in_episode = self.det.state != EyeState.OPEN or bool(blinks)
        norm = None
        if in_episode:
            open_ear = self._open_ear()
            norm = sig / open_ear if sig is not None and open_ear > 0 else None
        self.expr.update(smile, down, norm, in_episode, t)
        kept = []
        for b in blinks:
            reason = self.expr.verdict()
            if reason is None:
                kept.append(b)
            else:
                self.det.discard(b)
                self.suppressed.append((t, reason))
        if self.det.state == EyeState.OPEN:
            self.expr.end_episode()
        return kept

    @property
    def long_closure_active(self) -> bool:
        """Uzun kapanma uyarısı; ifade filtresi açıksa gülümseme / aşağı bakmada verilmez."""
        if not self.det.long_closure_active:
            return False
        return self.expr is None or self.expr.verdict() is None

    def draw(self, frame: np.ndarray, info: FrameInfo) -> np.ndarray:
        return draw_overlay(
            frame,
            info,
            self.det,
            show_haar=(self.method == "Haar"),
            signal=self.signal_of(info),
            signal_name=self.signal_name,
        )

    def retune(self, cfg: DetectorConfig, expression_filter: bool, processor: FrameProcessor | None = None) -> bool:
        """Ayarları çalışırken değiştirir: sayaç korunur, model yeniden yüklenmez.

        Yöntem (EAR/Haar) bu yolla değiştirilemez; o durumda yeni BlinkPipeline kurulur.

        Returns:
            Yeniden kalibrasyon başladıysa True (eşik modu "kalibrasyon"a geçtiyse).
        """
        self.base_cfg = cfg
        recalibrate = self.det.retune(detector_config_for(self.method, cfg))
        want_expr = expression_filter and self.method == "EAR"
        if want_expr and self.expr is None:
            self.expr = ExpressionFilter(held_s=cfg.long_closure_s)
        elif not want_expr:
            self.expr = None
        if self.expr is not None:
            self.expr.held_s = cfg.long_closure_s
        if processor is None and want_expr and not self.proc.lm_cfg.output_blendshapes:
            # Filtre ifade skorlarına ihtiyaç duyar: skor üreten bir model kurulur.
            processor = FrameProcessor(
                replace(self.proc.lm_cfg, output_blendshapes=True), with_haar=self.proc.haar is not None
            )
            if self._owns_proc:
                self.proc.close()
            self.proc, self._owns_proc = processor, True
        elif processor is not None and processor is not self.proc:
            if self._owns_proc:
                self.proc.close()
            self.proc, self._owns_proc = processor, False
        return recalibrate

    def close(self) -> None:
        """Kendi kurduğu modeli kapatır (dışarıdan verilen işlemciyi kapatmaz)."""
        if self._owns_proc:
            self.proc.close()


@dataclass
class VideoAnalysis:
    """Tam video analizinin sonucu."""

    blinks: pd.DataFrame  # blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure
    frames: pd.DataFrame  # frame, time, face_found, ear_left, ear_right, ear, signal, threshold, state
    fps: float
    threshold: float
    open_ear: float
    method: str

    def summary(self) -> dict:
        dur_s = len(self.frames) / self.fps if self.fps else 0.0
        b = self.blinks
        return {
            "kare": len(self.frames),
            "süre_s": dur_s,
            "yüz_bulunan_%": 100 * self.frames.face_found.mean() if len(self.frames) else 0.0,
            "eşik": self.threshold,
            "açık_göz_EAR": self.open_ear,
            "kırpma": len(b),
            "kırpma_dk": len(b) / (dur_s / 60) if dur_s > 0 else float("nan"),
            "ort_süre_ms": 1000 * b.duration.mean() if len(b) else float("nan"),
            "uzun_kapanma": int(b.long_closure.sum()) if len(b) else 0,
        }


BLINK_COLUMNS = ["blink_id", "start_frame", "end_frame", "start_time", "end_time", "duration", "long_closure"]


def analyze_video(
    video: str | Path,
    cfg: DetectorConfig | None = None,
    method: str = "EAR",
    out_video: str | Path | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> VideoAnalysis:
    """Bir videoyu baştan sona işler.

    Args:
        video: Girdi video yolu.
        cfg: Dedektör ayarları.
        method: "EAR" ya da "Haar".
        out_video: Verilirse işaretli çıktı video (H.264 mp4) yazılır.
        progress: progress(işlenen_kare, toplam_kare) çağrılır (ilerleme çubuğu için).
    """
    fps, total = video_info(video)

    pipe = BlinkPipeline(cfg, method)
    writer = H264Writer(out_video, fps) if out_video else None
    rows = []
    try:
        for idx, t, frame in iter_video(video):
            info, _ = pipe.step(frame, idx, t)
            sig = pipe.signal_of(info)
            rows.append(
                {
                    "frame": idx,
                    "time": t,
                    "face_found": info.landmarks is not None,
                    "ear_left": info.ear_left,
                    "ear_right": info.ear_right,
                    "ear": info.ear,
                    "signal": np.nan if sig is None else sig,
                    "state": pipe.det.state.value,
                }
            )
            if writer is not None:
                writer.write(pipe.draw(frame, info))
            if progress is not None and (idx % 10 == 0):
                progress(idx + 1, max(total, idx + 1))
        pipe.det.finalize()
    finally:
        pipe.close()
        if writer is not None:
            writer.close()
    if progress is not None:
        progress(len(rows), max(len(rows), 1))

    frames = pd.DataFrame(rows)
    # Kalibrasyon bitince eşik tüm karelere geriye dönük uygulanır (tampon yeniden işlendiği için).
    frames["threshold"] = pipe.det.threshold
    blinks = pd.DataFrame([b.to_dict() for b in pipe.det.blinks], columns=BLINK_COLUMNS)
    return VideoAnalysis(blinks, frames, fps, pipe.det.threshold, pipe.det.open_ear, method)
