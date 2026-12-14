"""Projenin tüm ayarlanabilir parametreleri tek yerde.

Scriptler bu varsayılanları kullanır; her biri argparse ile komut satırından
değiştirilebilir (bkz. `add_detector_args`). Sunumda "sihirli sayı" sorusu
gelmemesi için her değerin yanında NEDEN seçildiği yazılıdır.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field, fields
from pathlib import Path

# --- Dizinler -------------------------------------------------------------
ROOT_DIR: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = ROOT_DIR / "data"
RESULTS_DIR: Path = ROOT_DIR / "results"
MODELS_DIR: Path = ROOT_DIR / "models"
MODEL_PATH: Path = MODELS_DIR / "face_landmarker.task"
MODEL_URL: str = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/latest/face_landmarker.task"
)

# --- MediaPipe Face Mesh (478 nokta) göz indeksleri -------------------------
# Sıra, Soukupová & Čech (2016) makalesindeki p1..p6 sırasıdır:
#   p1 = dış/iç köşe, p2,p3 = üst kapak, p4 = diğer köşe, p5,p6 = alt kapak.
# p2-p6 ve p3-p5 dikey olarak karşılıklı çiftlerdir.
# "Sol göz" = kişinin kendi sol gözü (görüntüde sağda kalır).
LEFT_EYE_IDX: tuple[int, ...] = (362, 385, 387, 263, 373, 380)
RIGHT_EYE_IDX: tuple[int, ...] = (33, 160, 158, 133, 153, 144)


@dataclass
class DetectorConfig:
    """Kırpma dedektörünün parametreleri."""

    # Eşik modu: "calibrated" -> açık göz EAR'ının oranı, "fixed" -> sabit değer.
    threshold_mode: str = "calibrated"
    # Sabit eşik. Literatürdeki ~0.20-0.25 değerleri dlib'in 68 noktalı modeli
    # içindir; MediaPipe'ın göz noktaları kapağa daha yakın olduğundan EAR daha
    # düşük çıkar. Eyeblink8 ızgara taramasında en iyi sabit eşik 0.16 (F1 0.923).
    fixed_threshold: float = 0.16
    # Kalibre eşik oranı: eşik = oran × açık göz EAR'ı. Kişiden kişiye göz şekli
    # değiştiği için oransal eşik daha sağlamdır. Seçim kuralı (results/subject_robustness.csv):
    # N=2 sabitken, en kötü kişinin F1'ini en yükseğe çıkaran oran. Eyeblink8'de bu 0.70:
    # genel F1 0.905 (0.55-0.70 arası 0.905-0.914), en kötü kişi F1 0.881 (0.65'te 0.856).
    # Bu seçim tüm veri kullanılarak yapıldı; seçim sürecinin dürüst tahmini LOSO F1'dir.
    threshold_ratio: float = 0.70
    # Kalibrasyon süresi (s): yüz ilk görüldükten sonraki ~3 s'de açık göz ölçülür.
    # 10 s tüm veride F1'i biraz artırıyor (0.905 -> 0.916) ama LOSO'da artırmıyor
    # (0.892 -> 0.888); ilk sonuç da gecikir. Bkz. results/calib_sensitivity.csv.
    calib_seconds: float = 3.0
    # Kalibrasyon penceresinde de kişi kırpabilir; bu kareler ortalamayı aşağı
    # çeker. Bu yüzden en düşük %X EAR değeri atılıp kalanın ortalaması alınır
    # (kırpılmış ortalama). Kırpmalar normalde karelerin ~%5-10'u kadardır.
    calib_trim_percent: float = 20.0
    # Ardışık kapalı kare sayısı N: tek karelik gürültü düşüşleri kırpma sayılmaz.
    consec_frames: int = 2
    # Uzun kapanma (mikro uyku / bilinçli kapama) uyarı süresi (s).
    long_closure_s: float = 0.4
    # Bu süreden uzun yüz kaybı olursa açık kırpma iptal edilir (s).
    max_missing_s: float = 0.5
    # Dakikadaki kırpma sayısı için kayan pencere (s).
    bpm_window_s: float = 60.0


@dataclass
class LandmarkerConfig:
    """MediaPipe FaceLandmarker ayarları."""

    model_path: Path = MODEL_PATH
    # Tek kişi izliyoruz; birden fazla yüz hesaplamayı yavaşlatır ve
    # hangi yüzün EAR'ı olduğunu belirsizleştirir.
    num_faces: int = 1
    min_detection_confidence: float = 0.5
    min_presence_confidence: float = 0.5
    min_tracking_confidence: float = 0.5
    # Yüz ifadesi skorları (blendshape). Yalnızca canlı kameradaki ifade filtresi
    # açıkken istenir; kapalıyken gereksiz hesap yapılmasın.
    output_blendshapes: bool = False


@dataclass
class EvalConfig:
    """Değerlendirme parametreleri."""

    # Eşleştirme toleransı (s): tahmin ve etiket aralıkları arasında bu kadar
    # boşluk varsa yine aynı kırpma kabul edilir (etiket sınırları ±birkaç kare
    # öznel olduğu için).
    tolerance_s: float = 0.2
    # Taranacak eşik oranları ve N değerleri (grid search).
    ratios: list[float] = field(default_factory=lambda: [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85])
    fixed_thresholds: list[float] = field(default_factory=lambda: [0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.22, 0.25])
    consec_values: list[int] = field(default_factory=lambda: [1, 2, 3, 4])


@dataclass
class HaarConfig:
    """Haar Cascade baseline parametreleri."""

    scale_factor: float = 1.1
    min_neighbors_face: int = 5
    min_neighbors_eye: int = 6
    # Gözler yüzün üst yarısında aranır: alt yarıdaki burun/ağız yanlış pozitiflerini keser.
    eye_region_ratio: float = 0.6


def add_detector_args(parser: argparse.ArgumentParser) -> None:
    """DetectorConfig alanlarını argparse seçenekleri olarak ekler."""
    defaults = DetectorConfig()
    g = parser.add_argument_group("dedektör")
    for f in fields(DetectorConfig):
        val = getattr(defaults, f.name)
        flag = "--" + f.name.replace("_", "-")
        if f.name == "threshold_mode":
            g.add_argument(flag, choices=["calibrated", "fixed"], default=val)
        else:
            g.add_argument(flag, type=type(val), default=val, help=f"(varsayılan: {val})")


def detector_config_from_args(args: argparse.Namespace) -> DetectorConfig:
    """argparse sonucundan DetectorConfig üretir."""
    return DetectorConfig(**{f.name: getattr(args, f.name) for f in fields(DetectorConfig)})
