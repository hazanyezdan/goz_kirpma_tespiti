"""İfade filtresi (gülümseme / aşağı bakma) ve kırpma geri alma testleri."""

import math

import pytest

from blink.config import DetectorConfig
from blink.detector import BlinkDetector
from blink.expression import ExpressionFilter, expression_scores


def test_scores_average_both_sides():
    bs = {"mouthSmileLeft": 0.8, "mouthSmileRight": 0.6, "eyeLookDownLeft": 0.2, "eyeLookDownRight": 0.4}
    assert expression_scores(bs) == pytest.approx((0.7, 0.3))
    assert expression_scores(None) == (0.0, 0.0)


def _episode(f, pre, during, fps=30.0):
    """pre: olay öncesi (smile, down) kareleri; during: olay içi (smile, down, norm_ear) kareleri."""
    i = 0
    for sm, dn in pre:
        f.update(sm, dn, None, in_episode=False, t=i / fps)
        i += 1
    for sm, dn, n in during:
        f.update(sm, dn, n, in_episode=True, t=i / fps)
        i += 1
    return f.verdict()


def test_smile_before_closure_is_vetoed():
    f = ExpressionFilter()
    assert _episode(f, [(0.9, 0.1)] * 15, [(0.95, 0.1, 0.6)] * 4) == "gulumseme"


def test_smile_starting_together_with_squint_is_vetoed():
    # İsteyerek gülümseme: öncesi nötr, gülümseme ile göz kısılması aynı anda başlıyor.
    f = ExpressionFilter()
    assert _episode(f, [(0.0, 0.1)] * 15, [(0.7, 0.1, 0.6), (0.9, 0.1, 0.5), (0.95, 0.1, 0.5)]) == "gulumseme"


def test_real_blink_while_smiling_is_kept():
    # Gülümserken gerçek kırpma: göz tam kapanır (normalize EAR 0.2) -> sayılır.
    f = ExpressionFilter()
    assert _episode(f, [(0.9, 0.1)] * 15, [(0.95, 0.1, 0.6), (0.95, 0.1, 0.2), (0.95, 0.1, 0.5)]) is None


def test_short_look_down_vetoed_but_blink_with_high_lookdown_kept():
    f = ExpressionFilter()
    # Kısa aşağı bakış: öncesinde de eyeLookDown yüksek, göz yarı kapalı, olayda skor orta.
    assert _episode(f, [(0.0, 0.4)] * 15, [(0.0, 0.45, 0.6)] * 6) == "asagi_bakma"
    f.end_episode()
    # Sığ ama gerçek ve kısa kırpma: kapak inince eyeLookDown çok yükselir (≥ 0.5) -> sayılır.
    assert _episode(f, [(0.0, 0.4)] * 15, [(0.0, 0.7, 0.5)] * 3) is None


def test_held_look_down_is_vetoed():
    # Bakışı aşağıda tutma: öncesi nötr, göz yarı açık, 0.5 s sürüyor, eyeLookDown yüksek.
    f = ExpressionFilter()
    assert _episode(f, [(0.0, 0.05)] * 15, [(0.0, 0.7, 0.6)] * 15) == "asagi_bakma"


def test_real_long_closure_is_not_vetoed():
    # Yorgunluk: göz gerçekten kapanıyor (normalize EAR 0.1); eyeLookDown yüksek olsa da uyarı kalmalı.
    f = ExpressionFilter()
    assert _episode(f, [(0.0, 0.05)] * 15, [(0.0, 0.8, 0.1)] * 30) is None


def test_neutral_short_blink_passes():
    f = ExpressionFilter()
    assert _episode(f, [(0.0, 0.1)] * 15, [(0.0, 0.6, 0.5), (0.0, 0.7, 0.15), (0.0, 0.6, 0.5)]) is None


def test_pre_window_skips_last_frames_and_end_episode_resets():
    f = ExpressionFilter()
    # Son 3 kare (kapanmanın başı) "öncesi" sayılmaz: yalnızca onlar yüksekse ve olay kısaysa karar yok.
    assert _episode(f, [(0.0, 0.0)] * 12 + [(0.0, 0.4)] * 3, [(0.0, 0.4, 0.6)] * 3) is None
    f.end_episode()
    assert f.verdict() is None and math.isinf(f.min_norm)


def test_discard_updates_counts_and_ids():
    fps = 30.0
    det = BlinkDetector(DetectorConfig(threshold_mode="fixed", fixed_threshold=0.2, consec_frames=2))
    seq = ([0.3] * 30 + [0.1] * 4) * 3 + [0.3] * 30
    blinks = []
    for i, e in enumerate(seq):
        blinks += det.update(e, i, i / fps)
    assert det.blink_count == 3
    det.discard(blinks[1])
    assert det.blink_count == 2
    assert [b.blink_id for b in det.blinks] == [1, 2]
    assert det.sm.blink_count == 2
    det.discard(blinks[1])  # ikinci kez: etkisiz
    assert det.blink_count == 2


def test_short_closures_below_n_are_reported():
    # N=3: 2 karelik kapanma sayılmaz ama "kısa kapanma" olarak raporlanır; 4 karelik sayılır.
    fps = 30.0
    det = BlinkDetector(DetectorConfig(threshold_mode="fixed", fixed_threshold=0.2, consec_frames=3))
    seq = [0.3] * 20 + [0.1] * 2 + [0.3] * 20 + [0.1] * 4 + [0.3] * 5
    for i, e in enumerate(seq):
        det.update(e, i, i / fps)
    assert det.blink_count == 1
    assert det.sm.short_rejected == 1 and det.sm.last_short[1] == 2
    assert det.sm.last_blink_frames == 4
    det.reset_counts()
    assert det.sm.short_rejected == 0 and det.sm.last_short is None
