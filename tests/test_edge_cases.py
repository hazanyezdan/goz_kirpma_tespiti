"""Kenar durum testleri: EAR, durum makinesi, kalibrasyon, ayar değişimi (retune), etiket CSV'si.

Hepsi sentetik veriyle çalışır; model ya da video gerekmez.
"""

from __future__ import annotations

import io
import math
from dataclasses import replace

import numpy as np
import pytest

from blink.calibration import Calibrator, robust_open_eye_ear
from blink.config import DetectorConfig
from blink.detector import MAX_CALIB_BUFFER_S, BlinkDetector, BlinkStateMachine, EyeState, detect_blinks
from blink.ear import ear_both_eyes, eye_aspect_ratio
from blink.labels import LabelError, read_labels

O, C = 0.30, 0.10


def run_sm(seq, fps=30.0, n=2, thr=0.2, **kw):
    sm = BlinkStateMachine(thr, consec_frames=n, **kw)
    out = [b for i, e in enumerate(seq) if (b := sm.update(e, i, i / fps))]
    return sm, out


# --- EAR ---------------------------------------------------------------------------

def test_ear_all_points_identical_is_nan():
    assert math.isnan(eye_aspect_ratio(np.zeros((6, 2))))


def test_ear_accepts_lists_and_ints():
    eye = [[0, 0], [1, 1], [2, 1], [3, 0], [2, -1], [1, -1]]
    assert eye_aspect_ratio(eye) == pytest.approx(4 / 6)


def test_ear_one_degenerate_eye_uses_other():
    lm = np.zeros((478, 3))
    from blink.config import LEFT_EYE_IDX
    for p, (x, y) in zip(LEFT_EYE_IDX, [(0, 0), (1, 1), (2, 1), (3, 0), (2, -1), (1, -1)]):
        lm[p, :2] = (x, y)
    left, right, mean = ear_both_eyes(lm)
    assert math.isnan(right)
    assert mean == pytest.approx(left)


def test_ear_both_degenerate_mean_is_nan():
    assert math.isnan(ear_both_eyes(np.zeros((478, 3)))[2])


# --- durum makinesi ------------------------------------------------------------------

def test_flicker_around_threshold_is_not_counted():
    # Eşik çevresinde tek karelik iniş-çıkışlar (landmark titremesi): hiçbiri kırpma değil.
    sm, blinks = run_sm([O, C, O, C, O, C, O, C, O] * 3)
    assert blinks == []
    assert sm.short_rejected == 12


def test_long_closure_counted_once_and_flagged():
    sm, blinks = run_sm([O] * 5 + [C] * 45 + [O] * 5)   # 1.5 s kapalı
    assert len(blinks) == 1
    assert blinks[0].long_closure
    assert blinks[0].duration == pytest.approx(1.5)


def test_long_closure_active_only_while_closed():
    sm = BlinkStateMachine(0.2, 2, long_closure_s=0.4)
    for i in range(20):
        sm.update(C, i, i / 30)
    assert sm.long_closure_active
    sm.update(O, 20, 20 / 30)
    assert not sm.long_closure_active


def test_face_lost_mid_blink_short_gap_counts():
    # Kırpmanın ortasında 3 kare (0.1 s) yüz kayboluyor: kırpma yine bir kez sayılır.
    _, blinks = run_sm([O] * 5 + [C, C, None, None, None, C] + [O] * 5)
    assert len(blinks) == 1
    assert blinks[0].end_frame == 10


def test_face_lost_mid_blink_then_returns_open_is_not_double_counted():
    seq = [O] * 5 + [C, C] + [math.nan] * 30 + [O] * 5 + [C, C, C] + [O] * 5
    _, blinks = run_sm(seq)
    assert len(blinks) == 1          # ilki iptal (1 s yüz yok), ikincisi sayılır
    assert blinks[0].start_frame == 42


def test_low_fps_15_n2_still_counts_blink():
    # 15 fps'te 130 ms'lik kırpma yalnızca 2 kare sürer: N=2 ile sayılmalı.
    _, blinks = run_sm([O] * 5 + [C, C] + [O] * 5, fps=15.0)
    assert len(blinks) == 1
    assert blinks[0].duration == pytest.approx(2 / 15, abs=0.02)


def test_detect_blinks_handles_nan_and_none():
    ears = [O] * 10 + [C] * 3 + [float("nan")] * 2 + [O] * 10
    blinks = detect_blinks(ears, 30.0, DetectorConfig(threshold_mode="fixed", fixed_threshold=0.2))
    assert len(blinks) == 1


def test_never_reopening_closure_not_counted():
    sm, blinks = run_sm([O] * 5 + [C] * 10)
    assert blinks == [] and sm.state == EyeState.CLOSED


# --- kalibrasyon ---------------------------------------------------------------------

def test_robust_ear_all_nan():
    assert math.isnan(robust_open_eye_ear([math.nan, math.nan]))


def test_calibration_window_starts_when_face_appears():
    cal = Calibrator(seconds=3.0)
    for i in range(90):                      # 3 s boyunca yüz yok
        assert not cal.update(None, i / 30)
    assert cal.progress == 0.0
    done_at = next(i for i in range(90, 300) if cal.update(O, i / 30))
    assert (done_at - 90) / 30 == pytest.approx(3.0, abs=0.05)
    assert cal.n_samples >= 90


def test_calibration_waits_for_min_samples():
    cal = Calibrator(seconds=1.0, min_samples=10)
    cal.update(O, 0.0)
    for i in range(1, 100):                  # yüz neredeyse hiç görünmüyor
        assert not cal.update(None, i / 30)
    for i in range(100, 109):
        cal.update(O, i / 30)
    assert cal.done


def test_blinks_inside_calibration_window_counted_and_threshold_unbiased():
    cfg = DetectorConfig()                   # kalibre, 3 s, oran 0.70
    seq = ([O] * 20 + [C] * 4) * 4 + [O] * 60     # ilk 3 s içinde 4 kırpma
    blinks = detect_blinks(seq, 30.0, cfg)
    assert len(blinks) == 4
    det = BlinkDetector(cfg)
    for i, e in enumerate(seq):
        det.update(e, i, i / 30)
    assert det.open_ear == pytest.approx(O)  # kırpma kareleri kırpılmış ortalamada atılır
    assert det.threshold == pytest.approx(0.70 * O)


def test_calibration_buffer_is_bounded_without_face():
    det = BlinkDetector(DetectorConfig())
    for i in range(30 * 120):                # 2 dk boş oda
        det.update(None, i, i / 30)
    assert len(det._buffer) == 0
    det.update(O, 0, 120.0)                  # yüz bir kez görüldü, sonra yine yok
    for i in range(30 * 100):
        det.update(None, i, 120 + i / 30)
    span = det._buffer[-1][2] - det._buffer[0][2]
    assert span <= MAX_CALIB_BUFFER_S


def test_late_face_video_calibrates_on_full_window():
    seq = [None] * 60 + [O] * 200 + [C] * 4 + [O] * 30
    det = BlinkDetector(DetectorConfig())
    for i, e in enumerate(seq):
        det.update(e, i, i / 30)
    assert not det.calibrating
    assert len(det.blinks) == 1


# --- ayar değişimi (retune) sayacı korur ------------------------------------------------

def _feed(det, seq, start=0):
    for i, e in enumerate(seq, start):
        det.update(e, i, i / 30)
    return start + len(seq)


def test_retune_ratio_keeps_count_and_updates_threshold():
    det = BlinkDetector(DetectorConfig())
    k = _feed(det, [O] * 100 + ([C] * 3 + [O] * 20) * 3)
    assert det.blink_count == 3
    assert not det.retune(replace(det.cfg, threshold_ratio=0.5))
    assert det.blink_count == 3
    assert det.threshold == pytest.approx(0.5 * O)
    _feed(det, [C] * 3 + [O] * 10, k)
    assert det.blink_count == 4


def test_retune_n_and_long_closure():
    det = BlinkDetector(DetectorConfig(threshold_mode="fixed"))
    det.retune(replace(det.cfg, consec_frames=5, long_closure_s=1.0))
    assert det.sm.consec_frames == 5 and det.sm.long_closure_s == 1.0
    _feed(det, [O] * 5 + [C] * 3 + [O] * 5)
    assert det.blink_count == 0               # N=5'ten kısa
    assert det.sm.short_rejected == 1


def test_retune_to_fixed_and_back_to_calibrated():
    det = BlinkDetector(DetectorConfig())
    k = _feed(det, [O] * 100 + [C] * 3 + [O] * 10)
    assert det.retune(replace(det.cfg, threshold_mode="fixed", fixed_threshold=0.15)) is False
    assert det.threshold == 0.15 and det.blink_count == 1
    assert det.retune(replace(det.cfg, threshold_mode="calibrated")) is True
    assert det.calibrating and det.blink_count == 1
    _feed(det, [O] * 100 + [C] * 3 + [O] * 10, k)
    assert det.blink_count == 2


def test_retune_during_calibration_changes_window():
    det = BlinkDetector(DetectorConfig())
    _feed(det, [O] * 10)
    det.retune(replace(det.cfg, calib_seconds=1.0, threshold_ratio=0.6))
    _feed(det, [O] * 30, 10)
    assert not det.calibrating
    assert det.threshold == pytest.approx(0.6 * O)


def test_retune_to_fixed_while_calibrating_keeps_short_counter():
    det = BlinkDetector(DetectorConfig(threshold_mode="fixed"))
    _feed(det, [O, C, O])
    det.retune(replace(det.cfg, threshold_mode="calibrated"))
    det.retune(replace(det.cfg, threshold_mode="fixed"))
    assert det.sm.short_rejected == 1


# --- etiket CSV'si ---------------------------------------------------------------------

def _csv(text: str, bom: bool = False):
    return io.BytesIO(("﻿" if bom else "").encode() + text.encode("utf-8"))


def test_labels_comma_and_semicolon():
    a = read_labels(_csv("blink_id,start_frame,end_frame\n1,10,14\n2,40,44\n"))
    b = read_labels(_csv("blink_id;start_frame;end_frame\n1;10;14\n2;40;44\n", bom=True))
    assert a.equals(b)
    assert a.start_frame.tolist() == [10, 40]


def test_labels_without_blink_id_are_numbered_and_sorted():
    df = read_labels(_csv("Start_Frame, End_Frame\n40,44\n10,14\n"))
    assert df.start_frame.tolist() == [10, 40]
    assert set(df.blink_id) == {1, 2}


def test_labels_blank_rows_ignored():
    df = read_labels(_csv("start_frame,end_frame\n1,3\n,\n5,8\n"))
    assert len(df) == 2


@pytest.mark.parametrize("text, msg", [
    ("", "boş"),
    ("a,b\n1,2\n", "Eksik sütun"),
    ("start_frame,end_frame\n1,2\n1,abc\n", "3. satır"),
    ("start_frame,end_frame\n1,2\n1.5,3\n", "tam sayı"),
    ("start_frame,end_frame\n-1,2\n", "negatif"),
    ("start_frame,end_frame\n1,2\n9,3\n", "büyük"),
])
def test_labels_invalid(text, msg):
    with pytest.raises(LabelError, match=msg):
        read_labels(_csv(text))


def test_labels_from_path(tmp_path):
    p = tmp_path / "etiket_ğüş.csv"
    p.write_text("start_frame,end_frame\n3,5\n", encoding="utf-8")
    assert read_labels(p).end_frame.tolist() == [5]
