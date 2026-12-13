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


def test_smile_vetoes_even_if_eye_closes():
    f = ExpressionFilter()
    f.observe(0.9, 0.0, 0.2)
    assert f.verdict() == "gulumseme"


def test_look_down_vetoes_only_if_eye_not_really_closed():
    f = ExpressionFilter()
    for norm in (0.7, 0.55, 0.6):          # aşağı bakış: EAR yarıya iner, sıfıra inmez
        f.observe(0.0, 0.6, norm)
    assert f.verdict() == "asagi_bakma"
    f.reset()
    for norm in (0.6, 0.2, 0.7):          # gerçek kırpma: eyeLookDown yükselse de göz tam kapanır
        f.observe(0.0, 0.5, norm)
    assert f.verdict() is None


def test_normal_blink_passes_and_reset():
    f = ExpressionFilter()
    f.observe(0.1, 0.1, 0.15)
    assert f.verdict() is None
    f.observe(0.9, 0.0, 0.2)
    f.reset()
    assert f.verdict() is None and math.isinf(f.min_norm_ear)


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
