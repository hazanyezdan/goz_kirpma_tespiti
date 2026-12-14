"""Karşılaştırma için klasik yöntem: OpenCV Haar Cascade ile göz açık/kapalı.

Fikir (Viola-Jones): `haarcascade_eye.xml` AÇIK göz görünümüyle eğitilmiştir;
kapalı göz (yalnızca kirpik çizgisi) çoğu zaman tespit edilmez. Dolayısıyla:

    yüz bulundu + göz bulunamadı  ->  "kapalı"
    yüz bulundu + göz bulundu     ->  "açık"
    yüz bulunamadı                ->  bilinmiyor (None)

Bu ikili sinyal, EAR yöntemindeki AYNI durum makinesine verilir; böylece fark
yalnızca "göz kapalı mı" sinyalinin kalitesinden gelir (adil karşılaştırma).
"""

from __future__ import annotations

import cv2
import numpy as np

from .config import HaarConfig

# Haar "açıklık" sinyalini EAR gibi kullanabilmek için: 0 göz -> 0.0,
# 1 göz -> 0.5, 2 göz -> 1.0. Eşik 0.25 => "hiç göz yok" = kapalı.
HAAR_THRESHOLD = 0.25


class HaarEyeDetector:
    """Kare başına görünen açık göz sayısını döndüren Haar tabanlı dedektör."""

    def __init__(self, cfg: HaarConfig | None = None) -> None:
        self.cfg = cfg or HaarConfig()
        base = cv2.data.haarcascades
        self.face_cascade = cv2.CascadeClassifier(base + "haarcascade_frontalface_default.xml")
        self.eye_cascade = cv2.CascadeClassifier(base + "haarcascade_eye.xml")
        if self.face_cascade.empty() or self.eye_cascade.empty():
            raise RuntimeError("Haar cascade dosyaları yüklenemedi")

    def detect(self, frame_bgr: np.ndarray) -> tuple[float | None, tuple | None, list]:
        """Bir karede göz açıklık skorunu hesaplar.

        Returns:
            (skor, yüz kutusu, göz kutuları). Skor: 0.0/0.5/1.0, yüz yoksa None.
        """
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        # Histogram eşitleme: Haar özellikleri parlaklık farkına dayanır,
        # loş ışıkta kontrastı artırmak tespiti belirgin biçimde iyileştirir.
        gray = cv2.equalizeHist(gray)
        h, w = gray.shape
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=self.cfg.scale_factor, minNeighbors=self.cfg.min_neighbors_face, minSize=(w // 8, h // 8)
        )
        if len(faces) == 0:
            return None, None, []
        # En büyük yüz = kameraya en yakın kişi.
        x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
        # Gözler yüzün üst kısmındadır; aramayı oraya sınırlamak burun deliklerini
        # / ağız köşelerini "göz" sanma hatasını azaltır ve hızlandırır.
        roi_h = int(fh * self.cfg.eye_region_ratio)
        roi = gray[y : y + roi_h, x : x + fw]
        eyes = self.eye_cascade.detectMultiScale(
            roi,
            scaleFactor=self.cfg.scale_factor,
            minNeighbors=self.cfg.min_neighbors_eye,
            minSize=(fw // 8, fw // 8),
            maxSize=(fw // 2, fw // 2),
        )
        eyes_abs = [(x + ex, y + ey, ew, eh) for ex, ey, ew, eh in eyes]
        score = min(len(eyes_abs), 2) / 2.0
        return score, (int(x), int(y), int(fw), int(fh)), eyes_abs
