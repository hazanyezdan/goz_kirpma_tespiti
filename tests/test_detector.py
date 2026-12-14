"""Durum makinesi ve dedektör testleri (sentetik EAR dizileriyle)."""

import pytest

from blink.calibration import Calibrator, robust_open_eye_ear
from blink.config import DetectorConfig
from blink.detector import BlinkStateMachine, EyeState, detect_blinks

O, C = 0.30, 0.10  # açık / kapalı EAR
FPS = 30.0


def run_sm(seq, n=2, thr=0.2, **kw):
    sm = BlinkStateMachine(thr, consec_frames=n, **kw)
    blinks = []
    for i, e in enumerate(seq):
        b = sm.update(e, i, i / FPS)
        if b:
            blinks.append(b)
    return sm, blinks


def test_single_blink_counted_once():
    sm, blinks = run_sm([O] * 5 + [C] * 3 + [O] * 5)
    assert len(blinks) == 1
    assert (blinks[0].start_frame, blinks[0].end_frame) == (5, 7)
    assert blinks[0].duration == pytest.approx(3 / FPS)
    assert sm.state == EyeState.OPEN


def test_short_dip_below_n_is_ignored():
    # Tek karelik düşüş N=2 ile gürültü sayılmalı.
    _, blinks = run_sm([O] * 5 + [C] + [O] * 5, n=2)
    assert blinks == []


def test_exactly_n_frames_counts():
    _, blinks = run_sm([O, C, C, O], n=2)
    assert len(blinks) == 1


def test_n_equals_one_counts_single_frame():
    _, blinks = run_sm([O, C, O], n=1)
    assert len(blinks) == 1


def test_state_transitions():
    sm = BlinkStateMachine(0.2, consec_frames=3)
    states = []
    for i, e in enumerate([O, C, C, C, O]):
        sm.update(e, i, i / FPS)
        states.append(sm.state)
    assert states == [EyeState.OPEN, EyeState.CLOSING, EyeState.CLOSING, EyeState.CLOSED, EyeState.OPEN]


def test_multiple_blinks():
    seq = ([O] * 10 + [C] * 3) * 4 + [O] * 5
    _, blinks = run_sm(seq)
    assert [b.blink_id for b in blinks] == [1, 2, 3, 4]


def test_no_blink_if_never_reopens():
    _, blinks = run_sm([O] * 3 + [C] * 10)
    assert blinks == []


def test_long_closure_flag():
    # 15 kare @30fps = 0.5 s > 0.4 s
    sm = BlinkStateMachine(0.2, consec_frames=2, long_closure_s=0.4)
    alerts = []
    seq = [O] * 3 + [C] * 15 + [O] * 3
    blinks = []
    for i, e in enumerate(seq):
        b = sm.update(e, i, i / FPS)
        alerts.append(sm.long_closure_active)
        if b:
            blinks.append(b)
    assert blinks[0].long_closure
    assert any(alerts)
    # Normal kırpma uzun kapanma sayılmamalı
    _, short = run_sm([O, C, C, C, O])
    assert not short[0].long_closure


def test_missing_face_short_gap_keeps_blink():
    # Kapalıyken 2 kare yüz kaybı (< 0.5 s): kırpma korunur.
    _, blinks = run_sm([O, C, C, None, None, C, O])
    assert len(blinks) == 1
    assert (blinks[0].start_frame, blinks[0].end_frame) == (1, 5)


def test_missing_face_long_gap_cancels_blink():
    # Kapalıyken 1 s yüz kaybı: yarım kırpma iptal, sahte kırpma yok.
    _, blinks = run_sm([O, C, C] + [None] * 30 + [O] * 3)
    assert blinks == []


def test_nan_treated_as_missing():
    _, blinks = run_sm([O, float("nan"), O, C, C, O])
    assert len(blinks) == 1


def test_invalid_n_raises():
    with pytest.raises(ValueError):
        BlinkStateMachine(0.2, consec_frames=0)


# --- Kalibrasyon -----------------------------------------------------------


def test_robust_open_eye_ignores_blinks_and_nan():
    samples = [0.30] * 80 + [0.05] * 10 + [float("nan")] * 5
    assert robust_open_eye_ear(samples, trim_percent=20) == pytest.approx(0.30)


def test_calibrator_threshold_ratio():
    cal = Calibrator(seconds=1.0, ratio=0.75)
    done_at = None
    for i in range(60):
        if cal.update(0.32, i / FPS):
            done_at = i
            break
    assert done_at == 30
    assert cal.threshold == pytest.approx(0.24)


def test_calibrated_detector_catches_blink_during_calibration():
    # Kalibrasyon (1 s) içinde yapılan kırpma da tampon sayesinde yakalanmalı.
    cfg = DetectorConfig(threshold_mode="calibrated", calib_seconds=1.0, threshold_ratio=0.75)
    seq = [O] * 10 + [C] * 3 + [O] * 60 + [C] * 3 + [O] * 5
    blinks = detect_blinks(seq, FPS, cfg)
    assert [b.start_frame for b in blinks] == [10, 73]


def test_calibration_adapts_to_small_eyes():
    # Açık EAR'ı 0.18 olan biri: sabit 0.21 eşik sürekli "kapalı" der,
    # kalibre eşik (0.135) ise kırpmayı doğru bulur.
    small_open, small_closed = 0.18, 0.06
    seq = [small_open] * 100 + [small_closed] * 3 + [small_open] * 10
    fixed = detect_blinks(seq, FPS, DetectorConfig(threshold_mode="fixed", fixed_threshold=0.21))
    calib = detect_blinks(seq, FPS, DetectorConfig(threshold_mode="calibrated", calib_seconds=1.0))
    assert len(fixed) == 0
    assert len(calib) == 1


def test_short_video_finalize_calibrates():
    cfg = DetectorConfig(threshold_mode="calibrated", calib_seconds=3.0)
    seq = [O] * 20 + [C] * 3 + [O] * 10  # ~1.1 s, kalibrasyon süresinden kısa
    assert len(detect_blinks(seq, FPS, cfg)) == 1


def _feed(det, seq, start=0):
    for i, e in enumerate(seq, start):
        det.update(e, i, i / FPS)
    return start + len(seq)


def test_reset_counts_keeps_threshold():
    from blink.detector import BlinkDetector

    det = BlinkDetector(DetectorConfig(calib_seconds=1.0))
    k = _feed(det, [O] * 40 + [C] * 3 + [O] * 5)
    thr = det.threshold
    assert det.blink_count == 1
    det.reset_counts()
    assert det.blink_count == 0 and det.threshold == thr
    _feed(det, [C] * 3 + [O] * 5, k)
    assert det.blink_count == 1


def test_restart_calibration_learns_new_threshold():
    from blink.detector import BlinkDetector

    det = BlinkDetector(DetectorConfig(calib_seconds=1.0, threshold_ratio=0.5))
    k = _feed(det, [0.30] * 40)
    assert det.threshold == pytest.approx(0.15)
    det.restart_calibration()
    assert det.calibrating
    _feed(det, [0.20] * 40, k)
    assert det.threshold == pytest.approx(0.10)
