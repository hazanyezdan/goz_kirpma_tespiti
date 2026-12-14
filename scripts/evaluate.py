"""Veri setinin tamamında EAR yöntemini ve Haar baseline'ı değerlendirir.

Adımlar:
 1) Sinyal çıkarımı: her video için kare bazlı EAR ve Haar skoru hesaplanır,
    results/cache/<video>.csv olarak saklanır (pahalı adım; bir kez yapılır).
 2) Izgara tarama: kalibre eşik oranları × N, sabit eşikler × N, Haar için N.
    Her ayar için tüm videolarda TP/FP/FN toplanır (mikro ortalama) ve
    precision / recall / F1 hesaplanır.
 3) Dürüst genelleme tahmini: "en iyi ayar" aynı veride seçilince sonuç
    iyimser olur. Bu yüzden video-dışarıda-bırak (LOVO) çapraz doğrulama da
    yapılır: ayar 7 videoda seçilir, 8. videoda ölçülür; 8 kez tekrarlanır. Her kişinin
    2 videosu olduğundan kişi-dışarıda-bırak (LOSO, 4 kat) da yapılır.
 4) Grafikler: EAR-zaman (etiketli kırpmalar işaretli), F1 ısı haritası,
    EAR vs Haar video bazında, açık/kapalı EAR dağılımı.

İki etiket politikası raporlanır:
  - all       : 408 etiketin tamamı (yarım kırpmalar dahil) -> ANA SONUÇ
  - full_only : yarım kırpmalar (göz tam kapanmayan) "önemsiz" sayılır

Kullanım:
    python scripts/evaluate.py                 # önbellek varsa kullanır
    python scripts/evaluate.py --recompute --workers 4
    python scripts/evaluate.py --tolerance-s 0.1
"""

from __future__ import annotations

import argparse
import itertools
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # ekransız ortamda da grafik üretilebilsin
import _bootstrap  # noqa: F401, E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from blink.baseline_haar import HAAR_THRESHOLD  # noqa: E402
from blink.config import DATA_DIR, RESULTS_DIR, ROOT_DIR, DetectorConfig, EvalConfig  # noqa: E402
from blink.detector import detect_blinks  # noqa: E402
from blink.metrics import match_blinks, match_blinks_iou  # noqa: E402

CACHE_DIR = RESULTS_DIR / "cache"
FIG_DIR = RESULTS_DIR / "figures"
# all: ana sonuç (birebir + tolerans) · full_only: yarım kırpmalar önemsiz ·
# paper: Soukupová (2016) tez protokolü, IoU > 0.2 birebir (yalnızca makaleyle kıyas için)
POLICIES = ("all", "full_only", "paper")
CV_POLICIES = ("all", "full_only")


# --- 1) Sinyal çıkarımı -----------------------------------------------------------


def _extract_one(args: tuple[str, str]) -> str:
    video_id, video_path = args
    # Her süreç kendi mediapipe örneğini yükler (süreçler arası paylaşılamaz).
    os.environ.setdefault("GLOG_minloglevel", "2")
    from blink.video import extract_signals

    df = extract_signals(ROOT_DIR / video_path, with_haar=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(CACHE_DIR / f"{video_id}.csv", index=False, float_format="%.5f")
    return (
        f"{video_id}: {len(df)} kare, yüz bulunan %{100 * df.face_found.mean():.1f}, "
        f"Haar yüz bulunan %{100 * df.haar_score.notna().mean():.1f}"
    )


def ensure_signals(index: pd.DataFrame, recompute: bool, workers: int) -> dict[str, pd.DataFrame]:
    todo = [
        (r.video_id, r.video_path)
        for r in index.itertuples()
        if recompute or not (CACHE_DIR / f"{r.video_id}.csv").exists()
    ]
    if todo:
        print(f"Sinyal çıkarımı: {len(todo)} video, {workers} süreç (MediaPipe + Haar)...")
        with ProcessPoolExecutor(max_workers=workers) as ex:
            for msg in ex.map(_extract_one, todo):
                print("  " + msg, flush=True)
    return {r.video_id: pd.read_csv(CACHE_DIR / f"{r.video_id}.csv") for r in index.itertuples()}


# --- 2) Izgara tarama --------------------------------------------------------------


def method_grid(ecfg: EvalConfig) -> list[dict]:
    """Denenecek tüm (yöntem, ayar) kombinasyonları."""
    grid = []
    for r, n in itertools.product(ecfg.ratios, ecfg.consec_values):
        grid.append({"method": "EAR", "mode": "calibrated", "param": r, "N": n})
    for th, n in itertools.product(ecfg.fixed_thresholds, ecfg.consec_values):
        grid.append({"method": "EAR", "mode": "fixed", "param": th, "N": n})
    for n in ecfg.consec_values:
        grid.append({"method": "Haar", "mode": "fixed", "param": HAAR_THRESHOLD, "N": n})
    return grid


def run_config(setting: dict, signals: pd.DataFrame, fps: float, base: DetectorConfig):
    """Bir ayarı bir videoda çalıştırır; tahmin aralıklarını ve eşiği döndürür."""
    if setting["mode"] == "calibrated":
        cfg = replace(base, threshold_mode="calibrated", threshold_ratio=setting["param"], consec_frames=setting["N"])
    else:
        cfg = replace(base, threshold_mode="fixed", fixed_threshold=setting["param"], consec_frames=setting["N"])
    col = "ear" if setting["method"] == "EAR" else "haar_score"
    blinks = detect_blinks(signals[col].to_numpy(), fps, cfg, signals["frame"].to_numpy())
    return [(b.start_frame, b.end_frame) for b in blinks]


def evaluate_grid(index, signals, labels, ecfg: EvalConfig, base: DetectorConfig) -> pd.DataFrame:
    """Her ayar × video × politika için TP/FP/FN tablosu."""
    rows = []
    grid = method_grid(ecfg)
    for k, setting in enumerate(grid):
        for v in index.itertuples():
            preds = run_config(setting, signals[v.video_id], v.fps, base)
            lab = labels[v.video_id]
            gts = list(zip(lab.start_frame, lab.end_frame))
            tol = int(round(ecfg.tolerance_s * v.fps))
            for pol in POLICIES:
                if pol == "paper":
                    m = match_blinks_iou(preds, gts, 0.2, (v.annot_start, v.annot_end))
                else:
                    ignore = (~lab.full_closure).tolist() if pol == "full_only" else None
                    m = match_blinks(preds, gts, tol, ignore, (v.annot_start, v.annot_end))
                rows.append(
                    {
                        **setting,
                        "video_id": v.video_id,
                        "subject": v.subject,
                        "policy": pol,
                        "TP": m.tp,
                        "FP": m.fp,
                        "FN": m.fn,
                    }
                )
        if k % 20 == 0:
            print(f"\r  ayar {k + 1}/{len(grid)}", end="", flush=True)
    print()
    return pd.DataFrame(rows)


def add_prf(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["precision"] = df.TP / (df.TP + df.FP).replace(0, np.nan)
    df["recall"] = df.TP / (df.TP + df.FN).replace(0, np.nan)
    df["F1"] = 2 * df.precision * df.recall / (df.precision + df.recall).replace(0, np.nan)
    return df.fillna({"precision": 0, "recall": 0, "F1": 0})


KEYS = ["method", "mode", "param", "N"]


def aggregate(per_video: pd.DataFrame) -> pd.DataFrame:
    """Videolar üzerinden mikro ortalama (TP/FP/FN toplanır, sonra P/R/F1)."""
    agg = per_video.groupby(["policy"] + KEYS, as_index=False)[["TP", "FP", "FN"]].sum()
    return add_prf(agg)


def leave_one_group_out(per_video: pd.DataFrame, family: dict, group_col: str) -> pd.DataFrame:
    """Ayarı eğitim gruplarında seçip dışarıda bırakılan grupta ölçer.

    group_col="video_id": video-dışarıda-bırak (LOVO, 8 kat).
    group_col="subject" : kişi-dışarıda-bırak (LOSO, 4 kat). Eyeblink8'de her kişinin
    2 videosu var; LOVO'da test edilen kişinin diğer videosu eğitimde kalır ve kişiye
    özgü göz yapısı ayar seçimine sızar. LOSO bu sızıntıyı engeller: yeni bir kişide
    beklenecek başarının daha dürüst tahminidir.
    """
    sub = per_video.copy()
    for k, v in family.items():
        sub = sub[sub[k] == v]
    rows = []
    for g in sorted(sub[group_col].unique()):
        train = add_prf(sub[sub[group_col] != g].groupby(KEYS, as_index=False)[["TP", "FP", "FN"]].sum())
        best = train.sort_values(["F1", "N"], ascending=[False, True]).iloc[0]
        test = sub[sub[group_col] == g]
        for k in KEYS:
            test = test[test[k] == best[k]]
        rows.append(
            {
                "group": g,
                "chosen_param": best["param"],
                "chosen_N": int(best["N"]),
                **test[["TP", "FP", "FN"]].sum().to_dict(),
            }
        )
    return add_prf(pd.DataFrame(rows))


def cv_summary(folds: pd.DataFrame) -> dict:
    """Katların TP/FP/FN toplamından mikro P/R/F1 ve seçilen ayarlar."""
    tp, fp, fn = folds.TP.sum(), folds.FP.sum(), folds.FN.sum()
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "precision": p,
        "recall": r,
        "F1": 2 * p * r / max(p + r, 1e-9),
        "worst_fold_F1": folds.F1.min(),
        "chosen_settings": ", ".join(sorted({f"{c:.2f}/N={n}" for c, n in zip(folds.chosen_param, folds.chosen_N)})),
    }


def subject_robustness(per_video: pd.DataFrame, family: dict, policy: str = "all") -> pd.DataFrame:
    """Her ayar için genel F1 ile kişi bazında F1'in ortalaması ve en kötüsü.

    Varsayılan ayar seçimi için kullanılır: bir arayüz varsayılanı tanımadığı yeni
    kişilerde de çalışmalı; bu yüzden yalnızca genel F1'e değil en kötü kişiye de bakılır.
    """
    sub = per_video[per_video.policy == policy]
    for k, v in family.items():
        sub = sub[sub[k] == v]
    per_subj = add_prf(sub.groupby(KEYS + ["subject"], as_index=False)[["TP", "FP", "FN"]].sum())
    overall = add_prf(sub.groupby(KEYS, as_index=False)[["TP", "FP", "FN"]].sum())
    stats = per_subj.groupby(KEYS).F1.agg(subject_mean_F1="mean", subject_min_F1="min").reset_index()
    wide = per_subj.pivot_table(index=KEYS, columns="subject", values="F1").add_prefix("F1_").reset_index()
    return overall[KEYS + ["precision", "recall", "F1"]].merge(stats, on=KEYS).merge(wide, on=KEYS)


def calib_sensitivity(
    index, signals, labels, ecfg: EvalConfig, base: DetectorConfig, seconds_list: list[float]
) -> pd.DataFrame:
    """Kalibrasyon süresinin etkisi: her süre için tüm oran × N ızgarası + LOVO/LOSO.

    NEDEN: Kalibrasyon penceresi temsilî değilse (kişi kameraya bakmıyorsa) açık göz
    EAR'ı yanlış ölçülür ve eşik kayar. Süreyi uzatmak bu riski azaltır ama ilk
    sonucu geciktirir; bu ödünleşimi ölçüyoruz.
    """
    rows = []
    for sec in seconds_list:
        b = replace(base, calib_seconds=sec)
        sub_cfg = EvalConfig(
            tolerance_s=ecfg.tolerance_s, ratios=ecfg.ratios, fixed_thresholds=[], consec_values=ecfg.consec_values
        )
        pv = evaluate_grid(index, signals, labels, sub_cfg, b)
        pv = pv[(pv.policy == "all") & (pv["mode"] == "calibrated")]
        agg = add_prf(pv.groupby(KEYS, as_index=False)[["TP", "FP", "FN"]].sum())
        best = agg.sort_values(["F1", "N"], ascending=[False, True]).iloc[0]
        dflt = agg[np.isclose(agg.param, base.threshold_ratio) & (base.consec_frames == agg.N)].iloc[0]
        fam = {"method": "EAR", "mode": "calibrated"}
        lovo = cv_summary(leave_one_group_out(pv, fam, "video_id"))
        loso = cv_summary(leave_one_group_out(pv, fam, "subject"))
        rows.append(
            {
                "calib_seconds": sec,
                "default_F1": dflt.F1,
                "best_param": best.param,
                "best_N": int(best.N),
                "best_F1": best.F1,
                "LOVO_F1": lovo["F1"],
                "LOSO_F1": loso["F1"],
                "LOSO_worst_subject_F1": loso["worst_fold_F1"],
            }
        )
    return pd.DataFrame(rows)


# Soukupová'nın tezi / teknik raporu (CTU-CMP-2016-05, Tablo 5.1): Eyeblink8 üzerinde en
# yüksek F1'i veren çalışma noktaları. CVWW 2016 makalesi aynı sonuçları yalnızca grafik
# (Şekil 8b) olarak verir; sayılar bu tablodan alınmıştır. Eşik, test verisinde seçilmiştir.
# Landmark: Intraface (tez Bölüm 5.2). Tez, protokoller farklı olduğu için diğer yöntemlerle
# karşılaştırmanın "yalnızca açıklayıcı" olduğunu belirtir; bu kıyas da öyledir.
PAPER_EYEBLINK8 = [
    {
        "kaynak": "Soukupová (2016), EAR eşikleme",
        "landmark": "Intraface",
        "precision": 0.779,
        "recall": 0.779,
        "not": "eşik 0.08, test verisinde en iyi F1 noktası",
    },
    {
        "kaynak": "Soukupová (2016), EAR SVM",
        "landmark": "Intraface",
        "precision": 0.943,
        "recall": 0.962,
        "not": "13 karelik (±6) EAR penceresi, ZJU+Silesian ile eğitim (çapraz veri seti)",
    },
]


def paper_comparison(agg: pd.DataFrame, base: DetectorConfig) -> pd.DataFrame:
    """Bizim sonuçlarımızı tezin protokolüyle (IoU > 0.2, birebir) puanlayıp makale sayılarıyla
    yan yana koyar. Protokolün etkisini görmek için aynı ayarın bizim ana protokolümüzdeki
    (±0.2 s tolerans) F1'i de ayrı sütunda verilir.
    """
    rows = [{**r, "F1": 2 * r["precision"] * r["recall"] / (r["precision"] + r["recall"])} for r in PAPER_EYEBLINK8]

    def pick(policy: str, mode: str, param: float | None, n: int | None) -> pd.Series:
        sel = agg[(agg.policy == policy) & (agg.method == "EAR") & (agg["mode"] == mode)]
        if n is not None:
            sel = sel[n == sel.N]
        if param is not None:
            return sel[np.isclose(sel.param, param)].iloc[0]
        return sel.sort_values(["F1", "N"], ascending=[False, True]).iloc[0]

    # 1) Makaledeki eşiklemenin karşılığı: kare bazlı sabit eşik (N=1), eşik test verisinde
    #    (makale protokolüyle) seçilir; makale de böyle yapmıştır.
    thr = pick("paper", "fixed", None, 1)
    # 2) Bizim varsayılanımız: ayar bu protokole göre seçilmedi.
    dflt = pick("paper", "calibrated", base.threshold_ratio, base.consec_frames)
    for label, r, note in (
        (
            "Bizim, EAR sabit eşik (N=1)",
            thr,
            f"eşik {thr.param:.2f}; makaledeki eşiklemenin karşılığı, test verisinde en iyi eşik",
        ),
        (
            "Bizim, EAR kalibre (varsayılan)",
            dflt,
            f"oran {dflt.param:.2f}, N={int(dflt.N)}; ayar bu protokole göre seçilmedi",
        ),
    ):
        own = pick("all", r["mode"], r.param, int(r.N))
        rows.append(
            {
                "kaynak": label,
                "landmark": "MediaPipe",
                "precision": r.precision,
                "recall": r.recall,
                "F1": r.F1,
                "F1_bizim_protokol": own.F1,
                "not": note,
            }
        )
    cols = ["kaynak", "landmark", "precision", "recall", "F1", "F1_bizim_protokol", "not"]
    return pd.DataFrame(rows).reindex(columns=cols).round(3)


# --- 4) Grafikler ------------------------------------------------------------------


def plot_signal(video_id, sig, lab, fps, ear_preds, ear_thr, haar_preds, window_s, out: Path):
    """EAR ve Haar sinyalini, etiketli ve tespit edilen kırpmalarla çizer."""
    first = lab.start_frame.min() if len(lab) else 0
    f0 = max(0, int(first - 2 * fps))
    f1 = f0 + int(window_s * fps)
    s = sig[(sig.frame >= f0) & (sig.frame < f1)]
    t = s.frame / fps
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 5.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
    for a in (ax1, ax2):
        for r in lab.itertuples():
            if f0 <= r.end_frame and r.start_frame < f1:
                a.axvspan(
                    r.start_frame / fps,
                    (r.end_frame + 1) / fps,
                    color="#f4a261" if r.full_closure else "#e9c46a",
                    alpha=0.35,
                    lw=0,
                )
    ax1.plot(t, s.ear, color="#1d3557", lw=1, label="EAR (iki göz ort.)")
    ax1.axhline(ear_thr, color="#e63946", ls="--", lw=1, label=f"eşik = {ear_thr:.3f}")
    for a, b in ear_preds:
        if f0 <= b and a < f1:
            ax1.plot([a / fps, (b + 1) / fps], [0.02, 0.02], color="#2a9d8f", lw=4, solid_capstyle="butt")
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    handles = ax1.get_legend_handles_labels()[0] + [
        Line2D([], [], color="#2a9d8f", lw=4, label="tespit edilen kırpma"),
        Patch(color="#f4a261", alpha=0.5, label="etiketli kırpma"),
        Patch(color="#e9c46a", alpha=0.5, label="etiketli yarım kırpma"),
    ]
    ax1.set_ylabel("EAR")
    ax1.set_ylim(0, max(0.45, np.nanmax(s.ear) * 1.05 if len(s) else 0.45))
    ax1.legend(handles=handles, loc="upper right", fontsize=8, ncol=5)
    ax1.set_title(f"{video_id}: EAR-zaman ({window_s:.0f} s pencere)")
    ax2.step(t, s.haar_score, where="post", color="#6d597a", lw=1)
    for a, b in haar_preds:
        if f0 <= b and a < f1:
            ax2.plot([a / fps, (b + 1) / fps], [-0.1, -0.1], color="#2a9d8f", lw=4, solid_capstyle="butt")
    ax2.set_yticks([0, 0.5, 1])
    ax2.set_yticklabels(["0 göz", "1 göz", "2 göz"])
    ax2.set_ylim(-0.25, 1.15)
    ax2.set_ylabel("Haar")
    ax2.set_xlabel("zaman (s)")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)


def plot_heatmap(agg: pd.DataFrame, out: Path) -> None:
    sub = agg[(agg.policy == "all") & (agg.method == "EAR")]
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
    for ax, mode, xl in zip(axes, ("calibrated", "fixed"), ("eşik oranı (× açık göz EAR)", "sabit eşik")):
        piv = sub[sub["mode"] == mode].pivot(index="N", columns="param", values="F1")
        # Renk aralığı dar tutulur: F1 farkları 0.7-0.95 arasında, 0-1 ölçeğinde görünmezdi.
        im = ax.imshow(piv.values, cmap="viridis", vmin=0.7, vmax=0.95, aspect="auto")
        ax.set_xticks(range(len(piv.columns)), [f"{c:.2f}" for c in piv.columns])
        ax.set_yticks(range(len(piv.index)), piv.index)
        for (i, j), val in np.ndenumerate(piv.values):
            ax.text(j, i, f"{val:.2f}", ha="center", va="center", fontsize=8, color="white" if val < 0.85 else "black")
        ax.set_xlabel(xl)
        ax.set_ylabel("N (ardışık kare)")
        ax.set_title(f"EAR F1 — {'kalibre' if mode == 'calibrated' else 'sabit'} eşik")
    fig.colorbar(im, ax=axes, shrink=0.8, label="F1")
    fig.savefig(out, dpi=130, bbox_inches="tight")
    plt.close(fig)


def plot_per_video(pv: pd.DataFrame, out: Path) -> None:
    piv = pv.pivot(index="video_id", columns="label", values="F1")
    ax = piv.plot.bar(figsize=(10, 3.8), color=["#2a9d8f", "#6d597a", "#e9c46a"][: piv.shape[1]], width=0.8)
    ax.set_ylabel("F1")
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("")
    ax.set_title("Video bazında F1: EAR vs Haar (her yöntem kendi en iyi ayarında)")
    ax.legend(fontsize=8, loc="lower right")
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.savefig(out, dpi=130)
    plt.close()


def plot_ear_distribution(index, signals, labels, out: Path) -> None:
    """Etiketli açık vs tam kapalı karelerde EAR dağılımı (eşik seçimini gerekçelendirir)."""
    open_v, blink_v = [], []
    for v in index.itertuples():
        s = signals[v.video_id].set_index("frame")
        in_blink = np.zeros(len(s), bool)
        for r in labels[v.video_id].itertuples():
            in_blink[r.start_frame : r.end_frame + 1] = True
        annot = (s.index >= v.annot_start) & (s.index <= v.annot_end)
        # Normalize EAR: kişiler arası farkı kaldırmak için videonun açık göz medyanına böl.
        med = np.nanmedian(s.ear[annot & ~in_blink])
        e = s.ear / med
        open_v.append(e[annot & ~in_blink].dropna())
        # Kırpma aralığının ortasındaki kare: göz en kapalı hâline en yakın an.
        for r in labels[v.video_id].itertuples():
            seg = e.loc[r.start_frame : r.end_frame].dropna()
            if len(seg):
                blink_v.append(seg.min())
    fig, ax = plt.subplots(figsize=(8, 3.5))
    bins = np.linspace(0, 1.6, 81)
    ax.hist(np.concatenate(open_v), bins=bins, density=True, alpha=0.6, color="#1d3557", label="açık göz kareleri")
    ax.hist(blink_v, bins=bins, density=True, alpha=0.6, color="#e63946", label="kırpma başına en düşük EAR")
    ax.set_xlabel("normalize EAR (EAR / kişinin açık göz medyanı)")
    ax.set_ylabel("yoğunluk")
    ax.set_title("Açık göz ve kırpma EAR dağılımı (tüm Eyeblink8)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)


# --- Ana akış ----------------------------------------------------------------------


def fmt_row(r) -> str:
    return (
        f"{r['method']:<5} {r['mode']:<10} {r['param']:>5.2f}  N={int(r['N'])}  "
        f"TP={int(r.TP):3d} FP={int(r.FP):3d} FN={int(r.FN):3d}  "
        f"P={r.precision:.3f} R={r.recall:.3f} F1={r.F1:.3f}"
    )


def to_markdown(df: pd.DataFrame) -> str:
    """tabulate bağımlılığı olmadan basit Markdown tablosu."""
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c, x in zip(cols, r):
            if c in ("TP", "FP", "FN", "N"):
                cells.append(str(int(x)))  # sayımlar tam sayı gösterilsin
            elif isinstance(x, (float, np.floating)):
                cells.append(f"{x:.3f}")
            else:
                cells.append(str(x))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    ecfg = EvalConfig()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels-dir", type=Path, default=DATA_DIR / "labels")
    ap.add_argument("--recompute", action="store_true", help="Sinyal önbelleğini yeniden hesapla")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--tolerance-s", type=float, default=ecfg.tolerance_s, help="Eşleştirme toleransı (s)")
    ap.add_argument("--ratios", type=float, nargs="+", default=ecfg.ratios)
    ap.add_argument("--fixed-thresholds", type=float, nargs="+", default=ecfg.fixed_thresholds)
    ap.add_argument("--consec-values", type=int, nargs="+", default=ecfg.consec_values)
    ap.add_argument(
        "--calib-seconds-values",
        type=float,
        nargs="+",
        default=[3.0, 5.0, 10.0],
        help="Kalibrasyon süresi duyarlılık analizi için denenecek süreler",
    )
    ap.add_argument("--plot-window-s", type=float, default=40.0)
    args = ap.parse_args()
    ecfg = EvalConfig(
        tolerance_s=args.tolerance_s,
        ratios=args.ratios,
        fixed_thresholds=args.fixed_thresholds,
        consec_values=args.consec_values,
    )
    base = DetectorConfig()

    index = pd.read_csv(args.labels_dir / "index.csv")
    labels = {r.video_id: pd.read_csv(ROOT_DIR / r.label_path) for r in index.itertuples()}
    signals = ensure_signals(index, args.recompute, args.workers)
    RESULTS_DIR.mkdir(exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Değerlendirme: {len(index)} video, {index.n_blinks.sum()} etiketli kırpma, tolerans {ecfg.tolerance_s} s")
    per_video = evaluate_grid(index, signals, labels, ecfg, base)
    per_video.to_csv(RESULTS_DIR / "eval_per_video_all_settings.csv", index=False)
    agg = aggregate(per_video)
    agg.round(4).to_csv(RESULTS_DIR / "eval_grid.csv", index=False)

    # En iyi ayarlar (eşitlikte daha küçük N: daha hızlı tepki).
    families = {
        "EAR kalibre": {"method": "EAR", "mode": "calibrated"},
        "EAR sabit": {"method": "EAR", "mode": "fixed"},
        "Haar": {"method": "Haar"},
    }
    best_rows, cv_rows, fold_rows = [], [], []
    for pol in POLICIES:
        a = agg[agg.policy == pol]
        for name, fam in families.items():
            sub = a.copy()
            for k, v in fam.items():
                sub = sub[sub[k] == v]
            best = sub.sort_values(["F1", "N"], ascending=[False, True]).iloc[0]
            best_rows.append(
                {
                    "policy": pol,
                    "family": name,
                    **best[KEYS + ["TP", "FP", "FN", "precision", "recall", "F1"]].to_dict(),
                }
            )
            if pol not in CV_POLICIES:
                continue
            for cv, col in (("LOVO", "video_id"), ("LOSO", "subject")):
                folds = leave_one_group_out(per_video[per_video.policy == pol], fam, col)
                cv_rows.append({"cv": cv, "policy": pol, "family": name, **cv_summary(folds)})
                fold_rows.append(folds.assign(cv=cv, policy=pol, family=name))
    best_df = pd.DataFrame(best_rows)
    cv_df = pd.DataFrame(cv_rows)
    folds_df = pd.concat(fold_rows)
    best_df.round(4).to_csv(RESULTS_DIR / "best_settings.csv", index=False)
    cv_df.round(4).to_csv(RESULTS_DIR / "cv_results.csv", index=False)
    folds_df.round(4).to_csv(RESULTS_DIR / "cv_folds.csv", index=False)
    robust = subject_robustness(per_video, families["EAR kalibre"])
    robust.round(4).to_csv(RESULTS_DIR / "subject_robustness.csv", index=False)
    paper_df = paper_comparison(agg, base)
    paper_df.to_csv(RESULTS_DIR / "paper_comparison.csv", index=False)

    # Varsayılan ayar (config.py: oran 0.75, N=2) ve Haar varsayılanı (N=2).
    a_all = agg[agg.policy == "all"]
    default = a_all[
        (a_all.method == "EAR")
        & (a_all["mode"] == "calibrated")
        & np.isclose(a_all.param, base.threshold_ratio)
        & (base.consec_frames == a_all.N)
    ]

    # Video bazında: en iyi EAR kalibre vs en iyi Haar (policy=all).
    pv_rows = []
    for name in ("EAR kalibre", "Haar"):
        b = best_df[(best_df.policy == "all") & (best_df.family == name)].iloc[0]
        sel = per_video[(per_video.policy == "all")]
        for k in KEYS:
            sel = sel[sel[k] == b[k]]
        sel = add_prf(sel)
        sel["label"] = f"{name} ({b['param']:.2f}, N={int(b['N'])})"
        pv_rows.append(sel)
    pv = pd.concat(pv_rows)
    pv[["label", "video_id", "TP", "FP", "FN", "precision", "recall", "F1"]].round(4).to_csv(
        RESULTS_DIR / "per_video_best.csv", index=False
    )

    # Grafikler
    plot_heatmap(agg, FIG_DIR / "f1_heatmap.png")
    plot_per_video(pv, FIG_DIR / "ear_vs_haar_per_video.png")
    plot_ear_distribution(index, signals, labels, FIG_DIR / "ear_distribution.png")
    be = best_df[(best_df.policy == "all") & (best_df.family == "EAR kalibre")].iloc[0]
    bh = best_df[(best_df.policy == "all") & (best_df.family == "Haar")].iloc[0]
    ear_set = {"method": "EAR", "mode": "calibrated", "param": be["param"], "N": int(be["N"])}
    haar_set = {"method": "Haar", "mode": "fixed", "param": HAAR_THRESHOLD, "N": int(bh["N"])}
    from blink.calibration import robust_open_eye_ear

    for v in index.itertuples():
        sig = signals[v.video_id]
        ear_preds = run_config(ear_set, sig, v.fps, base)
        haar_preds = run_config(haar_set, sig, v.fps, base)
        calib = sig[sig.frame / v.fps < base.calib_seconds].ear
        thr = be["param"] * robust_open_eye_ear(calib.to_numpy(), base.calib_trim_percent)
        plot_signal(
            v.video_id,
            sig,
            labels[v.video_id],
            v.fps,
            ear_preds,
            thr,
            haar_preds,
            args.plot_window_s,
            FIG_DIR / f"ear_time_{v.video_id}.png",
        )

    # Rapor
    show = ["family", "param", "N", "TP", "FP", "FN", "precision", "recall", "F1"]
    report = [
        "# Değerlendirme sonuçları (Eyeblink8)",
        f"\nVideo: {len(index)}, etiketli kırpma: {int(index.n_blinks.sum())} "
        f"(yarım: {int(index.n_partial.sum())}), tolerans: {ecfg.tolerance_s} s, mikro ortalama.\n",
        "## En iyi ayarlar — tüm etiketler (policy=all)\n",
        to_markdown(best_df[best_df.policy == "all"][show]),
        "\n## En iyi ayarlar — yarım kırpmalar hariç (policy=full_only)\n",
        to_markdown(best_df[best_df.policy == "full_only"][show]),
        "\n## Çapraz doğrulama: video-dışarıda-bırak (LOVO, 8 kat) ve kişi-dışarıda-bırak (LOSO, 4 kat)\n",
        to_markdown(
            cv_df[
                [
                    "cv",
                    "policy",
                    "family",
                    "TP",
                    "FP",
                    "FN",
                    "precision",
                    "recall",
                    "F1",
                    "worst_fold_F1",
                    "chosen_settings",
                ]
            ]
        ),
        "\n## LOSO katları (policy=all)\n",
        to_markdown(
            folds_df[(folds_df.cv == "LOSO") & (folds_df.policy == "all")][
                ["family", "group", "chosen_param", "chosen_N", "TP", "FP", "FN", "precision", "recall", "F1"]
            ]
        ),
        "\n## Kişi bazında sağlamlık (EAR kalibre, policy=all; ilk 10, en kötü kişi F1'ine göre)\n",
        to_markdown(robust.sort_values(["subject_min_F1", "F1"], ascending=False).head(10)),
        "\n## Soukupová & Čech (2016) ile karşılaştırma (tez protokolü: IoU > 0.2, birebir; "
        "makale sayıları CTU-CMP-2016-05 Tablo 5.1, Intraface)\n",
        to_markdown(paper_df),
        f"\n## Varsayılan ayar (config.py: kalibre, oran {base.threshold_ratio}, N={base.consec_frames}, "
        f"kalibrasyon {base.calib_seconds:g} s), policy=all\n",
        to_markdown(default[["param", "N", "TP", "FP", "FN", "precision", "recall", "F1"]]),
        "\n## Video bazında (en iyi EAR kalibre vs en iyi Haar), policy=all\n",
        to_markdown(pv[["label", "video_id", "TP", "FP", "FN", "precision", "recall", "F1"]]),
    ]
    sens = calib_sensitivity(index, signals, labels, ecfg, base, args.calib_seconds_values)
    sens.round(4).to_csv(RESULTS_DIR / "calib_sensitivity.csv", index=False)
    report += [
        f"\n## Kalibrasyon süresi duyarlılığı (policy=all; default = oran {base.threshold_ratio}, "
        f"N={base.consec_frames})\n",
        to_markdown(sens),
    ]
    face = pd.DataFrame(
        [
            {
                "video_id": k,
                "mediapipe_face_%": 100 * s.face_found.mean(),
                "haar_face_%": 100 * s.haar_score.notna().mean(),
            }
            for k, s in signals.items()
        ]
    )
    report += ["\n## Yüz bulunma oranı (%)\n", to_markdown(face.round(2))]
    (RESULTS_DIR / "results.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    print("\n=== En iyi ayarlar (policy=all) ===")
    best = agg[agg.policy == "all"].sort_values("F1", ascending=False).groupby(["method", "mode"]).head(1)
    for _, r in best.iterrows():
        print(fmt_row(r))
    print("\n=== Çapraz doğrulama (LOVO / LOSO) ===")
    print(cv_df.drop(columns=["chosen_settings"]).round(3).to_string(index=False))
    print("\n=== Kişi bazında sağlamlık (EAR kalibre, en kötü kişi F1'ine göre ilk 8) ===")
    print(robust.sort_values(["subject_min_F1", "F1"], ascending=False).head(8).round(3).to_string(index=False))
    print("\n=== Makale karşılaştırması ===")
    print(paper_df.to_string(index=False))
    print("\n=== Kalibrasyon süresi duyarlılığı ===")
    print(sens.round(3).to_string(index=False))
    print(f"\nÇıktılar: {RESULTS_DIR}  (rapor: results.md)")


if __name__ == "__main__":
    main()
