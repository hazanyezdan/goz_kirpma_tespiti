"""Kişiye özel EAR eşiği kalibrasyonu.

NEDEN: Açık göz EAR'ı kişiden kişiye (göz şekli, kamera açısı, gözlük) 0.20 ile
0.40 arasında değişir. Sabit 0.21 eşiği, küçük gözlü birinde sürekli "kapalı",
iri gözlü birinde ise yarım kırpmaları kaçırır. Bu yüzden ilk birkaç saniyede
kişinin AÇIK göz EAR'ını ölçüp eşiği bunun bir oranı olarak belirliyoruz.
"""

from __future__ import annotations

import math

import numpy as np


def robust_open_eye_ear(samples: np.ndarray | list[float], trim_percent: float = 20.0) -> float:
    """Açık göz EAR'ının sağlam (kırpılmış) ortalamasını döndürür.

    Kalibrasyon sırasında kişi kırpabilir; kırpma kareleri ortalamayı düşürür.
    En düşük `trim_percent` yüzdelik dilimi atılıp kalanın ortalaması alınır.
    NaN değerler (yüz bulunamayan kareler) yok sayılır.
    """
    arr = np.asarray(samples, dtype=np.float64)
    arr = arr[~np.isnan(arr)]
    if arr.size == 0:
        return float("nan")
    cut = np.percentile(arr, trim_percent)
    kept = arr[arr >= cut]
    return float(kept.mean())


class Calibrator:
    """Yüzün ilk görüldüğü andan itibaren `seconds` saniyelik geçerli EAR örneklerini toplar.

    Zaman, kare sayısı yerine saniye ile ölçülür; böylece 15 fps webcam ile
    30 fps video aynı süreyi kullanır.

    NEDEN süre yüzün ilk görüldüğü andan başlar: kişi kamerayı açıp birkaç saniye
    kadrajda olmazsa, süre kamera açılınca başlasaydı yüz göründüğü anda yalnızca
    `min_samples` kareyle (~0.3 s) kalibrasyon biterdi; bu kadar kısa ölçüm güvenilmez.
    """

    def __init__(self, seconds: float = 3.0, ratio: float = 0.70, trim_percent: float = 20.0,
                 min_samples: int = 10) -> None:
        self.seconds = seconds
        self.ratio = ratio
        self.trim_percent = trim_percent
        # Çok az örnekle (ör. yüz çoğunlukla kayıpken) kalibrasyon güvenilmez.
        self.min_samples = min_samples
        self._samples: list[float] = []
        self._t0: float | None = None
        self._last_t: float = 0.0
        self.open_ear: float = float("nan")
        self.threshold: float = float("nan")
        self.done: bool = False

    def update(self, ear: float | None, t: float) -> bool:
        """Yeni örnek ekler. Kalibrasyon bu çağrıda bittiyse True döndürür."""
        if self.done:
            return False
        self._last_t = t
        if ear is not None and not math.isnan(ear):
            if self._t0 is None:
                self._t0 = t  # süre ilk geçerli örnekle (yüz görülünce) başlar
            self._samples.append(ear)
        if self._t0 is None:
            return False
        # Süre dolduğunda yeterli örnek yoksa beklemeye devam edilir (yüz kaybı).
        if t - self._t0 >= self.seconds and len(self._samples) >= self.min_samples:
            self.open_ear = robust_open_eye_ear(self._samples, self.trim_percent)
            self.threshold = self.ratio * self.open_ear
            self.done = True
            return True
        return False

    @property
    def n_samples(self) -> int:
        """Şu ana kadar toplanan geçerli örnek sayısı."""
        return len(self._samples)

    @property
    def progress(self) -> float:
        """Kalibrasyon ilerlemesi [0, 1] (arayüz göstergesi için)."""
        if self.done:
            return 1.0
        if self._t0 is None:
            return 0.0
        return min(1.0, (self._last_t - self._t0) / self.seconds)
