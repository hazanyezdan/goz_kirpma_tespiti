"""Bir video dosyasında göz kırpmalarını tespit eder.

Çıktılar (varsayılan: results/videos/<video_adı>/):
  blinks.csv     : blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure
  frame_ear.csv  : frame, time, face_found, ear_left, ear_right, ear, threshold, state
  summary.txt    : toplam kırpma, kırpma/dk, ortalama süre, uzun kapanmalar
  annotated.mp4  : (--save-video ile) göz noktaları ve sayaç çizilmiş video

Örnek:
    python scripts/run_video.py data/eyeblink8/1/26122013_223310_cam.avi --save-video
    python scripts/run_video.py video.mp4 --threshold-mode fixed --fixed-threshold 0.2 --consec-frames 3
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

import _bootstrap  # noqa: F401
from blink.config import RESULTS_DIR, add_detector_args, detector_config_from_args
from blink.detector import BlinkDetector
from blink.video import FrameProcessor, draw_overlay, iter_video, video_fps


def process_video(video: Path, out_dir: Path, det: BlinkDetector, save_video: bool,
                  show_haar: bool = False) -> pd.DataFrame:
    """Videoyu işler, CSV'leri yazar ve kırpma tablosunu döndürür."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fps = video_fps(video)
    proc = FrameProcessor(with_haar=show_haar)
    writer = None
    frame_rows = []
    try:
        for idx, t, frame in iter_video(video):
            info = proc.process(frame, idx, t)
            det.update(None if np.isnan(info.ear) else info.ear, idx, t)
            frame_rows.append({
                "frame": idx, "time": round(t, 4), "face_found": info.landmarks is not None,
                "ear_left": info.ear_left, "ear_right": info.ear_right, "ear": info.ear,
                "threshold": det.threshold, "state": det.state.value,
            })
            if save_video:
                if writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(str(out_dir / "annotated.mp4"),
                                             cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                writer.write(draw_overlay(frame, info, det, show_haar))
            if idx % 500 == 0:
                print(f"\r  kare {idx}  kırpma {det.blink_count}", end="", flush=True)
        det.finalize()
    finally:
        proc.close()
        if writer is not None:
            writer.release()
    print()

    blinks = pd.DataFrame([b.to_dict() for b in det.blinks],
                          columns=["blink_id", "start_frame", "end_frame", "start_time",
                                   "end_time", "duration", "long_closure"])
    blinks.round(4).to_csv(out_dir / "blinks.csv", index=False)
    frames = pd.DataFrame(frame_rows)
    # Kalibrasyon bitince eşik geriye dönük olarak tüm karelere geçerlidir
    # (tampon yeniden işlendiği için); CSV'de de böyle gösteriyoruz.
    frames["threshold"] = det.threshold
    frames.to_csv(out_dir / "frame_ear.csv", index=False, float_format="%.5f")

    dur_min = len(frames) / fps / 60
    summary = [
        f"Video: {video}",
        f"Kare: {len(frames)}  fps: {fps:.2f}  süre: {dur_min * 60:.1f} s",
        f"Yüz bulunan kare: %{100 * frames.face_found.mean():.1f}",
        f"Eşik modu: {det.cfg.threshold_mode}  eşik: {det.threshold:.4f}"
        + (f"  (açık göz EAR: {det.open_ear:.4f})" if det.cfg.threshold_mode == "calibrated" else ""),
        f"Toplam kırpma: {len(blinks)}",
        f"Ortalama kırpma/dk: {len(blinks) / dur_min:.2f}" if dur_min > 0 else "",
        f"Ortalama kırpma süresi: {blinks.duration.mean() * 1000:.0f} ms" if len(blinks) else "",
        f"Uzun kapanma (>= {det.cfg.long_closure_s} s): {int(blinks.long_closure.sum())}",
    ]
    text = "\n".join(s for s in summary if s)
    (out_dir / "summary.txt").write_text(text + "\n")
    print(text)
    print(f"Çıktılar: {out_dir}")
    return blinks


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path, help="Girdi video dosyası")
    ap.add_argument("--out-dir", type=Path, default=None, help="Çıktı klasörü")
    ap.add_argument("--save-video", action="store_true", help="İşaretli çıktı video üret")
    ap.add_argument("--show-haar", action="store_true", help="Videoya Haar yüz/göz kutularını da çiz")
    add_detector_args(ap)
    args = ap.parse_args()
    out_dir = args.out_dir or RESULTS_DIR / "videos" / args.video.stem
    process_video(args.video, out_dir, BlinkDetector(detector_config_from_args(args)),
                  args.save_video, args.show_haar)


if __name__ == "__main__":
    main()
