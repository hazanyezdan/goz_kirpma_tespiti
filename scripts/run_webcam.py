"""Webcam ile canlı göz kırpma tespiti.

Ekranda: göz noktaları, EAR, eşik, durum, kırpma sayacı, kırpma/dk,
son kırpma süresi ve uzun kapanma uyarısı.
İlk ~3 saniye kalibrasyondur: kameraya normal bakın, gözleriniz açık olsun.

Tuşlar:  q = çıkış,  r = sayacı ve kalibrasyonu sıfırla

Örnek:
    python scripts/run_webcam.py
    python scripts/run_webcam.py --camera 1 --threshold-mode fixed --fixed-threshold 0.2
"""

from __future__ import annotations

import argparse
import time

import _bootstrap  # noqa: F401
import cv2
import numpy as np

from blink.config import add_detector_args, detector_config_from_args
from blink.detector import BlinkDetector
from blink.video import FrameProcessor, draw_overlay


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0, help="Kamera numarası")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--no-mirror", action="store_true", help="Görüntüyü aynalama")
    ap.add_argument("--show-haar", action="store_true", help="Haar baseline kutularını da çiz")
    add_detector_args(ap)
    args = ap.parse_args()
    cfg = detector_config_from_args(args)

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise SystemExit(f"Kamera {args.camera} açılamadı. --camera ile başka numara deneyin.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)

    proc = FrameProcessor(with_haar=args.show_haar)
    det = BlinkDetector(cfg)
    t0 = time.monotonic()
    idx = 0
    fps_ema = 0.0
    last = t0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Kameradan kare okunamadı.")
                break
            if not args.no_mirror:
                # Ayna görüntü kullanıcıya doğal gelir; EAR simetrik olduğu için sonucu etkilemez.
                frame = cv2.flip(frame, 1)
            # Webcam'de fps sabit değildir; bu yüzden zaman gerçek saatten alınır,
            # kare sayısından değil (süre ve kırpma/dk doğru çıksın).
            now = time.monotonic()
            t = now - t0
            info = proc.process(frame, idx, t)
            for b in det.update(None if np.isnan(info.ear) else info.ear, idx, t):
                print(
                    f"Kırpma #{b.blink_id}: {b.duration * 1000:.0f} ms" + ("  [UZUN KAPANMA]" if b.long_closure else "")
                )
            draw_overlay(frame, info, det, args.show_haar)
            fps_ema = 0.9 * fps_ema + 0.1 * (1.0 / max(now - last, 1e-6))
            last = now
            cv2.putText(
                frame,
                f"{fps_ema:.0f} fps",
                (frame.shape[1] - 80, 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (200, 200, 200),
                1,
                cv2.LINE_AA,
            )
            cv2.imshow("Goz Kirpma Tespiti (q: cikis, r: sifirla)", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                det = BlinkDetector(cfg)
            idx += 1
    finally:
        cap.release()
        proc.close()
        cv2.destroyAllWindows()
    elapsed = time.monotonic() - t0
    print(
        f"Toplam {det.blink_count} kırpma, {elapsed:.0f} s ({det.blink_count / max(elapsed, 1e-6) * 60:.1f} kırpma/dk)"
    )


if __name__ == "__main__":
    main()
