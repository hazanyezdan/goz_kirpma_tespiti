"""Canlı kamera motoru (app.LiveEngine) testleri.

MediaPipe ve gerçek kamera kullanılmaz: FrameProcessor yerine kareden EAR okuyan
sahte bir işlemci konur (karenin piksel değeri / 100 = EAR) ve saat elle ilerletilir.

Kontrol edilenler:
  - Sayaç tek kaynaktan okunur: paneldeki sayı (snapshot) her karede dedektörün
    sayısıyla aynıdır. (Görüntü üstünde artık sayı yok; yalnızca EAR / Durum var.)
  - Aynı anda iki akış gelirse yalnızca biri sayar (çift sayım yok).
  - "Sayacı sıfırla" ve "Kalibrasyonu yeniden başlat" sayacı sıfırlar.
  - Ayar değişince (eşik, N, filtre, yöntem) motor çökmez.
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import blink.pipeline as pipeline_mod  # noqa: E402
from blink.config import DetectorConfig  # noqa: E402
from blink.video import FrameInfo  # noqa: E402

OPEN, CLOSED = 30, 5          # piksel değeri -> EAR 0.30 / 0.05
FPS = 30.0


def _load_app():
    if "app" in sys.modules:
        return sys.modules["app"]
    spec = importlib.util.spec_from_file_location("app", ROOT / "app.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["app"] = mod      # dataclass'lar modülü sys.modules'ta arar
    spec.loader.exec_module(mod)
    return mod


class FakeProcessor:
    """FrameProcessor yerine: EAR karenin ilk pikselinden okunur, yüz noktası yok."""

    def __init__(self, *args, **kwargs) -> None:
        pass

    def process(self, frame, idx, t) -> FrameInfo:
        ear = float(frame[0, 0, 0]) / 100.0
        return FrameInfo(idx, t, None, ear, ear, ear, haar_score=1.0 if ear > 0.15 else 0.0)

    def close(self) -> None:
        pass


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def env(monkeypatch):
    app = _load_app()
    monkeypatch.setattr(pipeline_mod, "FrameProcessor", FakeProcessor)
    clock = Clock()
    monkeypatch.setattr(app.time, "monotonic", clock)
    return app, clock


def frame(val: int) -> np.ndarray:
    return np.full((120, 160, 3), val, dtype=np.uint8)


def feed(engine, clock, vals, source=None, check=None) -> list[np.ndarray]:
    out = []
    for v in vals:
        clock.t += 1 / FPS
        out.append(engine.process(frame(v), source=source))
        if check:
            check()
    return out


def blinks(n: int, closed_frames: int = 4, open_frames: int = 20) -> list[int]:
    return ([OPEN] * open_frames + [CLOSED] * closed_frames) * n + [OPEN] * open_frames


FIXED = DetectorConfig(threshold_mode="fixed", fixed_threshold=0.16)
CALIB = DetectorConfig(threshold_mode="calibrated", calib_seconds=1.0)


def assert_in_sync(engine) -> None:
    snap = engine.snapshot()
    assert engine.error is None, engine.error
    assert snap.blinks == engine.pipe.det.blink_count == len(engine.pipe.det.blinks)


def test_panel_count_equals_detector_every_frame(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=True)
    feed(eng, clock, blinks(5), check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 5


def test_two_streams_do_not_double_count(env):
    """Eski ve yeni WebRTC işleyicisi aynı anda kare gönderse bile tek sayaç artar."""
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    a, b = object(), object()
    for v in blinks(4):
        clock.t += 1 / FPS
        eng.process(frame(v), source=a)
        raw = frame(v)
        out_b = eng.process(raw, source=b)        # sahibi olmayan akış: işlenmeden döner
        assert out_b is raw
        assert_in_sync(eng)
    assert eng.snapshot().blinks == 4


def test_new_stream_takes_over_after_old_stops(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    a, b = object(), object()
    feed(eng, clock, blinks(3), source=a)
    assert eng.snapshot().blinks == 3
    eng.release(a)                                  # kamera durduruldu
    feed(eng, clock, blinks(2), source=b, check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 2               # yeni akış temiz başlar


def test_reset_zeroes_counter_and_keeps_threshold(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(CALIB, "EAR", mirror=True)
    feed(eng, clock, [OPEN] * 40 + blinks(3))
    snap = eng.snapshot()
    assert not snap.calibrating and snap.blinks == 3
    thr = snap.threshold
    eng.command("reset")
    feed(eng, clock, [OPEN], check=lambda: assert_in_sync(eng))
    snap = eng.snapshot()
    assert snap.blinks == 0 and snap.short_rejected == 0
    assert not snap.calibrating and snap.threshold == pytest.approx(thr)
    feed(eng, clock, blinks(2), check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 2


def test_recalibrate_zeroes_counter_and_restarts_calibration(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(CALIB, "EAR", mirror=True)
    feed(eng, clock, [OPEN] * 40 + blinks(3))
    assert eng.snapshot().blinks == 3
    eng.command("recalibrate")
    feed(eng, clock, [OPEN], check=lambda: assert_in_sync(eng))
    snap = eng.snapshot()
    assert snap.blinks == 0 and snap.calibrating
    feed(eng, clock, [OPEN] * 40 + blinks(2), check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 2


def test_short_closures_are_counted_separately(env):
    """N'den kısa kapanma sayılmaz; 'sayılmadı' sayacına düşer, sıfırlamada o da sıfırlanır."""
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(replace(FIXED, consec_frames=3), "EAR", mirror=False)
    feed(eng, clock, blinks(2, closed_frames=1) + blinks(1, closed_frames=4))
    snap = eng.snapshot()
    assert snap.blinks == 1 and snap.short_rejected == 2
    eng.command("reset")
    feed(eng, clock, [OPEN])
    assert eng.snapshot().short_rejected == 0


@pytest.mark.parametrize("change", [
    dict(cfg=replace(FIXED, fixed_threshold=0.10)),
    dict(cfg=replace(FIXED, consec_frames=1)),
    dict(cfg=replace(FIXED, consec_frames=8)),
    dict(cfg=replace(FIXED, long_closure_s=1.5)),
    dict(cfg=CALIB),
    dict(cfg=replace(CALIB, threshold_ratio=0.5)),
    dict(expr_filter=True),
    dict(method="Haar"),
    dict(mirror=False),
])
def test_settings_change_mid_stream_does_not_crash(env, change):
    app, clock = env
    eng = app.LiveEngine()
    base = dict(cfg=FIXED, method="EAR", mirror=True, expr_filter=False)
    eng.configure(**base)
    feed(eng, clock, blinks(2))
    eng.configure(**{**base, **change})
    out = feed(eng, clock, [OPEN] * 40 + blinks(2) + [CLOSED] * 30 + [OPEN] * 5,
               check=lambda: assert_in_sync(eng))
    assert out[-1].shape == (120, 160, 3) and out[-1].dtype == np.uint8
    snap = eng.snapshot()
    assert snap.error is None and snap.running


def test_overlay_drawing_survives_no_face(env):
    """Yüz yokken (EAR NaN) çizim ve panel çökmez."""
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=True)

    class NoFace(FakeProcessor):
        def process(self, frame, idx, t):
            return FrameInfo(idx, t, None, float("nan"), float("nan"), float("nan"))

    feed(eng, clock, [OPEN] * 3)
    eng.pipe.proc = NoFace()
    feed(eng, clock, [OPEN] * 5, check=lambda: assert_in_sync(eng))
    assert not eng.snapshot().face


# --- ayar değişimi: sayaç yalnızca gerekince sıfırlanır --------------------------------

@pytest.mark.parametrize("cfg", [
    replace(FIXED, fixed_threshold=0.12),
    replace(FIXED, consec_frames=3),
    replace(FIXED, long_closure_s=1.0),
])
def test_settings_change_keeps_counter(env, cfg):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, blinks(3))
    msg = eng.configure(cfg, "EAR", mirror=False)
    assert msg == "Ayar uygulandı; sayaç korunuyor."
    feed(eng, clock, blinks(2), check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 5
    assert eng.pipe.det.cfg == cfg


def test_expression_filter_toggle_keeps_counter(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, blinks(2))
    assert eng.configure(FIXED, "EAR", mirror=False, expr_filter=True) is not None
    feed(eng, clock, blinks(1))
    assert eng.pipe.expr is not None and eng.snapshot().blinks == 3


def test_switch_to_calibrated_recalibrates_but_keeps_counter(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, blinks(2))
    msg = eng.configure(CALIB, "EAR", mirror=False)
    assert "kalibrasyon yeniden" in msg and "korunuyor" in msg
    feed(eng, clock, [OPEN])
    assert eng.snapshot().calibrating and eng.snapshot().blinks == 2
    feed(eng, clock, [OPEN] * 40 + blinks(1), check=lambda: assert_in_sync(eng))
    assert eng.snapshot().blinks == 3


def test_method_change_resets_counter_and_says_so(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, blinks(3))
    msg = eng.configure(FIXED, "Haar", mirror=False)
    assert "sıfırlandı" in msg
    feed(eng, clock, [OPEN])
    assert eng.snapshot().blinks == 0 and eng.pipe.method == "Haar"


def test_no_message_before_camera_or_without_change(env):
    app, clock = env
    eng = app.LiveEngine()
    assert eng.configure(FIXED, "EAR", mirror=False) is None     # kamera henüz açık değil
    feed(eng, clock, [OPEN])
    assert eng.configure(FIXED, "EAR", mirror=False) is None     # değişiklik yok
    assert eng.configure(FIXED, "EAR", mirror=True) is None      # aynalama sayacı etkilemez


def test_model_loaded_once_per_kind(env, monkeypatch):
    """Sıfırlama, yeniden kalibrasyon ve ayar değişimi modeli yeniden yüklemez."""
    app, clock = env
    made = []

    class Counting(FakeProcessor):
        def __init__(self, *a, **k):
            made.append(k.get("with_haar"))

    monkeypatch.setattr(pipeline_mod, "FrameProcessor", Counting)
    eng = app.LiveEngine()
    eng.configure(CALIB, "EAR", mirror=False)
    feed(eng, clock, [OPEN] * 40)
    for cmd in ("reset", "recalibrate"):
        eng.command(cmd)
        feed(eng, clock, [OPEN] * 5)
    eng.configure(replace(CALIB, threshold_ratio=0.6), "EAR", mirror=False)
    feed(eng, clock, [OPEN] * 5)
    assert len(made) == 1
    eng.configure(CALIB, "Haar", mirror=False)
    feed(eng, clock, [OPEN] * 5)
    eng.configure(CALIB, "EAR", mirror=False)
    feed(eng, clock, [OPEN] * 5)
    assert made == [False, True]           # EAR ve Haar işlemcisi birer kez
    eng.close()
    assert eng.pipe is None and not eng._procs


# --- yüz yok / karanlık / kamera koptu ---------------------------------------------------

class WithFace(FakeProcessor):
    """Yüz bulunmuş gibi davranır (sahte landmark dizisi)."""

    def process(self, frame, idx, t):
        info = super().process(frame, idx, t)
        info.landmarks = np.tile([80.0, 60.0, 0.0], (478, 1))
        return info


def test_no_face_and_dark_reported(env, monkeypatch):
    app, clock = env
    monkeypatch.setattr(pipeline_mod, "FrameProcessor", WithFace)
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, [OPEN] * 10)
    snap = eng.snapshot()
    assert snap.face and snap.no_face_s == 0 and not snap.dark

    class Lost(FakeProcessor):
        pass

    eng.pipe.proc = Lost()
    feed(eng, clock, [OPEN] * 30)                      # 1 sn yüz yok, kare koyu (değer 30)
    snap = eng.snapshot()
    assert not snap.face and snap.no_face_s == pytest.approx(1.0, abs=0.05)
    assert snap.dark                                   # 30 < DARK_LEVEL(40): karanlık sayılır
    eng.pipe.proc = Lost()
    feed(eng, clock, [120] * 3)                        # aydınlık ama yüz yok
    assert not eng.snapshot().dark


def test_stale_frames_detected(env):
    app, clock = env
    eng = app.LiveEngine()
    eng.configure(FIXED, "EAR", mirror=False)
    feed(eng, clock, [OPEN] * 5)
    assert eng.snapshot().frame_age < app.STALE_FRAME_S
    clock.t += 5.0                                     # kare gelmiyor
    assert eng.snapshot().frame_age > app.STALE_FRAME_S


def test_overlay_with_face_and_banners(env, monkeypatch):
    app, clock = env
    monkeypatch.setattr(pipeline_mod, "FrameProcessor", WithFace)
    eng = app.LiveEngine()
    eng.configure(CALIB, "EAR", mirror=True)
    out = feed(eng, clock, [OPEN] * 40 + blinks(1) + [CLOSED] * 30, check=lambda: assert_in_sync(eng))
    assert eng.snapshot().long_closure
    assert all(o.shape == (120, 160, 3) for o in out)
