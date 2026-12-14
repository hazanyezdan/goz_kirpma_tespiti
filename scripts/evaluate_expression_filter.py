"""İfade filtresinin (gülümseme / aşağı bakma) dürüst ölçümü: tüm veri ve LOSO.

Filtrenin varsayılan eşikleri (src/blink/expression.py) Eyeblink8'in 8 videosuna
bakılarak seçildi. Aynı veride ölçülen iyileşme bu yüzden iyimserdir. Bu script:

  1. Her videoda kare bazlı EAR + ifade skorlarını çıkarır (önbellek:
     results/cache/expression/<video>.csv; ilk çalıştırmada birkaç dakika sürer).
  2. Varsayılan dedektörü (DetectorConfig()) BlinkPipeline'ın filtre mantığıyla
     birebir aynı şekilde çalıştırır ve her kırpma için filtrenin baktığı
     özellikleri kaydeder (önce/sırasında gülümseme ve aşağı bakış, en düşük
     normalize EAR, süre). Filtre yalnızca sayılan kırpmayı geri aldığı için
     dedektörün kendisi eşiklerden etkilenmez; bu sayede her eşik kombinasyonu
     ExpressionFilter.verdict() ile hızlıca yeniden değerlendirilir.
  3. Eşik ızgarasında:
       - Tüm veri: varsayılan eşikler ve (iyimser) en iyi eşikler,
       - LOSO (4 kat): eşikler 3 kişide seçilir, dışarıda kalan 4. kişide ölçülür.
     Filtre kapalı sonuç her iki durumda da aynıdır (ayarlanacak bir şey yok).

Çıktılar:
    results/expression_filter_summary.csv  (özet tablo)
    results/expression_filter_loso.csv     (LOSO katları ve seçilen eşikler)

Kullanım:
    python scripts/evaluate_expression_filter.py
"""

from __future__ import annotations

import itertools
import sys
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from blink.config import DATA_DIR, RESULTS_DIR, ROOT_DIR, DetectorConfig, EvalConfig, LandmarkerConfig  # noqa: E402
from blink.detector import BlinkDetector  # noqa: E402
from blink.expression import ExpressionFilter, expression_scores  # noqa: E402
from blink.metrics import match_blinks  # noqa: E402
from blink.pipeline import BlinkPipeline  # noqa: E402
from blink.video import FrameInfo, FrameProcessor, iter_video  # noqa: E402

CACHE = RESULTS_DIR / "cache" / "expression"

# Taranan eşikler. Varsayılan değerler (expression.py) her listede var.
GRID = {
    "smile_t": [0.3, 0.4, 0.5, 0.6, 0.7],
    "smile_min_norm": [0.25, 0.35, 0.45, 0.55],
    "look_down_t": [0.2, 0.3, 0.4, 0.5],
    "look_down_max_during": [0.4, 0.5, 0.6, 0.8],
    "down_min_norm": [0.35, 0.45, 0.55],
}
DEFAULT_PARAMS = {k: getattr(ExpressionFilter(), k) for k in GRID}


# --------------------------------------------------------------------------- 1. sinyaller
def frame_signals(video_id: str, video_path: str) -> pd.DataFrame:
    """Kare bazlı EAR + gülümseme + aşağı bakış skoru (önbellekli)."""
    path = CACHE / f"{video_id}.csv"
    if path.exists():
        return pd.read_csv(path)
    CACHE.mkdir(parents=True, exist_ok=True)
    proc = FrameProcessor(LandmarkerConfig(output_blendshapes=True))
    rows = []
    try:
        for i, t, frame in iter_video(ROOT_DIR / video_path):
            info = proc.process(frame, i, t)
            smile, down = expression_scores(info.blendshapes)
            rows.append((i, t, info.ear, smile, down))
    finally:
        proc.close()
    df = pd.DataFrame(rows, columns=["frame", "t", "ear", "smile", "down"])
    df.to_csv(path, index=False)
    print(f"  {video_id}: {len(df)} kare çıkarıldı", flush=True)
    return df


# --------------------------------------------------------------------------- 2. özellikler
class _ReplayProcessor:
    """Önbellekteki kare sinyallerini FrameProcessor gibi sunar (MediaPipe çalışmaz)."""

    def __init__(self, df: pd.DataFrame) -> None:
        self.ear = df.ear.to_numpy(float)
        self.smile = df.smile.to_numpy(float)
        self.down = df.down.to_numpy(float)

    def process(self, frame, i: int, t: float) -> FrameInfo:
        e = self.ear[i]
        bs = {
            "mouthSmileLeft": self.smile[i],
            "mouthSmileRight": self.smile[i],
            "eyeLookDownLeft": self.down[i],
            "eyeLookDownRight": self.down[i],
        }
        return FrameInfo(i, t, None, e, e, e, blendshapes=bs)

    def close(self) -> None:
        pass


class _RecordingFilter(ExpressionFilter):
    """Hiçbir kırpmayı silmez; her kararda filtrenin gördüğü özellikleri kaydeder."""

    STATE = ("pre_smile", "pre_down", "max_smile", "max_down", "min_norm", "t_start", "t_last")

    def __post_init__(self) -> None:
        super().__post_init__()
        self.records: list[dict] = []

    def verdict(self) -> str | None:
        if self.pre_smile is not None:
            self.records.append({k: getattr(self, k) for k in self.STATE})
        return None


def blink_features(df: pd.DataFrame, cfg: DetectorConfig) -> tuple[list[tuple[int, int]], list[dict | None]]:
    """Varsayılan dedektörün kırpmaları ve her biri için filtre özellikleri.

    BlinkPipeline'ın kendisi kullanılır (yalnızca kare kaynağı önbellektir), yani
    canlı uygulamadaki filtre akışıyla aynıdır. Kalibrasyon sırasında tamponlanıp
    sonradan sayılan kırpmalara filtre uygulanmaz; onların özelliği None'dır.
    """
    # MediaPipe yüklenmesin diye __init__ atlanır; alanlar BlinkPipeline.__init__ ile aynı.
    pipe = BlinkPipeline.__new__(BlinkPipeline)
    pipe.method, pipe.base_cfg = "EAR", cfg
    rec = _RecordingFilter(held_s=cfg.long_closure_s)
    pipe.expr, pipe.suppressed, pipe._owns_proc = rec, [], True
    pipe.proc = _ReplayProcessor(df)
    pipe.det = BlinkDetector(cfg)
    pipe.history_s, pipe.history, pipe.last_info = 10.0, deque(), None

    blinks, feats = [], []
    t = df.t.to_numpy(float)
    for i in range(len(df)):
        n_before = len(rec.records)
        _, done = pipe.step(None, i, float(t[i]))
        new = rec.records[n_before:]
        # verdict() kırpma başına bir kez çağrılır; filtre dışı (kalibrasyon) kırpmada hiç çağrılmaz.
        if new:
            assert len(new) == len(done)
        for k, b in enumerate(done):
            blinks.append((b.start_frame, b.end_frame))
            feats.append(new[k] if new else None)
    for b in pipe.det.finalize():
        blinks.append((b.start_frame, b.end_frame))
        feats.append(None)
    return blinks, feats


def verdicts(feats: list[dict | None], params: dict, held_s: float) -> np.ndarray:
    """Her kırpma için filtre kararı: True = sayılmaz (ifade)."""
    f = ExpressionFilter(held_s=held_s, **params)
    out = np.zeros(len(feats), dtype=bool)
    for k, ft in enumerate(feats):
        if ft is None:
            continue
        for name, val in ft.items():
            setattr(f, name, val)
        out[k] = f.verdict() is not None
    return out


# --------------------------------------------------------------------------- 3. ölçüm
def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / max(tp + fp, 1)
    r = tp / max(tp + fn, 1)
    return {"TP": tp, "FP": fp, "FN": fn, "precision": p, "recall": r, "F1": 2 * p * r / max(p + r, 1e-9)}


def main() -> None:
    index = pd.read_csv(DATA_DIR / "labels" / "index.csv")
    cfg = DetectorConfig()
    tol_s = EvalConfig().tolerance_s
    print("Kare sinyalleri (önbellek: results/cache/expression/)", flush=True)
    videos = []
    for v in index.itertuples():
        df = frame_signals(v.video_id, v.video_path)
        blinks, feats = blink_features(df, cfg)
        lab = pd.read_csv(ROOT_DIR / v.label_path)
        videos.append(
            {
                "video_id": v.video_id,
                "subject": v.subject,
                "blinks": blinks,
                "feats": feats,
                "gts": list(zip(lab.start_frame, lab.end_frame)),
                "tol": int(round(tol_s * v.fps)),
                "range": (v.annot_start, v.annot_end),
            }
        )

    # Her video ve her eşik kombinasyonu için TP/FP/FN (filtre kapalı = hiçbir şey silinmez).
    combos = [dict(zip(GRID, vals)) for vals in itertools.product(*GRID.values())]
    rows = []
    for v in videos:

        def score(drop: np.ndarray, v: dict = v) -> tuple[int, int, int]:
            preds = [b for b, d in zip(v["blinks"], drop) if not d]
            m = match_blinks(preds, v["gts"], v["tol"], valid_range=v["range"])
            return m.tp, m.fp, m.fn

        rows.append(
            {
                "video_id": v["video_id"],
                "subject": v["subject"],
                "combo": -1,
                **dict(zip(("TP", "FP", "FN"), score(np.zeros(len(v["blinks"]), bool)))),
            }
        )
        cache: dict[bytes, tuple] = {}
        for c, params in enumerate(combos):
            drop = verdicts(v["feats"], params, cfg.long_closure_s)
            key = drop.tobytes()
            if key not in cache:
                cache[key] = score(drop)
            rows.append(
                {
                    "video_id": v["video_id"],
                    "subject": v["subject"],
                    "combo": c,
                    **dict(zip(("TP", "FP", "FN"), cache[key])),
                }
            )
    per = pd.DataFrame(rows)
    default_c = combos.index(DEFAULT_PARAMS)

    def totals(df: pd.DataFrame) -> pd.DataFrame:
        g = df.groupby("combo")[["TP", "FP", "FN"]].sum()
        return pd.DataFrame([{"combo": c, **prf(*r)} for c, r in zip(g.index, g.to_numpy())])

    def pick(train: pd.DataFrame) -> int:
        """Eğitimde en yüksek F1. Eşitlikte varsayılan eşikler, sonra az FN tercih edilir."""
        t = totals(train[train.combo >= 0])
        t["is_default"] = t.combo == default_c
        return int(
            t.sort_values(["F1", "is_default", "FN", "combo"], ascending=[False, False, True, True]).iloc[0].combo
        )

    summary = []
    allv = totals(per)
    off = allv[allv.combo == -1].iloc[0]
    summary.append({"değerlendirme": "Tüm veri", "filtre": "kapalı", **off.drop("combo").to_dict()})
    summary.append(
        {
            "değerlendirme": "Tüm veri",
            "filtre": "açık (varsayılan eşikler)",
            **allv[allv.combo == default_c].iloc[0].drop("combo").to_dict(),
        }
    )
    best_c = pick(per)
    summary.append(
        {
            "değerlendirme": "Tüm veri",
            "filtre": "açık (bu veride en iyi eşikler, iyimser)",
            **allv[allv.combo == best_c].iloc[0].drop("combo").to_dict(),
        }
    )

    folds = []
    for s in sorted(per.subject.unique()):
        c = pick(per[per.subject != s])
        test = per[per.subject == s]
        on = test[test.combo == c][["TP", "FP", "FN"]].sum()
        offt = test[test.combo == -1][["TP", "FP", "FN"]].sum()
        folds.append(
            {
                "test_kişi": s,
                **{f"kapalı_{k}": int(offt[k]) for k in ("TP", "FP", "FN")},
                **{f"açık_{k}": int(on[k]) for k in ("TP", "FP", "FN")},
                "kapalı_F1": prf(*offt)["F1"],
                "açık_F1": prf(*on)["F1"],
                "seçilen_varsayılan_mı": c == default_c,
                **combos[c],
            }
        )
    folds = pd.DataFrame(folds)
    for name, pre in (("kapalı", "kapalı_"), ("açık (eşikler 3 kişide seçildi)", "açık_")):
        tp, fp, fn = (int(folds[pre + k].sum()) for k in ("TP", "FP", "FN"))
        summary.append({"değerlendirme": "LOSO (4 kat)", "filtre": name, **prf(tp, fp, fn)})
    summary = pd.DataFrame(summary)

    RESULTS_DIR.mkdir(exist_ok=True)
    summary.round(4).to_csv(RESULTS_DIR / "expression_filter_summary.csv", index=False)
    folds.round(4).to_csv(RESULTS_DIR / "expression_filter_loso.csv", index=False)
    pd.set_option("display.width", 200)
    print("\nÖzet (tolerans", tol_s, "s, mikro toplam):")
    print(summary.round(3).to_string(index=False))
    print("\nLOSO katları:")
    print(folds.round(3).to_string(index=False))
    print("\nBu veride en iyi eşikler:", combos[best_c], "| varsayılan:", DEFAULT_PARAMS)
    print(f"Izgara: {len(combos)} eşik kombinasyonu")


if __name__ == "__main__":
    main()
