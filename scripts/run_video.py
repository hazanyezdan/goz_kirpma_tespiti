"""Bir video dosyasında göz kırpmalarını tespit eder.

Çıktılar (varsayılan: results/videos/<video_adı>/):
  blinks.csv     : blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure
  frame_ear.csv  : frame, time, face_found, ear_left, ear_right, ear, signal, state, threshold
  summary.txt    : toplam kırpma, kırpma/dk, ortalama süre, uzun kapanmalar
  annotated.mp4  : (--save-video ile) göz noktaları ve sayaç çizilmiş video

Örnek:
    python scripts/run_video.py data/eyeblink8/1/26122013_223310_cam.avi --save-video
    python scripts/run_video.py video.mp4 --threshold-mode fixed --fixed-threshold 0.2 --consec-frames 3
"""

from __future__ import annotations

import argparse
from pathlib import Path

import _bootstrap  # noqa: F401

from blink.config import RESULTS_DIR, DetectorConfig, add_detector_args, detector_config_from_args
from blink.pipeline import METHODS, analyze_video


def process_video(
    video: Path, out_dir: Path, cfg: DetectorConfig, method: str = "EAR", save_video: bool = False
) -> None:
    """Videoyu işler; CSV'leri ve özeti out_dir'e yazar."""
    out_dir.mkdir(parents=True, exist_ok=True)

    def progress(done: int, total: int) -> None:
        if done % 500 < 10 or done == total:
            print(f"\r  kare {done}/{total}", end="", flush=True)

    res = analyze_video(video, cfg, method, out_dir / "annotated.mp4" if save_video else None, progress)
    print()
    res.blinks.round(4).to_csv(out_dir / "blinks.csv", index=False)
    res.frames.to_csv(out_dir / "frame_ear.csv", index=False, float_format="%.5f")

    s = res.summary()
    lines = [
        f"Video: {video}",
        f"Yöntem: {method}",
        f"Kare: {s['kare']}  fps: {res.fps:.2f}  süre: {s['süre_s']:.1f} s",
        f"Yüz bulunan kare: %{s['yüz_bulunan_%']:.1f}",
        f"Eşik modu: {cfg.threshold_mode if method == 'EAR' else 'fixed (Haar)'}  eşik: {s['eşik']:.4f}"
        + (
            f"  (açık göz EAR: {s['açık_göz_EAR']:.4f})"
            if method == "EAR" and cfg.threshold_mode == "calibrated"
            else ""
        ),
        f"Toplam kırpma: {s['kırpma']}",
        f"Ortalama kırpma/dk: {s['kırpma_dk']:.2f}",
        f"Ortalama kırpma süresi: {s['ort_süre_ms']:.0f} ms" if s["kırpma"] else "",
        f"Uzun kapanma (>= {cfg.long_closure_s} s): {s['uzun_kapanma']}",
    ]
    text = "\n".join(x for x in lines if x)
    (out_dir / "summary.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"Çıktılar: {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path, help="Girdi video dosyası")
    ap.add_argument("--out-dir", type=Path, default=None, help="Çıktı klasörü")
    ap.add_argument("--method", choices=METHODS, default="EAR", help="EAR ya da Haar baseline")
    ap.add_argument("--save-video", action="store_true", help="İşaretli çıktı video (H.264 mp4) üret")
    add_detector_args(ap)
    args = ap.parse_args()
    out_dir = args.out_dir or RESULTS_DIR / "videos" / args.video.stem
    process_video(args.video, out_dir, detector_config_from_args(args), args.method, args.save_video)


if __name__ == "__main__":
    main()
