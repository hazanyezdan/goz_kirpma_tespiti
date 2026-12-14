"""EAR için seçilen MediaPipe göz indekslerini gerçek veriyle doğrular.

Üç kontrol yapılır:
 1) Resmi kontur: indeksler MediaPipe'ın FACE_LANDMARKS_LEFT/RIGHT_EYE listelerinde mi?
 2) Geometrik sıra: p2,p3 üst kapakta (p6,p5'in üstünde) ve p2-p6 / p3-p5
    dikey olarak karşılıklı mı? p1 ile p4 gözün iki yatay ucunda mı?
 3) Bağımsız referans: p1/p4 köşeleri, Eyeblink8'de ELLE işaretlenmiş göz
    köşelerine kaç piksel uzak?
Ayrıca indeksleri numaralı gösteren bir görsel kaydeder (sunum için).

Kullanım:
    python scripts/verify_eye_indices.py [--step 50]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import _bootstrap  # noqa: F401
import cv2
import numpy as np
import pandas as pd

from blink.config import DATA_DIR, LEFT_EYE_IDX, RESULTS_DIR, RIGHT_EYE_IDX, ROOT_DIR
from blink.landmarks import FaceLandmarkDetector
from blink.video import imwrite, iter_video


def read_corners(tag_path) -> dict[int, list[int]]:
    """Eyeblink8 .tag'den kare -> [LE_LX, LE_LY, LE_RX, LE_RY, RE_LX, RE_LY, RE_RX, RE_RY].

    Etiketteki "LE" görüntünün solundaki gözdür (= kişinin SAĞ gözü).
    """
    out = {}
    for line in Path(tag_path).read_text(encoding="utf-8", errors="replace").splitlines():
        if line[:1].isdigit():
            p = line.strip().split(":")
            out[int(p[0])] = list(map(int, p[11:19]))
    return out


def geometry_ok(eye: np.ndarray) -> bool:
    p1, p2, p3, p4, p5, p6 = eye
    upper_above = p2[1] < p6[1] and p3[1] < p5[1]
    paired = abs(p2[0] - p6[0]) < abs(p2[0] - p5[0]) and abs(p3[0] - p5[0]) < abs(p3[0] - p6[0])
    xs = eye[:, 0]
    corners_extreme = {int(np.argmin(xs)), int(np.argmax(xs))} == {0, 3}
    return bool(upper_above and paired and corners_extreme)


def main(step: int) -> None:
    from mediapipe.tasks.python import vision

    C = vision.FaceLandmarksConnections
    contour = lambda cs: {c.start for c in cs} | {c.end for c in cs}  # noqa: E731
    print(
        "1) Resmi kontur kontrolü:",
        set(LEFT_EYE_IDX) <= contour(C.FACE_LANDMARKS_LEFT_EYE),
        set(RIGHT_EYE_IDX) <= contour(C.FACE_LANDMARKS_RIGHT_EYE),
    )

    index = pd.read_csv(DATA_DIR / "labels" / "index.csv")
    rows = []
    sample_img = None
    for _, v in index.iterrows():
        corners = read_corners(ROOT_DIR / v.video_path.replace(".avi", ".tag"))
        with FaceLandmarkDetector() as lmk:
            for idx, t, frame in iter_video(ROOT_DIR / v.video_path):
                lm = lmk.detect(frame, int(t * 1000))  # VIDEO modu: her kare verilmeli
                if idx % step or lm is None or idx not in corners:
                    continue
                c = corners[idx]
                R, L = lm[list(RIGHT_EYE_IDX)], lm[list(LEFT_EYE_IDX)]
                # Kişinin sağ gözü (33 dış köşe, 133 iç köşe) görüntüde solda.
                pairs = [(R[0], c[0:2]), (R[3], c[2:4]), (L[0], c[4:6]), (L[3], c[6:8])]
                err = [float(np.linalg.norm(a - np.array(b))) for a, b in pairs]
                eye_w = float(np.linalg.norm(R[0] - R[3]))
                rows.append(
                    {
                        "video": v.video_id,
                        "frame": idx,
                        "corner_err_px": np.mean(err),
                        "eye_width_px": eye_w,
                        "geom_ok": geometry_ok(L) and geometry_ok(R),
                    }
                )
                if sample_img is None and idx > 300:
                    sample_img = (frame.copy(), lm)
    df = pd.DataFrame(rows)
    print(f"2) Geometrik sıra doğru: {df.geom_ok.sum()}/{len(df)} kare")
    print(
        f"3) Köşe hatası (elle etiket vs MediaPipe p1/p4): ort {df.corner_err_px.mean():.2f} px, "
        f"medyan {df.corner_err_px.median():.2f} px, göz genişliği ort {df.eye_width_px.mean():.1f} px "
        f"(hata/genişlik = %{100 * df.corner_err_px.mean() / df.eye_width_px.mean():.1f})"
    )
    out_dir = RESULTS_DIR / "index_check"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.groupby("video")[["corner_err_px", "eye_width_px", "geom_ok"]].mean().round(3).to_csv(
        out_dir / "eye_index_check.csv"
    )

    if sample_img is not None:
        frame, lm = sample_img
        eye_pts = lm[list(RIGHT_EYE_IDX + LEFT_EYE_IDX)]
        x0, y0 = eye_pts.min(0).astype(int) - 30
        x1, y1 = eye_pts.max(0).astype(int) + 30
        s = 5  # önce kırp + büyüt, sonra çiz: yazılar keskin kalsın
        crop = cv2.resize(frame[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        for idx_set, col in ((LEFT_EYE_IDX, (0, 255, 0)), (RIGHT_EYE_IDX, (255, 160, 0))):
            pts = ((lm[list(idx_set)] - [x0, y0]) * s).astype(int)
            cv2.polylines(crop, [pts.reshape(-1, 1, 2)], True, col, 1, cv2.LINE_AA)
            for k, (i, (x, y)) in enumerate(zip(idx_set, pts)):
                cv2.circle(crop, (x, y), 4, (0, 255, 255), -1, cv2.LINE_AA)
                # Etiket konumu: p1 solda, p4 sağda, p2/p3 üstte, p5/p6 altta (çakışmasın).
                dx, dy = {0: (-75, 5), 1: (-60, -14), 2: (5, -14), 3: (10, 5), 4: (5, 24), 5: (-60, 24)}[k]
                cv2.putText(
                    crop, f"p{k + 1}({i})", (x + dx, y + dy), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1, cv2.LINE_AA
                )
        imwrite(out_dir / "eye_indices.png", crop)
    print(f"Kaydedildi: {out_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--step", type=int, default=50, help="Her kaçıncı karede kontrol yapılsın")
    main(ap.parse_args().step)
