"""Uygulamanın (app.py) uçtan uca testleri: Streamlit AppTest ile, tarayıcısız.

streamlit-webrtc gerçek bir tarayıcı bağlantısı ister; burada yerine sahte bir
bileşen konur. Sahte bileşen uygulamanın kendi WebRTC işleyicisini (Processor)
İKİ KEZ kurar ve ikisine de kare gönderir. Bu, eski "görüntüde 149, panelde 12"
hatasının oluştuğu durumdur (işleyici yeniden kurulurken eski akış sürüyor).

Kontrol edilenler:
  - Sayfa hatasız açılır; yalnızca iki sekme vardır.
  - Paneldeki KIRPMA SAYISI, motorun (görüntüyü çizen nesnenin) sayısıyla aynıdır.
  - "Sayacı sıfırla" / "Kalibrasyonu yeniden başlat" paneli de sıfırlar.
  - Ayar değişince (eşik, N, filtre, yöntem, kamera kaynağı) sayfa çökmez.
"""

from __future__ import annotations

import re
import sys
import types
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import blink.pipeline as pipeline_mod  # noqa: E402
from blink.config import MODEL_PATH  # noqa: E402
from blink.video import FrameInfo  # noqa: E402

APP = str(ROOT / "app.py")
OPEN, CLOSED = 30, 5  # piksel değeri / 100 = EAR


class FakeProcessor:
    """FrameProcessor yerine: EAR karenin ilk pikselinden okunur (MediaPipe yok)."""

    def __init__(self, *args, **kwargs) -> None:
        pass

    def process(self, frame, idx, t) -> FrameInfo:
        ear = float(frame[0, 0, 0]) / 100.0
        return FrameInfo(idx, t, None, ear, ear, ear, haar_score=1.0 if ear > 0.15 else 0.0)

    def close(self) -> None:
        pass


class _Frame:
    def __init__(self, val: int) -> None:
        self.val = val

    def to_ndarray(self, format: str = "bgr24") -> np.ndarray:
        return np.full((120, 160, 3), self.val, dtype=np.uint8)


def _pattern(n_blinks: int) -> list[int]:
    return ([OPEN] * 12 + [CLOSED] * 4) * n_blinks + [OPEN] * 12


def _fake_webrtc_module() -> types.ModuleType:
    """streamlit_webrtc yerine geçen modül. `plan` her çalıştırmada ne olacağını söyler."""
    mod = types.ModuleType("streamlit_webrtc")
    mod.plan = {"playing": False, "old": 0, "new": 0, "processors": []}

    class VideoProcessorBase:
        pass

    class WebRtcMode:
        SENDRECV = "sendrecv"

    class _State:
        def __init__(self, playing_reads: int) -> None:
            self._left = playing_reads
            self.signalling = False

        @property
        def playing(self) -> bool:
            self._left -= 1
            return self._left >= 0

    class _Ctx:
        def __init__(self, proc, playing_reads: int) -> None:
            self.video_processor = proc
            self.state = _State(playing_reads)

    def webrtc_streamer(key, video_processor_factory=None, **kwargs):
        plan = mod.plan
        if not plan["playing"]:
            return _Ctx(None, 0)
        procs = plan["processors"]
        if not procs:
            # İşleyici iki kez kurulur: eski akış sürerken yenisi gelir.
            procs += [video_processor_factory(), video_processor_factory()]
        old, new = procs
        for v in _pattern(plan.pop("old_blinks", 0)):
            old.recv(_Frame(v))
            new.recv(_Frame(v))  # aynı anda ikinci akış: sayılmamalı
        for v in _pattern(plan.pop("blinks", 0)):
            old.recv(_Frame(v))
        # Panel döngüsü 2 tur dönsün, sonra "durdu" görünsün.
        return _Ctx(old, 2)

    mod.VideoProcessorBase = VideoProcessorBase
    mod.WebRtcMode = WebRtcMode
    mod.webrtc_streamer = webrtc_streamer
    return mod


@pytest.fixture
def fake_env(monkeypatch):
    if not MODEL_PATH.exists():
        # Uygulama model dosyası yoksa canlı sekmeyi göstermez (kurulum mesajı verir).
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        MODEL_PATH.write_bytes(b"")
        created = True
    else:
        created = False
    webrtc = _fake_webrtc_module()
    monkeypatch.setitem(sys.modules, "streamlit_webrtc", webrtc)
    monkeypatch.setattr(pipeline_mod, "FrameProcessor", FakeProcessor)
    yield webrtc
    if created:
        MODEL_PATH.unlink()


def panel_count(at: AppTest) -> int | None:
    for md in at.markdown:
        if "KIRPMA SAYISI" in md.value:
            m = re.search(r"tabular-nums\">(\d+)<", md.value)
            return int(m.group(1)) if m else None
    return None


def w(seq, label: str):
    """Kenar çubuğu bileşenini etiketiyle bulur (sıra değişse de test bozulmasın)."""
    for x in seq:
        if x.label == label:
            return x
    raise KeyError(label)


def engine_of(at: AppTest):
    return at.session_state["live_engine"]


def fresh() -> AppTest:
    """Sayfayı açar ve sabit eşik seçer (test hızlı aktığı için 3 sn kalibrasyon beklenmez)."""
    at = AppTest.from_file(APP, default_timeout=60).run()
    w(at.sidebar.radio, "Eşik modu").set_value("Sabit eşik").run()
    return at


def test_page_opens_with_two_tabs(fake_env):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["📷 Canlı Kamera", "🎞️ Video Analizi"]
    assert any("Kameranızı açın" in c.value for c in at.caption)
    labels = {s.label: s.value for s in at.sidebar.slider}
    assert labels["Uzun kapanma uyarısı (s)"] == pytest.approx(0.40)
    assert {b.label for b in at.sidebar.button} == {"🔄 Kalibrasyonu yeniden başlat", "0️⃣ Sayacı sıfırla"}


def test_panel_matches_engine_and_buttons_reset(fake_env):
    at = fresh()
    fake_env.plan.update(playing=True, old_blinks=3, blinks=2)
    at.run()
    assert not at.exception
    eng = engine_of(at)
    # Görüntüyü çizen motor ile panel aynı sayıyı gösterir; ikinci akış çift saymadı.
    assert eng.pipe.det.blink_count == 5
    assert panel_count(at) == 5

    fake_env.plan.update(blinks=0)
    w(at.sidebar.button, "0️⃣ Sayacı sıfırla").click().run()
    assert not at.exception
    # Komut bir sonraki karede uygulanır: bir kare gönderilir.
    fake_env.plan.update(blinks=1)
    at.run()
    assert eng.pipe.det.blink_count == 1 and panel_count(at) == 1

    w(at.sidebar.button, "🔄 Kalibrasyonu yeniden başlat").click().run()
    fake_env.plan.update(blinks=2)
    at.run()
    assert engine_of(at) is eng
    assert eng.pipe.det.blink_count == panel_count(at) == 2


@pytest.mark.parametrize(
    "action",
    [
        [("Eşik modu", "Kalibrasyon (kişiye özel)"), ("Eşik oranı", 0.5)],
        [("Eşik modu", "Kalibrasyon (kişiye özel)"), ("Kalibrasyon süresi (s)", 1.0)],
        ("Sabit eşik", 0.12),
        ("Ardışık kapalı kare (N)", 1),
        ("Ardışık kapalı kare (N)", 8),
        ("Uzun kapanma uyarısı (s)", 1.5),
        ("İfade filtresi (gülümseme / aşağı bakma)", True),
        ("Algılama yöntemi", "Haar Cascade (karşılaştırma)"),
        ("Eşik modu", "Kalibrasyon (kişiye özel)"),
        ("Görüntüyü aynala", False),
    ],
    ids=lambda a: str(a),
)
def test_settings_change_while_live_does_not_crash(fake_env, action):
    at = fresh()
    fake_env.plan.update(playing=True, old_blinks=0, blinks=2)
    at.run()
    for label, value in action if isinstance(action, list) else [action]:
        widgets = [*at.sidebar.slider, *at.sidebar.radio, *at.sidebar.toggle, *at.sidebar.checkbox]
        w(widgets, label).set_value(value)
        at.run()
    fake_env.plan.update(blinks=2)
    at.run()
    assert not at.exception, at.exception
    eng = engine_of(at)
    assert eng.error is None
    assert panel_count(at) == eng.pipe.det.blink_count


def test_opencv_fallback_without_camera_does_not_crash(fake_env, monkeypatch):
    import cv2

    class NoCam:
        def __init__(self, *a):
            pass

        def isOpened(self):
            return False

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", NoCam)
    at = AppTest.from_file(APP, default_timeout=60).run()
    w(at.sidebar.radio, "Kamera kaynağı").set_value("Bilgisayar kamerası (yedek)").run()
    at.toggle(key="opencv_run").set_value(True).run()
    assert not at.exception
    assert any("açılamadı" in e.value for e in at.error)


def test_settings_change_keeps_panel_count_and_shows_toast(fake_env):
    at = fresh()
    fake_env.plan.update(playing=True, old_blinks=0, blinks=3)
    at.run()
    assert panel_count(at) == 3
    w(at.sidebar.slider, "Ardışık kapalı kare (N)").set_value(3)
    fake_env.plan.update(blinks=1)
    at.run()
    assert not at.exception
    assert panel_count(at) == engine_of(at).pipe.det.blink_count == 4  # sayaç korundu
    assert any("sayaç korunuyor" in t.value for t in at.toast)
    assert any("yalnızca yöntem değişince" in c.value for c in at.sidebar.caption)


def test_no_face_message_in_panel(fake_env, monkeypatch):
    class NoFace(FakeProcessor):
        def process(self, frame, idx, t):
            return FrameInfo(idx, t, None, float("nan"), float("nan"), float("nan"))

    monkeypatch.setattr(pipeline_mod, "FrameProcessor", NoFace)
    at = fresh()
    fake_env.plan.update(playing=True, old_blinks=0, blinks=2)
    at.run()
    assert not at.exception
    msgs = [x.value for x in at.warning]
    assert any("Yüzünüzü kameraya getirin" in m or "karanlık" in m for m in msgs), msgs
