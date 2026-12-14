"""Yanlış alarm (FP) ve kaçırılan kırpma (FN) analizi, örnek karelerle.

Varsayılan ayarla (config.py) tüm Eyeblink8 üzerinde tespit yapılır, etiketlerle
eşleştirilir ve her hata ÖLÇÜLEN özelliklere göre bir nedene atanır:

FP (yanlış alarm) nedenleri, sırayla denenir:
  1. gülümseme    : mouthSmile ≥ 0.5 (MediaPipe ifade skoru; gülümsemede yanaklar gözü kısar)
  2. aşağı bakma  : eyeLookDown ≥ 0.3 VE göz tam kapanmamış (normalize EAR ≥ 0.35).
                    eyeLookDown kırpmada da yükseldiği için tek başına yetmez; aşağı
                    bakarken üst kapak iner ama göz yarı açık kalır.
  3. uzun kapanma : göz gerçekten kapalı (normalize EAR < 0.35) ve ≥ 0.4 s. Etiketçinin
                    "kırpma" saymadığı bilinçli göz kapama.
  4. etiket kayması: göz gerçekten kapalı, kısa, ve 0.5 s içinde bir etiket var (aynı
                    kırpma, tolerans dışında kalmış ya da iki parçaya bölünmüş).
  5. diğer
FN (kaçırılan kırpma) nedenleri:
  1. yüz yok          : kırpma süresince yüz bulunamadı
  2. eşiğe inmedi     : en düşük EAR eşiğin üstünde kaldı (yarım kırpma / hafif kapanma)
  3. çok kısa         : eşiğin altında N kareden az kaldı
  4. diğer            : eşleştirme (ör. komşu kırpma aynı tespite atandı)

normalize EAR = EAR / videonun açık göz medyanı (etiketsiz karelerden).

Çıktılar: results/error_analysis/
  fp_list.csv, fn_list.csv, summary.csv, fp_<neden>.png (örnek kareler), fn_ornekler.png

Kullanım:
    python scripts/analyze_errors.py [--per-category 6]
"""

from __future__ import annotations

import argparse
import os

import _bootstrap  # noqa: F401
import cv2
import numpy as np
import pandas as pd

from blink.config import (
    DATA_DIR,
    LEFT_EYE_IDX,
    MODEL_PATH,
    RESULTS_DIR,
    RIGHT_EYE_IDX,
    ROOT_DIR,
    DetectorConfig,
    EvalConfig,
)
from blink.detector import detect_blinks
from blink.landmarks import load_model_bytes
from blink.metrics import match_blinks
from blink.video import imwrite, open_video

OUT_DIR = RESULTS_DIR / "error_analysis"
CACHE_DIR = RESULTS_DIR / "cache"

# Kural eşikleri (yukarıdaki docstring'e bakın). Örnek karelerle gözle doğrulandı.
SMILE_T = 0.5
LOOK_DOWN_T = 0.3
CLOSED_NORM_EAR = 0.35
LONG_S = 0.4
NEAR_LABEL_S = 0.5

FP_LABELS = {
    "gulumseme": "Gülümseme",
    "asagi_bakma": "Aşağı bakma",
    "uzun_kapanma": "Uzun kapanma (etiketsiz)",
    "etiket_kaymasi": "Etiket kayması",
    "diger": "Diğer",
}
FN_LABELS = {
    "yuz_yok": "Yüz bulunamadı",
    "esige_inmedi": "EAR eşiğe inmedi",
    "cok_kisa": "N kareden kısa",
    "diger": "Diğer (eşleştirme)",
}


class FaceAnalyzer:
    """Tek kare için ifade skorları (blendshape) ve göz noktaları."""

    def __init__(self) -> None:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        opt = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=load_model_bytes(str(MODEL_PATH.resolve()))),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
            output_face_blendshapes=True,
        )
        self.lm = vision.FaceLandmarker.create_from_options(opt)

    def analyze(self, frame: np.ndarray) -> tuple[dict, np.ndarray | None]:
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        r = self.lm.detect(img)
        if not r.face_landmarks:
            return {}, None
        bs = {c.category_name: c.score for c in r.face_blendshapes[0]}
        h, w = frame.shape[:2]
        pts = np.array([[p.x * w, p.y * h] for p in r.face_landmarks[0]], dtype=np.float32)
        return bs, pts

    def close(self) -> None:
        self.lm.close()


def read_frame(video: str, idx: int) -> np.ndarray | None:
    cap = open_video(ROOT_DIR / video)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def classify_fp(smile: float, look_down: float, norm_ear: float, dur: float, near_s: float) -> str:
    if smile >= SMILE_T:
        return "gulumseme"
    if look_down >= LOOK_DOWN_T and norm_ear >= CLOSED_NORM_EAR:
        return "asagi_bakma"
    if norm_ear < CLOSED_NORM_EAR and dur >= LONG_S:
        return "uzun_kapanma"
    if norm_ear < CLOSED_NORM_EAR and near_s <= NEAR_LABEL_S:
        return "etiket_kaymasi"
    return "diger"


def face_crop(frame: np.ndarray, pts: np.ndarray | None, size: tuple[int, int] = (260, 200)) -> np.ndarray:
    """Göz bölgesini ve yüzün üst yarısını içeren kırpılmış, göz noktaları çizilmiş görüntü."""
    out = frame.copy()
    if pts is None:
        return cv2.resize(out, size)
    for idx_set in (LEFT_EYE_IDX, RIGHT_EYE_IDX):
        p = pts[list(idx_set)].astype(int)
        cv2.polylines(out, [p.reshape(-1, 1, 2)], True, (0, 255, 255), 1, cv2.LINE_AA)
    x0, y0 = pts.min(0)
    x1, y1 = pts.max(0)
    fw, fh = x1 - x0, y1 - y0
    # Yüzün tamamı + biraz pay: ağız (gülümseme) ve göz birlikte görünsün.
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half_w = max(fw, fh * size[0] / size[1]) * 0.65
    half_h = half_w * size[1] / size[0]
    xa, ya = int(max(cx - half_w, 0)), int(max(cy - half_h, 0))
    xb, yb = int(min(cx + half_w, frame.shape[1])), int(min(cy + half_h, frame.shape[0]))
    return cv2.resize(out[ya:yb, xa:xb], size, interpolation=cv2.INTER_CUBIC)


def label_tile(img: np.ndarray, lines: list[str], color=(255, 255, 255)) -> np.ndarray:
    bar = np.zeros((18 * len(lines) + 6, img.shape[1], 3), np.uint8)
    for k, t in enumerate(lines):
        cv2.putText(bar, t, (5, 16 + 18 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
    return np.vstack([img, bar])


def montage(tiles: list[np.ndarray], cols: int, title: str) -> np.ndarray:
    h, w = tiles[0].shape[:2]
    while len(tiles) % cols:
        tiles.append(np.full((h, w, 3), 255, np.uint8))
    rows = [np.hstack(tiles[i : i + cols]) for i in range(0, len(tiles), cols)]
    grid = np.vstack(rows)
    head = np.full((36, grid.shape[1], 3), 255, np.uint8)
    cv2.putText(head, title, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 1, cv2.LINE_AA)
    return np.vstack([head, grid])


def main(per_category: int) -> None:
    os.environ.setdefault("GLOG_minloglevel", "2")
    cfg, ecfg = DetectorConfig(), EvalConfig()
    index = pd.read_csv(DATA_DIR / "labels" / "index.csv")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    analyzer = FaceAnalyzer()
    fp_rows, fn_rows = [], []
    try:
        for v in index.itertuples():
            sig = pd.read_csv(CACHE_DIR / f"{v.video_id}.csv")
            lab = pd.read_csv(ROOT_DIR / v.label_path)
            ear = sig.ear.to_numpy()
            blinks = detect_blinks(ear, v.fps, cfg, sig.frame.to_numpy())
            preds = [(b.start_frame, b.end_frame) for b in blinks]
            gts = list(zip(lab.start_frame, lab.end_frame))
            m = match_blinks(preds, gts, int(round(ecfg.tolerance_s * v.fps)), valid_range=(v.annot_start, v.annot_end))
            in_blink = np.zeros(len(sig), bool)
            for a, b in gts:
                in_blink[a : b + 1] = True
            open_med = float(np.nanmedian(ear[~in_blink]))
            # Eşik: dedektörün kullandığı kalibre eşiği yeniden üret (ilk calib_seconds).
            from blink.calibration import robust_open_eye_ear

            thr = cfg.threshold_ratio * robust_open_eye_ear(
                ear[: int(cfg.calib_seconds * v.fps)], cfg.calib_trim_percent
            )
            matched_p = {i for i, _ in m.pairs}
            matched_g = {j for _, j in m.pairs}
            centers = np.array([(a + b) / 2 for a, b in gts])

            for i, (a, b) in enumerate(preds):
                if i in matched_p or b < v.annot_start or a > v.annot_end:
                    continue
                seg = ear[a : b + 1]
                k = a + int(np.nanargmin(seg))
                frame = read_frame(v.video_path, k)
                bs, pts = analyzer.analyze(frame) if frame is not None else ({}, None)
                smile = (bs.get("mouthSmileLeft", 0) + bs.get("mouthSmileRight", 0)) / 2
                down = (bs.get("eyeLookDownLeft", 0) + bs.get("eyeLookDownRight", 0)) / 2
                norm = float(np.nanmin(seg)) / open_med
                dur = (b - a + 1) / v.fps
                near = float(np.min(np.abs(centers - (a + b) / 2)) / v.fps) if len(centers) else 1e9
                fp_rows.append(
                    {
                        "video_id": v.video_id,
                        "subject": v.subject,
                        "start_frame": a,
                        "end_frame": b,
                        "min_frame": k,
                        "duration_s": round(dur, 3),
                        "min_ear": round(float(np.nanmin(seg)), 4),
                        "norm_ear": round(norm, 3),
                        "mouthSmile": round(smile, 3),
                        "eyeLookDown": round(down, 3),
                        "nearest_label_s": round(near, 2),
                        "category": classify_fp(smile, down, norm, dur, near),
                    }
                )

            for j, (a, b) in enumerate(gts):
                if j in matched_g:
                    continue
                seg = ear[a : b + 1]
                valid = seg[~np.isnan(seg)]
                if len(valid) == 0:
                    cat, mn, k = "yuz_yok", float("nan"), a
                else:
                    mn = float(valid.min())
                    k = a + int(np.nanargmin(seg))
                    below = int((seg < thr).sum())
                    cat = "esige_inmedi" if mn >= thr else ("cok_kisa" if below < cfg.consec_frames else "diger")
                fn_rows.append(
                    {
                        "video_id": v.video_id,
                        "subject": v.subject,
                        "start_frame": a,
                        "end_frame": b,
                        "min_frame": k,
                        "min_ear": round(mn, 4),
                        "threshold": round(thr, 4),
                        "norm_ear": round(mn / open_med, 3),
                        "full_closure": bool(lab.full_closure.iloc[j]),
                        "category": cat,
                    }
                )
            print(f"{v.video_id}: FP {m.fp}, FN {m.fn}", flush=True)

        fp, fn = pd.DataFrame(fp_rows), pd.DataFrame(fn_rows)
        fp.to_csv(OUT_DIR / "fp_list.csv", index=False)
        fn.to_csv(OUT_DIR / "fn_list.csv", index=False)
        summ = pd.concat(
            [
                fp.category.value_counts()
                .rename_axis("neden")
                .reset_index(name="adet")
                .assign(tür="FP (yanlış alarm)", neden=lambda d: d.neden.map(FP_LABELS)),
                fn.category.value_counts()
                .rename_axis("neden")
                .reset_index(name="adet")
                .assign(tür="FN (kaçırılan)", neden=lambda d: d.neden.map(FN_LABELS)),
            ]
        )[["tür", "neden", "adet"]]
        summ["oran_%"] = (100 * summ.adet / summ.groupby("tür").adet.transform("sum")).round(1)
        summ.to_csv(OUT_DIR / "summary.csv", index=False)
        print(summ.to_string(index=False))

        # Örnek kareler: her FP nedeni için "1.5 s önce (normal)" | "yanlış alarm anı" çiftleri.
        for cat, sub in fp.groupby("category"):
            # En belirgin örnekler: gülümsemede en yüksek skor, aşağı bakmada en yüksek eyeLookDown,
            # diğerlerinde en uzun süre. Aynı videodan en fazla 2 örnek (çeşitlilik için).
            key = {"gulumseme": "mouthSmile", "asagi_bakma": "eyeLookDown"}.get(cat, "duration_s")
            sub = sub.sort_values(key, ascending=False).groupby("video_id").head(2).head(per_category)
            tiles = []
            for r in sub.itertuples():
                vp = index.set_index("video_id").loc[r.video_id].video_path
                ref_idx = max(0, r.start_frame - int(1.5 * 30))
                ref, cur = read_frame(vp, ref_idx), read_frame(vp, r.min_frame)
                _, ref_pts = analyzer.analyze(ref)
                _, cur_pts = analyzer.analyze(cur)
                pair = np.hstack(
                    [
                        label_tile(face_crop(ref, ref_pts), [f"{r.video_id} kare {ref_idx}", "1.5 s once (normal)"]),
                        label_tile(
                            face_crop(cur, cur_pts),
                            [
                                f"kare {r.min_frame}  EAR {r.min_ear:.3f}",
                                f"smile {r.mouthSmile:.2f} down {r.eyeLookDown:.2f}",
                            ],
                            (120, 120, 255),
                        ),
                    ]
                )
                tiles.append(cv2.copyMakeBorder(pair, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255)))
            n = int((fp.category == cat).sum())
            img = montage(tiles, 2, f"Yanlis alarm: {FP_LABELS[cat]} ({n} adet) - sol: normal, sag: alarm ani")
            imwrite(OUT_DIR / f"fp_{cat}.png", img)

        # Kaçırılan kırpma örnekleri (en düşük EAR karesi)
        tiles = []
        for r in fn.sort_values("norm_ear", ascending=False).groupby("category").head(3).itertuples():
            vp = index.set_index("video_id").loc[r.video_id].video_path
            cur = read_frame(vp, r.min_frame)
            _, pts = analyzer.analyze(cur)
            tiles.append(
                label_tile(
                    face_crop(cur, pts),
                    [
                        f"{r.video_id} kare {r.min_frame}",
                        f"{FN_LABELS[r.category]}",
                        f"EAR {r.min_ear:.3f} esik {r.threshold:.3f}",
                    ],
                )
            )
        if tiles:
            imwrite(
                OUT_DIR / "fn_ornekler.png", montage(tiles, 4, f"Kacirilan kirpmalar ({len(fn)} adet): en kapali kare")
            )
    finally:
        analyzer.close()
    print(f"Çıktılar: {OUT_DIR}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-category", type=int, default=6, help="Her neden için gösterilecek örnek sayısı")
    main(ap.parse_args().per_category)
