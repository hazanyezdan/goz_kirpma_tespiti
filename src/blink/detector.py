"""EAR dizisinden kırpma tespiti: durum makinesi + kalibrasyon + metrikler.

Durum makinesi (her kare bir kez güncellenir):

            EAR < eşik                     EAR < eşik, sayaç >= N
    OPEN ──────────────▶ CLOSING ───────────────────────────────▶ CLOSED
     ▲                     │ EAR >= eşik (sayaç < N)                │
     │                     ▼ "gürültü, kırpma değil"                │ EAR >= eşik
     └──────────────────── OPEN ◀───────────────── 1 kırpma say ◀──┘

NEDEN durum makinesi: EAR tek karede landmark titremesiyle eşiğin altına
düşebilir. "En az N ardışık kapalı kare + tekrar açılma" şartı bu tek karelik
düşüşleri eler; ayrıca kapanma -> açılma döngüsü tamamlanmadan sayılmadığı için
bir kırpma iki kez sayılmaz.
"""

from __future__ import annotations

import contextlib
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from enum import Enum

from .calibration import Calibrator
from .config import DetectorConfig

# Kalibrasyon tamponunda en fazla bu kadar saniyelik kare tutulur (bellek sınırı).
MAX_CALIB_BUFFER_S = 60.0


class EyeState(str, Enum):
    """Göz durumu."""

    OPEN = "OPEN"
    CLOSING = "CLOSING"  # eşiğin altında ama henüz N kareye ulaşmadı
    CLOSED = "CLOSED"  # en az N kare eşiğin altında: kırpma adayı


@dataclass
class Blink:
    """Tamamlanmış tek bir kırpma."""

    blink_id: int
    start_frame: int
    end_frame: int  # gözün kapalı görüldüğü SON kare (dahil)
    start_time: float
    end_time: float
    duration: float  # saniye; = end_time - start_time + 1 kare süresi
    long_closure: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _is_valid(ear: float | None) -> bool:
    return ear is not None and not math.isnan(ear)


class BlinkStateMachine:
    """Sabit bir eşikle çalışan OPEN/CLOSING/CLOSED durum makinesi.

    Bir kırpma = göz en az `consec_frames` (N) kare eşiğin altında kalır VE sonra açılır.
    NEDEN N: tek karelik EAR düşüşü çoğu zaman landmark titremesidir, kırpma değil.
    NEDEN açılma şartı: göz kapanır kapanmaz saymak, uzun kapanmayı ya da yüz kaybını
    kırpma sanabilirdi; açılmayı beklemek her kırpmanın tam bir kez sayılmasını sağlar.
    """

    def __init__(
        self, threshold: float, consec_frames: int = 2, long_closure_s: float = 0.4, max_missing_s: float = 0.5
    ) -> None:
        if consec_frames < 1:
            raise ValueError("consec_frames en az 1 olmalı")
        self.threshold = threshold
        self.consec_frames = consec_frames
        self.long_closure_s = long_closure_s
        self.max_missing_s = max_missing_s
        self.state = EyeState.OPEN
        self.blink_count = 0
        self._closed_count = 0
        # N'nin etkisini arayüzde gösterebilmek için: son kırpmada göz kaç kare kapalı
        # kaldı, N'ye ulaşamadığı için sayılmayan kısa kapanma kaç tane.
        self.last_blink_frames = 0
        self.short_rejected = 0
        self.last_short: tuple[float, int] | None = None  # (zaman, kapalı kare sayısı)
        self._start_frame = self._last_closed_frame = -1
        self._start_t = self._last_closed_t = 0.0
        self._last_valid_t: float | None = None
        self._prev_t: float | None = None
        # Kare süresi tahmini: süre hesabında son kapalı karenin kendi süresini
        # de eklemek için. Webcam'de fps sabit olmadığından ölçerek güncelliyoruz.
        self._dt = 1.0 / 30.0

    # -- yardımcılar ------------------------------------------------------
    def _reset_to_open(self) -> None:
        self.state = EyeState.OPEN
        self._closed_count = 0

    def _update_dt(self, t: float) -> None:
        if self._prev_t is not None and t > self._prev_t:
            # Üstel hareketli ortalama: tek bir gecikmeli kare tahmini bozmasın.
            self._dt = 0.9 * self._dt + 0.1 * (t - self._prev_t)
        self._prev_t = t

    @property
    def closed_duration(self) -> float:
        """Şu anki kapanmanın süresi (s); göz açıksa 0."""
        if self.state == EyeState.OPEN:
            return 0.0
        return self._last_closed_t - self._start_t + self._dt

    @property
    def long_closure_active(self) -> bool:
        """Göz şu an `long_closure_s`'den uzun süredir kapalı mı (uyarı için)."""
        return self.state == EyeState.CLOSED and self.closed_duration >= self.long_closure_s

    # -- ana adım ----------------------------------------------------------
    def update(self, ear: float | None, frame_idx: int, t: float) -> Blink | None:
        """Bir karelik EAR ile durumu günceller; kırpma tamamlandıysa döndürür.

        Args:
            ear: Ortalama EAR; yüz bulunamadıysa None/NaN.
            frame_idx: Kare numarası.
            t: Karenin zamanı (s).
        """
        self._update_dt(t)

        # 1) Yüz yok: bu kare ne "açık" ne "kapalı" kanıtıdır, durumu değiştirmeyiz.
        #    Ama yüz uzun süre kaybolursa yarım kalan kırpmayı iptal ederiz;
        #    aksi hâlde kişi kadrajdan çıkıp dönünce sahte bir uzun kırpma oluşur.
        if not _is_valid(ear):
            if (
                self.state != EyeState.OPEN
                and self._last_valid_t is not None
                and t - self._last_valid_t > self.max_missing_s
            ):
                self._reset_to_open()
            return None
        self._last_valid_t = t

        # 2) Göz kapalı (eşiğin altında)
        if ear < self.threshold:
            if self.state == EyeState.OPEN:
                self._start_frame, self._start_t = frame_idx, t
                self._closed_count = 0
            self._closed_count += 1
            self._last_closed_frame, self._last_closed_t = frame_idx, t
            if self._closed_count >= self.consec_frames:
                self.state = EyeState.CLOSED
            else:
                self.state = EyeState.CLOSING
            return None

        # 3) Göz açık (eşiğin üstünde)
        if self.state == EyeState.CLOSED:
            # Kapanma -> açılma döngüsü tamamlandı: 1 kırpma.
            self.blink_count += 1
            self.last_blink_frames = self._closed_count
            duration = self._last_closed_t - self._start_t + self._dt
            blink = Blink(
                blink_id=self.blink_count,
                start_frame=self._start_frame,
                end_frame=self._last_closed_frame,
                start_time=self._start_t,
                end_time=self._last_closed_t,
                duration=duration,
                long_closure=duration >= self.long_closure_s,
            )
            self._reset_to_open()
            return blink
        # CLOSING'den açılma: N kareye ulaşmamış kısa düşüş -> gürültü, sayılmaz.
        if self.state == EyeState.CLOSING:
            self.short_rejected += 1
            self.last_short = (t, self._closed_count)
        self._reset_to_open()
        return None


class BlinkDetector:
    """Kalibrasyon + durum makinesi + metrikler (kırpma/dk) bir arada.

    Webcam ve video aynı sınıfı kullanır, böylece değerlendirdiğimiz kod ile
    canlı çalışan kod birebir aynıdır.

    Kalibre modda ilk `calib_seconds` boyunca EAR örnekleri tamponlanır. Eşik
    belirlenince tampondaki kareler durum makinesinden YENİDEN geçirilir; böylece
    kalibrasyon sırasında yapılan kırpmalar da kaybolmaz (gecikme ~3 s olur).
    """

    def __init__(self, cfg: DetectorConfig | None = None) -> None:
        self.cfg = cfg or DetectorConfig()
        self.calibrator: Calibrator | None = None
        self.sm: BlinkStateMachine | None = None
        self.blinks: list[Blink] = []
        self._buffer: list[tuple[float | None, int, float]] = []
        self._recent_ends: deque[float] = deque()
        self._t_first: float | None = None
        self._t_last: float = 0.0
        self._carry: BlinkStateMachine | None = None

        if self.cfg.threshold_mode == "fixed":
            self._make_sm(self.cfg.fixed_threshold)
        elif self.cfg.threshold_mode == "calibrated":
            self.calibrator = Calibrator(self.cfg.calib_seconds, self.cfg.threshold_ratio, self.cfg.calib_trim_percent)
        else:
            raise ValueError(f"Bilinmeyen eşik modu: {self.cfg.threshold_mode}")

    def _make_sm(self, threshold: float, keep: BlinkStateMachine | None = None) -> None:
        """Durum makinesini kurar. `keep` verilirse onun sayaçları yeni makineye taşınır."""
        self.sm = BlinkStateMachine(threshold, self.cfg.consec_frames, self.cfg.long_closure_s, self.cfg.max_missing_s)
        if keep is not None:
            self.sm.blink_count, self.sm.short_rejected = keep.blink_count, keep.short_rejected
            self.sm.last_blink_frames, self.sm.last_short = keep.last_blink_frames, keep.last_short

    # -- durum bilgileri (arayüz/çizim için) -------------------------------
    @property
    def calibrating(self) -> bool:
        return self.sm is None

    @property
    def threshold(self) -> float:
        return self.sm.threshold if self.sm else float("nan")

    @property
    def open_ear(self) -> float:
        return self.calibrator.open_ear if self.calibrator else float("nan")

    @property
    def state(self) -> EyeState:
        return self.sm.state if self.sm else EyeState.OPEN

    @property
    def blink_count(self) -> int:
        return len(self.blinks)

    @property
    def long_closure_active(self) -> bool:
        return bool(self.sm and self.sm.long_closure_active)

    @property
    def blinks_per_minute(self) -> float:
        """Son `bpm_window_s` saniyedeki kırpma hızı (kırpma/dk).

        İlk dakikada pencere henüz dolmadığı için geçen süreye bölünür;
        5 s'den kısa sürede tahmin anlamsız olduğundan NaN döner.
        """
        if self._t_first is None:
            return float("nan")
        span = min(self.cfg.bpm_window_s, self._t_last - self._t_first)
        if span < 5.0:
            return float("nan")
        return len(self._recent_ends) * 60.0 / span

    # -- ana adım ----------------------------------------------------------
    def update(self, ear: float | None, frame_idx: int, t: float) -> list[Blink]:
        """Bir kareyi işler; bu adımda tamamlanan kırpmaları döndürür."""
        if self._t_first is None:
            self._t_first = t
        self._t_last = t

        if self.sm is None:
            assert self.calibrator is not None
            # Tampon yalnızca yüz bir kez görüldükten sonra doldurulur: öncesindeki "yüz yok"
            # karelerinin yeniden işlenmesi hiçbir şey değiştirmez, saklamak yalnızca bellek
            # harcar (kamera boş odaya bakarken tampon sınırsız büyürdü).
            if _is_valid(ear) or self.calibrator.n_samples:
                self._buffer.append((ear, frame_idx, t))
                # Üst sınır: yüz çok seyrek görünüp kalibrasyon uzarsa en eski kareler atılır.
                while self._buffer and self._buffer[0][2] < t - MAX_CALIB_BUFFER_S:
                    self._buffer.pop(0)
            if not self.calibrator.update(ear, t):
                return []
            return self._finish_calibration()

        return self._step(ear, frame_idx, t)

    def _step(self, ear: float | None, frame_idx: int, t: float) -> list[Blink]:
        assert self.sm is not None
        blink = self.sm.update(ear, frame_idx, t)
        # Kayan pencere: pencere dışına düşen eski kırpmaları at.
        while self._recent_ends and self._recent_ends[0] < t - self.cfg.bpm_window_s:
            self._recent_ends.popleft()
        if blink is None:
            return []
        blink.blink_id = len(self.blinks) + 1
        self.blinks.append(blink)
        self._recent_ends.append(blink.end_time)
        return [blink]

    def _finish_calibration(self) -> list[Blink]:
        assert self.calibrator is not None
        self._make_sm(self.calibrator.threshold, keep=self._carry)
        self._carry = None
        out: list[Blink] = []
        for ear, idx, t in self._buffer:  # tamponu yeni eşikle yeniden işle
            out += self._step(ear, idx, t)
        self._buffer.clear()
        return out

    def discard(self, blink: Blink) -> None:
        """Sayılmış bir kırpmayı geri alır (ör. ifade filtresi yanlış alarm dediğinde).

        Sayaç, kırpma/dk penceresi ve kırpma numaraları buna göre düzeltilir.
        """
        if blink not in self.blinks:
            return
        self.blinks.remove(blink)
        with contextlib.suppress(ValueError):  # pencereden zaten düşmüş olabilir
            self._recent_ends.remove(blink.end_time)
        if self.sm is not None:
            self.sm.blink_count = max(0, self.sm.blink_count - 1)
        for i, b in enumerate(self.blinks, 1):
            b.blink_id = i

    def reset_counts(self) -> None:
        """Kırpma sayacını ve kırpma/dk penceresini sıfırlar; eşik korunur."""
        self.blinks.clear()
        self._recent_ends.clear()
        self._t_first = None
        if self.sm is not None:
            self.sm.blink_count = 0
            self.sm.short_rejected = 0
            self.sm.last_short = None

    def restart_calibration(self) -> None:
        """Kalibrasyonu baştan başlatır (sabit eşik modunda etkisizdir).

        Sayaç korunur; yeni eşik bulunana kadar kırpma sayılmaz (tampon sonra
        yeniden işlenir).
        """
        if self.cfg.threshold_mode != "calibrated":
            return
        self.calibrator = Calibrator(self.cfg.calib_seconds, self.cfg.threshold_ratio, self.cfg.calib_trim_percent)
        self._carry, self.sm = self.sm, None  # "N'den kısa" vb. sayaçlar yeni makineye taşınır
        self._buffer.clear()

    def retune(self, cfg: DetectorConfig) -> bool:
        """Ayarları çalışırken değiştirir; sayaç ve (mümkünse) kalibrasyon korunur.

        NEDEN: Canlı kamerada eşik ya da N değişince her şeyi sıfırlamak gereksizdir.
        Açık göz EAR'ı zaten ölçülmüşse yeni oranla eşik hemen yeniden hesaplanır.
        Yalnızca eşik modu "kalibrasyon"a geçerse yeniden ölçüm gerekir.

        Returns:
            Yeniden kalibrasyon başladıysa True.
        """
        old, self.cfg = self.cfg, cfg
        recalibrate = False
        if cfg.threshold_mode != old.threshold_mode:
            if cfg.threshold_mode == "fixed":
                self.calibrator = None
                self._buffer.clear()
                self._make_sm(cfg.fixed_threshold, keep=self.sm or self._carry)
                self._carry = None
            elif cfg.threshold_mode == "calibrated":
                self.restart_calibration()
                recalibrate = True
            else:
                raise ValueError(f"Bilinmeyen eşik modu: {cfg.threshold_mode}")
        elif cfg.threshold_mode == "calibrated" and self.calibrator is not None:
            self.calibrator.ratio = cfg.threshold_ratio
            if self.calibrator.done:
                self.calibrator.threshold = cfg.threshold_ratio * self.calibrator.open_ear
            else:
                self.calibrator.seconds = cfg.calib_seconds
        if self.sm is not None:
            if cfg.threshold_mode == "fixed":
                self.sm.threshold = cfg.fixed_threshold
            elif self.calibrator is not None and self.calibrator.done:
                self.sm.threshold = self.calibrator.threshold
            self.sm.consec_frames = cfg.consec_frames
            self.sm.long_closure_s = cfg.long_closure_s
            self.sm.max_missing_s = cfg.max_missing_s
        return recalibrate

    def finalize(self) -> list[Blink]:
        """Akış bitince çağrılır: kısa videoda kalibrasyonu eldeki veriyle tamamlar.

        Akış sonunda hâlâ kapalı olan göz kırpma sayılmaz (açılma görülmedi).
        """
        if self.sm is None and self.calibrator is not None:
            valid = [e for e, _, _ in self._buffer if _is_valid(e)]
            if not valid:
                return []
            self.calibrator.min_samples = 1
            self.calibrator.seconds = 0.0
            self.calibrator.update(None, self._t_last)
            return self._finish_calibration()
        return []


def detect_blinks(
    ears: Sequence[float], fps: float, cfg: DetectorConfig | None = None, frame_indices: Sequence[int] | None = None
) -> list[Blink]:
    """Kaydedilmiş bir EAR dizisi üzerinde dedektörü çalıştırır (değerlendirme için).

    Landmark çıkarımı pahalıdır; EAR'ı bir kez hesaplayıp farklı eşik/N
    kombinasyonlarını bu fonksiyonla saniyeler içinde deneyebiliyoruz.
    """
    det = BlinkDetector(cfg)
    idxs = frame_indices if frame_indices is not None else range(len(ears))
    for i, e in zip(idxs, ears):
        ear = None if e is None or math.isnan(float(e)) else float(e)
        det.update(ear, int(i), int(i) / fps)
    det.finalize()
    return det.blinks
