"""Tahmin edilen ve etiketlenen kırpmaların eşleştirilmesi ve P/R/F1.

Bir kırpma bir ARALIKTIR (başlangıç-bitiş karesi). Etiketçinin "kırpma nerede
başlar" kararı ±birkaç kare öznel olduğundan, aralıklar `tol` kare genişletilip
çakışıyorsa eşleşme sayılır. Eşleştirme BİREBİRDİR: bir etiket en fazla bir
tahminle eşleşir; aynı kırpmayı iki kez sayan dedektör ikinci tahmin için FP alır.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

Interval = tuple[int, int]  # (start_frame, end_frame), ikisi de dahil


@dataclass
class MatchResult:
    """Eşleştirme sonucu sayıları ve eşleşen çiftler."""

    tp: int
    fp: int
    fn: int
    pairs: list[tuple[int, int]]  # (tahmin indeksi, etiket indeksi)

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


def _overlaps(a: Interval, b: Interval, tol: int) -> bool:
    """`a` ve `b` aralıkları `tol` kare toleransla çakışıyor mu?"""
    return a[0] <= b[1] + tol and b[0] <= a[1] + tol


def _center_dist(a: Interval, b: Interval) -> float:
    return abs((a[0] + a[1]) / 2 - (b[0] + b[1]) / 2)


def match_blinks(
    preds: Sequence[Interval],
    gts: Sequence[Interval],
    tol: int,
    ignore_gt: Sequence[bool] | None = None,
    valid_range: Interval | None = None,
) -> MatchResult:
    """Tahminleri etiketlerle birebir eşleştirir.

    Args:
        preds: Tahmin aralıkları.
        gts: Etiket aralıkları.
        tol: Tolerans (kare).
        ignore_gt: True olan etiketler "önemsiz" (ör. yarım kırpma): onlarla
            eşleşen tahmin FP sayılmaz, eşleşmeyen etiket de FN sayılmaz.
        valid_range: Yalnızca bu kare aralığı etiketlenmişse, dışında kalan
            tahminler yok sayılır (etiketsiz bölgede "yanlış" denemez).

    Returns:
        MatchResult.

    Yöntem: Tüm aday (tahmin, etiket) çiftleri merkezler arası uzaklığa göre
    sıralanır ve açgözlü (greedy) atanır. Kırpmalar zamanda seyrek ve
    sıralı olduğundan pratikte optimal (Macar algoritması) ile aynı sonucu verir.
    """
    ignore = list(ignore_gt) if ignore_gt is not None else [False] * len(gts)
    if valid_range is not None:
        lo, hi = valid_range
        pred_ids = [i for i, p in enumerate(preds) if _overlaps(p, (lo, hi), 0)]
    else:
        pred_ids = list(range(len(preds)))

    candidates = sorted(
        (_center_dist(preds[i], gts[j]), i, j)
        for i in pred_ids for j in range(len(gts)) if _overlaps(preds[i], gts[j], tol)
    )
    used_p: set[int] = set()
    used_g: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, i, j in candidates:
        if i in used_p or j in used_g:
            continue
        used_p.add(i)
        used_g.add(j)
        pairs.append((i, j))

    tp = sum(1 for _, j in pairs if not ignore[j])
    fp = len(pred_ids) - len(pairs)
    fn = sum(1 for j in range(len(gts)) if j not in used_g and not ignore[j])
    return MatchResult(tp=tp, fp=fp, fn=fn, pairs=sorted(pairs))


def interval_iou(a: Interval, b: Interval) -> float:
    """İki kare aralığının kesişim/birleşim oranı (uçlar dahil)."""
    inter = min(a[1], b[1]) - max(a[0], b[0]) + 1
    if inter <= 0:
        return 0.0
    union = (a[1] - a[0] + 1) + (b[1] - b[0] + 1) - inter
    return inter / union


def match_blinks_iou(
    preds: Sequence[Interval],
    gts: Sequence[Interval],
    min_iou: float = 0.2,
    valid_range: Interval | None = None,
) -> MatchResult:
    """Soukupová (2016) tez/teknik rapor protokolü (makaleyle kıyas için).

    Kaynak: T. Soukupová, "Eye Blink Detection Using Facial Landmarks", CTU-CMP-2016-05,
    Bölüm 5.2 (Fogelton & Benesova'yı izler). Tablo 5.1'deki Eyeblink8 sayıları bu
    protokolle hesaplanmıştır:
      - IoU'su %20'nin üzerinde olan (tahmin, etiket) çiftleri bulunur,
      - IoU'ya göre azalan sırada açgözlü ve BİREBİR eşleştirilir,
      - eşleşen çift sayısı TP, eşleşmeyen etiket FN, eşleşmeyen tahmin FP'dir.
    Bizim ana protokolümüzden farkı: tolerans yok ve çakışma ORANI isteniyor. Dedektörümüz
    yalnızca eşik altı kareleri raporladığı (etiket ise kapanma başından açılma sonuna
    kadar sürdüğü) için kısa tespitler bu ölçütte daha sık eşleşemez.
    """
    if valid_range is not None:
        lo, hi = valid_range
        pred_ids = [i for i, p in enumerate(preds) if _overlaps(p, (lo, hi), 0)]
    else:
        pred_ids = list(range(len(preds)))
    candidates = sorted(
        ((iou, i, j) for i in pred_ids for j in range(len(gts))
         if (iou := interval_iou(preds[i], gts[j])) > min_iou),
        key=lambda c: -c[0],
    )
    used_p: set[int] = set()
    used_g: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, i, j in candidates:
        if i in used_p or j in used_g:
            continue
        used_p.add(i)
        used_g.add(j)
        pairs.append((i, j))
    return MatchResult(tp=len(pairs), fp=len(pred_ids) - len(pairs), fn=len(gts) - len(pairs),
                       pairs=sorted(pairs))
