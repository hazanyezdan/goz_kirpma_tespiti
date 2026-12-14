"""Video okuma/yazma ve gerçek MediaPipe modeliyle uçtan uca testler.

Model (`models/face_landmarker.task`) ya da Eyeblink8 verisi yoksa ilgili testler atlanır.
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from blink.baseline_haar import HaarEyeDetector
from blink.config import DATA_DIR, MODEL_PATH, DetectorConfig, LandmarkerConfig
from blink.detector import BlinkDetector
from blink.metrics import match_blinks
from blink.pipeline import BlinkPipeline, analyze_video
from blink.video import (
    FrameInfo,
    FrameProcessor,
    H264Writer,
    draw_overlay,
    extract_signals,
    imwrite,
    iter_video,
    open_video,
    video_fps,
    video_info,
)

ROOT = Path(__file__).resolve().parents[1]
INDEX = DATA_DIR / "labels" / "index.csv"
needs_model = pytest.mark.skipif(not MODEL_PATH.exists(), reason="MediaPipe modeli yok")


def _write_video(path: Path, frames: list[np.ndarray], fps: float = 30.0) -> Path:
    h, w = frames[0].shape[:2]
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    for f in frames:
        vw.write(f)
    vw.release()
    return path


@pytest.fixture(scope="module")
def eb8_clip(tmp_path_factory):
    """Eyeblink8 eb8_09'un etiketli bölgesinden ~20 sn'lik kısa parça + etiketleri."""
    if not INDEX.exists():
        pytest.skip("Eyeblink8 verisi yok")
    row = pd.read_csv(INDEX).set_index("video_id").loc["eb8_09"]
    src = ROOT / row.video_path
    if not src.exists():
        pytest.skip("Eyeblink8 videosu yok")
    start, n = int(row.annot_start), 600
    frames = []
    for i, _, f in iter_video(src):
        if i >= start + n:
            break
        if i >= start:
            frames.append(f)
    out = _write_video(tmp_path_factory.mktemp("klip") / "kısa_klip_ğüş.avi", frames, video_fps(src))
    lab = pd.read_csv(ROOT / row.label_path)
    lab = lab[(lab.start_frame >= start) & (lab.end_frame < start + n)].copy()
    lab[["start_frame", "end_frame"]] -= start
    return out, lab


# --- video yardımcıları (model gerekmez) -------------------------------------------------


def test_open_missing_video_has_turkish_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="Video bulunamadı"):
        open_video(tmp_path / "yok.mp4")


def test_corrupt_video_raises_readable_error(tmp_path):
    bad = tmp_path / "bozuk.mp4"
    bad.write_bytes(b"bu bir video degil" * 100)
    with pytest.raises(OSError, match="açılamadı"):
        list(iter_video(bad))


def test_iter_video_and_info_on_non_ascii_path(tmp_path):
    frames = [np.full((48, 64, 3), i * 10, np.uint8) for i in range(12)]
    p = _write_video(tmp_path / "çğıöşü klasör.avi", frames, fps=15.0)
    fps, total = video_info(p)
    assert fps == pytest.approx(15.0)
    got = list(iter_video(p))
    assert len(got) == 12 == total
    assert got[3][1] == pytest.approx(3 / 15)


def test_imwrite_non_ascii(tmp_path):
    p = tmp_path / "görüntü.png"
    imwrite(p, np.zeros((8, 8, 3), np.uint8))
    assert p.stat().st_size > 0


def test_h264_writer_roundtrip(tmp_path):
    p = tmp_path / "çıktı.mp4"
    w = H264Writer(p, 30)
    for i in range(10):
        w.write(np.full((61, 81, 3), i * 20, np.uint8))  # tek sayı boyut kırpılmalı
    w.close()
    assert p.stat().st_size > 0


def test_draw_overlay_without_face_and_with_long_closure():
    det = BlinkDetector(DetectorConfig(threshold_mode="fixed"))
    for i in range(20):
        det.update(0.05, i, i / 30)
    img = np.zeros((240, 320, 3), np.uint8)
    info = FrameInfo(0, 0.0, None, math.nan, math.nan, math.nan)
    out = draw_overlay(img, info, det)
    assert out.shape == img.shape and out.any()


def test_haar_no_face_returns_none():
    score, face, eyes = HaarEyeDetector().detect(np.zeros((240, 320, 3), np.uint8))
    assert score is None and face is None and eyes == []


# --- gerçek model ----------------------------------------------------------------------


@needs_model
def test_frame_processor_no_face_gives_nan():
    proc = FrameProcessor(LandmarkerConfig(output_blendshapes=True), with_haar=True)
    try:
        info = proc.process(np.zeros((240, 320, 3), np.uint8), 0, 0.0)
        assert info.landmarks is None and math.isnan(info.ear)
        assert info.haar_score is None
    finally:
        proc.close()


@needs_model
def test_pipeline_shared_processor_is_not_closed():
    proc = FrameProcessor()
    pipe = BlinkPipeline(processor=proc)
    pipe.step(np.zeros((120, 160, 3), np.uint8), 0, 0.0)
    pipe.close()
    proc.process(np.zeros((120, 160, 3), np.uint8), 1, 0.04)  # hâlâ kullanılabilir
    proc.close()


@needs_model
def test_analyze_real_clip_matches_labels(eb8_clip, tmp_path):
    clip, lab = eb8_clip
    seen = []
    res = analyze_video(
        clip, DetectorConfig(), out_video=tmp_path / "işaretli.mp4", progress=lambda a, b: seen.append((a, b))
    )
    assert res.frames.face_found.mean() > 0.95
    assert 0.2 < res.open_ear < 0.45
    m = match_blinks(
        res.blinks[["start_frame", "end_frame"]].to_numpy(),
        lab[["start_frame", "end_frame"]].to_numpy(),
        tol=round(0.2 * res.fps),
    )
    assert len(lab) >= 5
    assert m.f1 >= 0.85  # tüm eb8_09 videosunda F1 0.976 (results/per_video_best.csv)
    assert seen[-1][0] == len(res.frames)
    assert (tmp_path / "işaretli.mp4").stat().st_size > 0
    s = res.summary()
    assert s["kırpma"] == len(res.blinks)


@needs_model
def test_haar_pipeline_runs_on_clip(eb8_clip, tmp_path):
    clip, _ = eb8_clip
    short = _write_video(tmp_path / "haar.avi", [f for i, _, f in iter_video(clip) if i < 90])
    res = analyze_video(short, DetectorConfig(), method="Haar")
    assert res.method == "Haar" and len(res.frames) == 90
    assert res.frames.signal.notna().mean() > 0.5  # yüz çoğu karede bulunur


@needs_model
def test_extract_signals_on_clip(eb8_clip):
    clip, _ = eb8_clip
    df = extract_signals(clip, with_haar=False)
    assert {"ear", "face_found"} <= set(df.columns)
    assert df.ear.notna().mean() > 0.95


@needs_model
def test_expression_filter_pipeline_runs(eb8_clip):
    clip, _ = eb8_clip
    pipe = BlinkPipeline(DetectorConfig(), "EAR", expression_filter=True)
    try:
        for idx, t, f in iter_video(clip):
            pipe.step(f, idx, t)
            if idx > 200:
                break
        assert pipe.expr is not None
        assert pipe.retune(DetectorConfig(consec_frames=3), expression_filter=False) is False
        assert pipe.expr is None
    finally:
        pipe.close()
