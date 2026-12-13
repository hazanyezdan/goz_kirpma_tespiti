"""İfade filtresi: gülümseme ve aşağı bakmadan doğan yanlış alarmları bastırır.

Eyeblink8 hata analizinde (scripts/analyze_errors.py) yanlış alarmların ~%87'si
iki durumdan geliyordu:
  - Gülümseme: yanaklar alt kapağı iter, göz kısılır, EAR eşiğin altına iner.
  - Aşağı bakma: üst kapak iner, göz açık olduğu hâlde EAR düşer.
MediaPipe FaceLandmarker'ın ifade (blendshape) skorları bu iki durumu ölçer.

Gözün kapalı göründüğü her "olay" (EAR eşiğin altına inip tekrar çıkana kadar) için
karar verilir. İki gözlem kuralları belirledi (Eyeblink8, 383 doğru / 55 yanlış tespit):
  1. İfade GÖZ KAPANMADAN ÖNCE de vardır. Gülümseyen ya da aşağı bakan kişide skor,
     EAR eşiğe inmeden ~0.1–0.5 s önce de yüksektir. Bu yüzden olaydan önceki kısa
     pencerenin ortalaması kullanılır.
  2. eyeLookDown gerçek kırpmada da yükselir (kapak inince model bunu aşağı bakış sanar):
     olay SIRASINDAKİ en yüksek değer gerçek kırpmada daha yüksektir (medyan 0.69'a
     karşı 0.44). Bu yüzden olay sırasında çok yüksek eyeLookDown "kırpma" lehine sayılır.
     Gerçek kırpmada göz de tam kapanır (normalize EAR ~0.2); ifadede ~0.5–0.7'de kalır.

Kurallar (normalize EAR = EAR / açık göz EAR):
  - gülümseme  : öncesinde mouthSmile ≥ 0.4  ve olayda en düşük normalize EAR ≥ 0.45
  - aşağı bakma: öncesinde eyeLookDown ≥ 0.3 ve en düşük normalize EAR ≥ 0.45
                 ve olay sırasında en yüksek eyeLookDown < 0.5

Eyeblink8'de (varsayılan dedektörle) 55 yanlış alarmın 25'ini kaldırıp 383 doğru
kırpmanın 5'ini kaybediyor (F1 0.905 → 0.926). Eşikler aynı veride seçildiği için bu
iyimser bir tahmindir. Bedeli: gülümserken ya da aşağı bakarken yapılan bazı gerçek
kırpmalar sayılmaz. Bu yüzden filtre isteğe bağlıdır ve varsayılan olarak kapalıdır.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

SMILE_T = 0.4
LOOK_DOWN_T = 0.3
LOOK_DOWN_MAX_DURING = 0.5
MIN_NORM_EAR = 0.45
PRE_WINDOW = 15   # olaydan önce bakılan kare sayısı (30 fps'de 0.5 s)
PRE_SKIP = 3      # olaydan hemen önceki kareler atlanır: kapanma orada başlamış olabilir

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
    """Kare kare beslenir; her "göz kapalı görünüyor" olayı için ifade kararı verir.

    Kullanım (her karede, dedektör güncellendikten sonra):
        f.update(smile, down, norm_ear, in_episode)
        ... olay bir kırpma olarak bittiyse: f.verdict()
        ... göz tekrar açık durumdaysa: f.end_episode()
    """

    smile_t: float = SMILE_T
    look_down_t: float = LOOK_DOWN_T
    look_down_max_during: float = LOOK_DOWN_MAX_DURING
    min_norm_ear: float = MIN_NORM_EAR
    pre_window: int = PRE_WINDOW
    pre_skip: int = PRE_SKIP

    def __post_init__(self) -> None:
        self._recent: deque[tuple[float, float]] = deque(maxlen=self.pre_window)
        self.end_episode()

    def end_episode(self) -> None:
        """Olayı kapatır (göz tekrar açık durumuna dönünce çağrılır)."""
        self.pre_smile: float | None = None
        self.pre_down: float | None = None
        self.max_down = 0.0
        self.min_norm = math.inf

    def update(self, smile: float, down: float, norm_ear: float | None, in_episode: bool) -> None:
        """Bir kareyi işler. `in_episode`: göz bu karede kapalı/kapanıyor görünüyor mu."""
        if in_episode:
            if self.pre_smile is None:
                # Olayın ilk karesi: önceki karelerden "öncesi" skorları alınır.
                pre = list(self._recent)[: max(0, len(self._recent) - self.pre_skip)]
                self.pre_smile = sum(p[0] for p in pre) / len(pre) if pre else 0.0
                self.pre_down = sum(p[1] for p in pre) / len(pre) if pre else 0.0
            self.max_down = max(self.max_down, down)
            if norm_ear is not None and not math.isnan(norm_ear):
                self.min_norm = min(self.min_norm, norm_ear)
        self._recent.append((smile, down))

    def verdict(self) -> str | None:
        """Olay bir ifadeden kaynaklanıyorsa nedeni ("gulumseme" / "asagi_bakma"), değilse None."""
        if self.pre_smile is None or self.min_norm < self.min_norm_ear:
            return None  # olay yok ya da göz gerçekten kapandı
        if self.pre_smile >= self.smile_t:
            return "gulumseme"
        if self.pre_down >= self.look_down_t and self.max_down < self.look_down_max_during:
            return "asagi_bakma"
        return None
