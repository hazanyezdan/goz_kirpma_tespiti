"""İfade filtresi: gülümseme ve aşağı bakmadan doğan yanlış alarmları bastırır.

Eyeblink8 hata analizinde (scripts/analyze_errors.py) yanlış alarmların ~%87'si
iki durumdan geliyordu:
  - Gülümseme: yanaklar alt kapağı iter, göz kısılır, EAR eşiğin altına iner.
  - Aşağı bakma: üst kapak iner, göz açık olduğu hâlde EAR düşer.
MediaPipe FaceLandmarker'ın ifade (blendshape) skorları bu iki durumu ölçer.

Gözün kapalı göründüğü her "olay" (EAR eşiğin altına inip tekrar çıkana kadar) için
karar verilir. Normalize EAR = EAR / kişinin açık göz EAR'ı (göz ne kadar kapandı).

  Gülümseme  : olaydan hemen önce YA DA olay sırasında mouthSmile ≥ 0.5
               ve göz tam kapanmadı (en düşük normalize EAR ≥ 0.35; sadece kısıldı).
               Olay sırası da sayılır: isteyerek gülümseyince gülümseme ile göz
               kısılması aynı anda başlar.
  Aşağı bakma: göz yarı açık kaldı (en düşük normalize EAR ≥ 0.45) ve
                 a) olaydan önce eyeLookDown ≥ 0.3 ve olay sırasında < 0.5 ya da olay uzun, veya
                 b) olay uzun (≥ 0.4 s) ve olay sırasında eyeLookDown ≥ 0.3
               (b) bakışı aşağıda tutma durumudur: göz yarı açık kalarak uzun süre "kapalı"
               görünür. Gerçek kırpma kısa sürer ve göz tam kapanır; Eyeblink8'de bu kural
               hiçbir gerçek kırpmayı elemedi.

NEDEN olay sırasındaki eyeLookDown tek başına yetmiyor: gerçek kırpmada kapak inince
model bunu aşağı bakış sanır, skor gerçek kırpmada daha yüksektir (medyan 0.69'a karşı
0.44). Bu yüzden kısa olaylarda "öncesi" skoru, uzun olaylarda gözün yarı açık kalması aranır.

Uzun kapanma (yorgunluk) uyarısı da aynı kararla bastırılır; göz gerçekten kapanırsa
(normalize EAR < 0.45) uyarı verilir.

Eyeblink8'de (varsayılan dedektör, 383 doğru / 55 yanlış tespit) 55 yanlış alarmın 36'sını
kaldırıp 5 gerçek kırpmayı kaybediyor (F1 0.905 → 0.939). Eşikler aynı veride seçildiği
için bu iyimserdir. Eşikler kişi-dışarıda-bırak (LOSO) içinde seçilince F1 0.905 → 0.917
(scripts/evaluate_expression_filter.py; bir kişide düşüyor). Filtre isteğe bağlıdır ve
varsayılan olarak kapalıdır.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

SMILE_T = 0.5
SMILE_MIN_NORM = 0.35
LOOK_DOWN_T = 0.3
LOOK_DOWN_MAX_DURING = 0.5
DOWN_MIN_NORM = 0.45
HELD_S = 0.4      # bu süreden uzun olay "ifadeyi tutma"dır (kırpma bu kadar sürmez)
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
        f.update(smile, down, norm_ear, in_episode, t)
        ... olay bir kırpma olarak bittiyse ya da uzun kapanma uyarısı verilecekse: f.verdict()
        ... göz tekrar açık durumdaysa: f.end_episode()
    """

    smile_t: float = SMILE_T
    smile_min_norm: float = SMILE_MIN_NORM
    look_down_t: float = LOOK_DOWN_T
    look_down_max_during: float = LOOK_DOWN_MAX_DURING
    down_min_norm: float = DOWN_MIN_NORM
    held_s: float = HELD_S
    pre_window: int = PRE_WINDOW
    pre_skip: int = PRE_SKIP

    def __post_init__(self) -> None:
        self._recent: deque[tuple[float, float]] = deque(maxlen=self.pre_window)
        self.end_episode()

    def end_episode(self) -> None:
        """Olayı kapatır (göz tekrar açık durumuna dönünce çağrılır)."""
        self.pre_smile: float | None = None
        self.pre_down: float | None = None
        self.max_smile = 0.0
        self.max_down = 0.0
        self.min_norm = math.inf
        self.t_start = self.t_last = 0.0

    @property
    def duration(self) -> float:
        """Olayın şu ana kadarki süresi (s)."""
        return self.t_last - self.t_start if self.pre_smile is not None else 0.0

    def update(self, smile: float, down: float, norm_ear: float | None, in_episode: bool,
               t: float = 0.0) -> None:
        """Bir kareyi işler. `in_episode`: göz bu karede kapalı/kapanıyor görünüyor mu."""
        if in_episode:
            if self.pre_smile is None:
                # Olayın ilk karesi: önceki karelerden "öncesi" skorları alınır.
                pre = list(self._recent)[: max(0, len(self._recent) - self.pre_skip)]
                self.pre_smile = sum(p[0] for p in pre) / len(pre) if pre else 0.0
                self.pre_down = sum(p[1] for p in pre) / len(pre) if pre else 0.0
                self.t_start = t
            self.t_last = t
            self.max_smile = max(self.max_smile, smile)
            self.max_down = max(self.max_down, down)
            if norm_ear is not None and not math.isnan(norm_ear):
                self.min_norm = min(self.min_norm, norm_ear)
        self._recent.append((smile, down))

    def verdict(self) -> str | None:
        """Olay bir ifadeden kaynaklanıyorsa nedeni ("gulumseme" / "asagi_bakma"), değilse None."""
        if self.pre_smile is None:
            return None  # olay yok
        if max(self.pre_smile, self.max_smile) >= self.smile_t and self.min_norm >= self.smile_min_norm:
            return "gulumseme"
        if self.min_norm >= self.down_min_norm:
            held = self.duration >= self.held_s
            if self.pre_down >= self.look_down_t and (self.max_down < self.look_down_max_during or held):
                return "asagi_bakma"
            if held and self.max_down >= self.look_down_t:
                return "asagi_bakma"
        return None
