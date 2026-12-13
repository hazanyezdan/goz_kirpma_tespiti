"""İfade filtresi: gülümseme ve aşağı bakmadan doğan yanlış alarmları bastırır.

Eyeblink8 hata analizinde (scripts/analyze_errors.py) yanlış alarmların ~%87'si
iki durumdan geliyordu:
  - Gülümseme: yanaklar alt kapağı iter, göz kısılır, EAR eşiğin altına iner.
  - Aşağı bakma: üst kapak iner, göz açık olduğu hâlde EAR düşer.
MediaPipe FaceLandmarker'ın ifade (blendshape) skorları bu iki durumu doğrudan
ölçer. Filtre, gözün kapalı göründüğü her "olay" (EAR eşiğin altına inip tekrar
çıkana kadar) boyunca skorları toplar ve olay bir kırpma olarak biterse karar verir:

  - olay boyunca mouthSmile ≥ 0.5               → gülümseme, kırpma sayılmaz
  - eyeLookDown ≥ 0.3 VE göz tam kapanmadı      → aşağı bakma, kırpma sayılmaz
    (normalize EAR = EAR / açık göz EAR, en düşük değeri ≥ 0.35)

NEDEN ikinci şartta "göz tam kapanmadı" var: eyeLookDown gerçek kırpmada da yükselir
(kapak inince model bunu aşağı bakış sanır). Gerçek kırpmada göz tam kapanır, normalize
EAR 0.2 civarına iner; aşağı bakmada 0.5–0.7'de kalır.

Eşikler hata analizindeki kurallarla aynıdır. Bedeli: gülümserken yapılan gerçek
kırpmalar da sayılmaz. Bu yüzden filtre isteğe bağlıdır ve varsayılan olarak kapalıdır.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

SMILE_T = 0.5
LOOK_DOWN_T = 0.3
CLOSED_NORM_EAR = 0.35

REASON_TR = {"gulumseme": "gülümseme", "asagi_bakma": "aşağı bakma"}


def expression_scores(blendshapes: dict | None) -> tuple[float, float]:
    """(gülümseme, aşağı bakış) skorları: iki tarafın ortalaması. Skor yoksa (0, 0)."""
    if not blendshapes:
        return 0.0, 0.0
    smile = (blendshapes.get("mouthSmileLeft", 0.0) + blendshapes.get("mouthSmileRight", 0.0)) / 2
    down = (blendshapes.get("eyeLookDownLeft", 0.0) + blendshapes.get("eyeLookDownRight", 0.0)) / 2
    return smile, down


@dataclass
class ExpressionFilter:
    """Bir "göz kapalı görünüyor" olayı boyunca ifade skorlarını biriktirir ve karar verir."""

    smile_t: float = SMILE_T
    look_down_t: float = LOOK_DOWN_T
    closed_norm_ear: float = CLOSED_NORM_EAR

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Yeni olay için sıfırlar (göz tekrar açık durumuna dönünce çağrılır)."""
        self.max_smile = 0.0
        self.max_down = 0.0
        self.min_norm_ear = math.inf

    def observe(self, smile: float, down: float, norm_ear: float | None) -> None:
        """Olayın bir karesini ekler."""
        self.max_smile = max(self.max_smile, smile)
        self.max_down = max(self.max_down, down)
        if norm_ear is not None and not math.isnan(norm_ear):
            self.min_norm_ear = min(self.min_norm_ear, norm_ear)

    def verdict(self) -> str | None:
        """Olay bir ifadeden kaynaklanıyorsa nedeni ("gulumseme" / "asagi_bakma"), değilse None."""
        if self.max_smile >= self.smile_t:
            return "gulumseme"
        if self.max_down >= self.look_down_t and self.min_norm_ear >= self.closed_norm_ear:
            return "asagi_bakma"
        return None
