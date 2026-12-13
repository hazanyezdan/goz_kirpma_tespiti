"""Eye Aspect Ratio (EAR) hesabı.

Soukupová & Čech (2016), "Real-Time Eye Blink Detection using Facial Landmarks":

    EAR = (||p2 - p6|| + ||p3 - p5||) / (2 * ||p1 - p4||)

Pay: gözün iki dikey açıklığı (göz kapanınca ~0'a iner).
Payda: yatay göz genişliği (kırpmada neredeyse sabit kalır). İki katı alınır
çünkü payda iki dikey mesafe var; böylece EAR, ölçekten (yüzün kameraya
uzaklığından) bağımsız, boyutsuz bir oran olur.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .config import LEFT_EYE_IDX, RIGHT_EYE_IDX

# Payda bu değerden küçükse göz geometrisi dejenere kabul edilir (sıfıra bölme koruması).
_EPS = 1e-6


def eye_aspect_ratio(eye: np.ndarray) -> float:
    """Tek göz için EAR hesaplar.

    Args:
        eye: (6, 2) dizi; sırasıyla p1..p6 noktalarının PİKSEL koordinatları.

    Returns:
        EAR değeri (açık göz tipik olarak ~0.25-0.35, kapalı ~0.05-0.15).
        Geometri dejenereyse NaN.
    """
    eye = np.asarray(eye, dtype=np.float64)
    if eye.shape != (6, 2):
        raise ValueError(f"Göz dizisi (6, 2) olmalı, gelen: {eye.shape}")
    p1, p2, p3, p4, p5, p6 = eye
    vertical = np.linalg.norm(p2 - p6) + np.linalg.norm(p3 - p5)
    horizontal = np.linalg.norm(p1 - p4)
    if horizontal < _EPS:
        return float("nan")
    return float(vertical / (2.0 * horizontal))


def eye_points(landmarks: np.ndarray, indices: Sequence[int]) -> np.ndarray:
    """Landmark dizisinden verilen indekslerdeki 6 göz noktasını seçer."""
    return np.asarray(landmarks)[list(indices), :2]


def ear_both_eyes(
    landmarks: np.ndarray,
    left_idx: Sequence[int] = LEFT_EYE_IDX,
    right_idx: Sequence[int] = RIGHT_EYE_IDX,
) -> tuple[float, float, float]:
    """Sol, sağ ve ortalama EAR'ı döndürür.

    İki gözün ortalaması kullanılır: insanlar iki gözü birlikte kırpar, ortalama
    tek gözdeki landmark gürültüsünü yarıya indirir (makaledeki yaklaşım da budur).
    """
    left = eye_aspect_ratio(eye_points(landmarks, left_idx))
    right = eye_aspect_ratio(eye_points(landmarks, right_idx))
    valid = [v for v in (left, right) if not np.isnan(v)]
    mean = float(np.mean(valid)) if valid else float("nan")
    return left, right, mean
