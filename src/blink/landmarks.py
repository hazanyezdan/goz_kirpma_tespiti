"""MediaPipe FaceLandmarker (Tasks API) ile yüz noktası çıkarımı.

Eski `mp.solutions.face_mesh` yerine güncel Tasks API kullanılır. Model 478
nokta döndürür (468 yüz + 10 iris). Biz yalnızca 12 göz noktasını kullanırız.
"""

from __future__ import annotations

import functools
from pathlib import Path

import cv2
import numpy as np

from .config import LandmarkerConfig


@functools.lru_cache(maxsize=4)
def load_model_bytes(model_path: str) -> bytes:
    """Model dosyasını bir kez okuyup bellekte tutar (her yeni dedektör aynı baytları kullanır).

    NEDEN bayt olarak veriyoruz (model_asset_buffer): MediaPipe'a dosya yolu verilince
    Windows'ta Türkçe karakter içeren yollarda ("Masaüstü", "Ömer") model açılamayabiliyor.
    Dosyayı Python ile okuyup içeriğini vermek bu sorunu tamamen ortadan kaldırır.
    """
    return Path(model_path).read_bytes()


class FaceLandmarkDetector:
    """Video akışındaki karelerden yüz noktalarını PİKSEL koordinatında çıkarır.

    VIDEO çalışma modu kullanılır: model önceki karedeki yüzü takip eder, her
    karede sıfırdan yüz aramaz. Bu hem hızlıdır hem de noktalar kareler arasında
    daha kararlı olur (EAR gürültüsü azalır). Şartı: zaman damgaları kesin
    artan olmalıdır.
    """

    def __init__(self, cfg: LandmarkerConfig | None = None) -> None:
        # mediapipe ağır bir import; yalnızca bu sınıf kullanılınca yüklensin
        # (testler ve Haar baseline mediapipe'a ihtiyaç duymaz).
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        cfg = cfg or LandmarkerConfig()
        model_path = Path(cfg.model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Model bulunamadı: {model_path}. Önce `python scripts/download_model.py` çalıştırın."
            )
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=load_model_bytes(str(model_path.resolve()))),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=cfg.num_faces,
            min_face_detection_confidence=cfg.min_detection_confidence,
            min_face_presence_confidence=cfg.min_presence_confidence,
            min_tracking_confidence=cfg.min_tracking_confidence,
            output_face_blendshapes=cfg.output_blendshapes,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._last_ts_ms = -1
        # Son karenin ifade skorları (ör. {"mouthSmileLeft": 0.9, ...}); istenmediyse None.
        self.last_blendshapes: dict[str, float] | None = None

    def detect(self, frame_bgr: np.ndarray, timestamp_ms: int) -> np.ndarray | None:
        """Bir karede yüz noktalarını bulur.

        Args:
            frame_bgr: OpenCV'den gelen BGR kare.
            timestamp_ms: Karenin zaman damgası (ms).

        Returns:
            (478, 2) piksel koordinatları; yüz yoksa None.
        """
        # MediaPipe kesin artan zaman damgası ister; aynı ms'ye düşen iki kare
        # (yüksek fps / yuvarlama) hata verdirmesin diye 1 ms ileri itilir.
        timestamp_ms = max(int(timestamp_ms), self._last_ts_ms + 1)
        self._last_ts_ms = timestamp_ms

        # OpenCV BGR, MediaPipe RGB bekler.
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        self.last_blendshapes = None
        if not result.face_landmarks:
            return None
        if result.face_blendshapes:
            self.last_blendshapes = {c.category_name: float(c.score) for c in result.face_blendshapes[0]}

        h, w = frame_bgr.shape[:2]
        pts = result.face_landmarks[0]
        # NEDEN piksele çeviriyoruz: MediaPipe koordinatları [0,1] aralığında ve
        # x genişliğe, y yüksekliğe göre ayrı normalize. 640x480 gibi kare
        # olmayan görüntüde bu, dikey ve yatay mesafeleri farklı ölçekler ve
        # EAR'ı bozar. Piksel uzayında mesafe gerçek geometriyi yansıtır.
        return np.array([[p.x * w, p.y * h] for p in pts], dtype=np.float32)

    def close(self) -> None:
        """Model kaynaklarını serbest bırakır."""
        self._landmarker.close()

    def __enter__(self) -> "FaceLandmarkDetector":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
