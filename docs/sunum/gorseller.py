"""Sunum için yeni görselleri üretir (docs/sunum/img/).

Gerçek veriden çizilenler (kalibrasyon grafiği) results/cache/ önbelleğini kullanır.
Diğerleri kavramsal şemalardır; slaytta "örnek" diye belirtilir.

Çalıştırma: python docs/sunum/gorseller.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import sys  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from blink.calibration import Calibrator  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "img"
PINK = "#D94A7A"
PINK_L = "#F7D3E0"
DARK = "#333333"
MID = "#777777"
LINE = "#CFCFCF"
GREEN = "#2A9D8F"

plt.rcParams.update(
    {
        "font.family": ["Inter", "DejaVu Sans"],
        "font.size": 13,
        "axes.edgecolor": LINE,
        "axes.labelcolor": DARK,
        "xtick.color": MID,
        "ytick.color": MID,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def _virgul(x: float, nd: int = 3) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def kalibrasyon() -> None:
    """eb8_09'un ilk 8 saniyesi: 3 sn pencere, kırpılmış ortalama ve eşik (gerçek veri).

    Slaytta ~6 inç genişlikte gösterilir; figür de o boyda çizilir ki yazılar ≥12 pt kalsın."""
    df = pd.read_csv(ROOT / "results" / "cache" / "eb8_09.csv")
    df = df[df.time <= 8.0]
    # Projenin kendi Calibrator sınıfı: grafik, uygulamanın bulduğu eşiği birebir gösterir.
    cal = Calibrator(seconds=3.0, ratio=0.70)
    for e, t in zip(df.ear, df.time):
        if cal.update(None if np.isnan(e) else float(e), float(t)):
            break
    open_ear, thr = cal.open_ear, cal.threshold
    fig, ax = plt.subplots(figsize=(6.2, 2.75))
    ax.axvspan(0, 3, color=PINK_L, alpha=0.55, lw=0)
    ax.text(0.1, 0.375, "kalibrasyon (3 s)", ha="left", va="center", color=PINK, fontsize=15, weight="bold")
    ax.plot(df.time, df.ear, color=DARK, lw=1.3)
    ax.axhline(open_ear, color=GREEN, lw=1.6)
    ax.text(8.1, open_ear + 0.03, f"açık göz {_virgul(open_ear)}", color=GREEN, va="center", fontsize=15)
    ax.axhline(thr, color=PINK, lw=2, ls="--")
    ax.text(8.1, thr - 0.035, f"eşik {_virgul(thr)}", color=PINK, va="center", fontsize=15, weight="bold")
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 0.41)
    ax.set_yticks([0, 0.1, 0.2, 0.3, 0.4], ["0", "0,1", "0,2", "0,3", "0,4"])
    ax.set_xlabel("zaman (s)", fontsize=15)
    ax.set_ylabel("EAR", fontsize=15)
    ax.tick_params(labelsize=14)
    fig.savefig(OUT / "kalibrasyon.png")
    plt.close(fig)
    print(f"kalibrasyon: açık göz {open_ear:.4f}, eşik {thr:.4f}")


def durum_makinesi() -> None:
    """OPEN -> CLOSING -> CLOSED durum makinesi (slayt boyunda çizilir)."""
    fig, ax = plt.subplots(figsize=(6.2, 2.75))
    ax.set_xlim(-0.05, 10.05)
    ax.set_ylim(-0.1, 4.55)
    ax.axis("off")
    nodes = {"AÇIK": (1.25, 2.5), "KAPANIYOR": (5.0, 2.5), "KAPALI": (8.75, 2.5)}
    for i, (name, (x, y)) in enumerate(nodes.items()):
        fill = "white" if i < 2 else PINK
        tc = DARK if i < 2 else "white"
        ax.add_patch(
            FancyBboxPatch(
                (x - 1.2, y - 0.42), 2.4, 0.84, boxstyle="round,pad=0.05,rounding_size=0.42", fc=fill, ec=PINK, lw=2
            )
        )
        ax.text(x, y, name, ha="center", va="center", fontsize=13, weight="bold", color=tc)

    def arrow(p, q, rad=0.0, color=DARK):
        ax.add_patch(
            FancyArrowPatch(
                p, q, arrowstyle="-|>", mutation_scale=14, lw=1.6, color=color, connectionstyle=f"arc3,rad={rad}"
            )
        )

    arrow((2.5, 2.5), (3.75, 2.5))
    arrow((6.25, 2.5), (7.5, 2.5))
    ax.text(3.12, 3.02, "EAR < eşik", ha="center", fontsize=13, color=DARK)
    ax.text(6.88, 2.75, "N kare", ha="center", fontsize=13, color=DARK)
    arrow((5.0, 3.0), (1.25, 3.0), rad=0.4, color=MID)
    ax.text(3.12, 4.05, "N'den kısa → gürültü", ha="center", fontsize=13, color=MID)
    arrow((8.75, 1.98), (1.25, 1.98), rad=-0.25, color=PINK)
    ax.text(5.0, 0.15, "göz açılınca → +1 KIRPMA", ha="center", fontsize=13, color=PINK, weight="bold")
    fig.savefig(OUT / "durum_makinesi.png")
    plt.close(fig)


def morfolojik_acma() -> None:
    """N ardışık kare kuralı = ikili kapalı-göz sinyaline 1-B morfolojik açma (örnek dizi)."""
    seq = np.array([0, 0, 1, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 1, 1, 0, 0])
    n = 2
    er = np.array([int(all(seq[i : i + n])) if i + n <= len(seq) else 0 for i in range(len(seq))])
    op = np.zeros_like(seq)
    for i, v in enumerate(er):
        if v:
            op[i : i + n] = 1
    rows = [("ham", seq), ("N = 2", op)]
    fig, ax = plt.subplots(figsize=(6.2, 1.5))
    ax.axis("off")
    for r, (name, s) in enumerate(rows):
        y = 1.2 - r * 1.0
        ax.text(-0.3, y + 0.35, name, ha="right", va="center", fontsize=13, color=DARK, weight="bold")
        for i, v in enumerate(s):
            ax.add_patch(plt.Rectangle((i, y), 0.9, 0.7, fc=PINK if v else "white", ec=PINK if v else LINE, lw=1.2))
    for i in (2, 13):
        ax.annotate(
            "silindi",
            xy=(i + 0.45, 1.95),
            xytext=(i + 0.45, 2.4),
            ha="center",
            va="center",
            fontsize=13,
            color=MID,
            arrowprops={"arrowstyle": "->", "color": MID},
        )
    ax.set_xlim(-3.2, 20)
    ax.set_ylim(0.15, 2.65)
    fig.savefig(OUT / "morfolojik_acma.png")
    plt.close(fig)


def eslestirme() -> None:
    """Olay tabanlı eşleştirme: TP / FP / FN ve ±0.2 s tolerans (örnek)."""
    fig, ax = plt.subplots(figsize=(8.0, 2.3))
    ax.axis("off")
    ax.set_xlim(0, 20)
    ax.set_ylim(-0.6, 2.6)
    ax.text(-0.2, 1.75, "etiket", ha="right", va="center", fontsize=14)
    ax.text(-0.2, 0.75, "tespit", ha="right", va="center", fontsize=14)
    labels = [(2, 3.2), (8, 9), (15, 16.2)]
    preds = [(2.4, 3.0), (12.4, 13.1), (9.25, 9.55)]
    for a, b in labels:
        ax.add_patch(plt.Rectangle((a, 1.5), b - a, 0.5, fc="#F4A261", alpha=0.7, lw=0))
        ax.add_patch(plt.Rectangle((a - 0.6, 1.5), b - a + 1.2, 0.5, fill=False, ec=MID, ls=":", lw=1.2))
    for a, b in preds:
        ax.add_patch(plt.Rectangle((a, 0.5), b - a, 0.5, fc=PINK, lw=0))
    ax.text(2.6, -0.2, "TP", ha="center", fontsize=15, weight="bold", color=GREEN)
    ax.text(8.9, -0.2, "TP (±0,2 s içinde)", ha="center", fontsize=14, weight="bold", color=GREEN)
    ax.text(12.75, -0.2, "FP", ha="center", fontsize=15, weight="bold", color=PINK)
    ax.text(15.6, -0.2, "FN", ha="center", fontsize=15, weight="bold", color="#C0392B")
    ax.text(15.6, 2.35, "noktalı çerçeve: ±0,2 s tolerans", ha="center", fontsize=13, color=MID)
    fig.savefig(OUT / "eslestirme.png")
    plt.close(fig)


def loso() -> None:
    """LOVO ve LOSO katları: 8 video, 4 kişi."""
    subj = ["K1", "K1", "K2", "K2", "K3", "K3", "K4", "K4"]
    vids = ["01", "02", "03", "04", "08", "09", "10", "11"]
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 2.9))
    for ax, title, test in (
        (axes[0], "LOVO (8 kat): test = 1 video", [2]),
        (axes[1], "LOSO (4 kat): test = 1 kişi", [2, 3]),
    ):
        ax.axis("off")
        ax.set_xlim(0, 8)
        ax.set_ylim(-1.2, 1.6)
        ax.set_title(title, fontsize=15, color=DARK, loc="left")
        for i in range(8):
            is_test = i in test
            ax.add_patch(
                FancyBboxPatch(
                    (i + 0.05, 0),
                    0.9,
                    0.9,
                    boxstyle="round,pad=0.02,rounding_size=0.12",
                    fc=PINK if is_test else "white",
                    ec=PINK if is_test else LINE,
                    lw=1.5,
                )
            )
            ax.text(i + 0.5, 0.58, vids[i], ha="center", fontsize=15, color="white" if is_test else DARK)
            ax.text(i + 0.5, 0.25, subj[i], ha="center", fontsize=13, color="white" if is_test else MID)
        if len(test) == 1:
            ax.annotate(
                "",
                xy=(3.5, -0.05),
                xytext=(2.5, -0.05),
                arrowprops={"arrowstyle": "<->", "color": "#C0392B", "lw": 1.5},
            )
            ax.text(
                3.0, -0.6, "aynı kişinin öbür videosu\neğitimde: sızıntı", ha="center", fontsize=13, color="#C0392B"
            )
        else:
            ax.text(4.0, -0.6, "test kişisi eğitimde\nhiç görülmez", ha="center", fontsize=13, color=GREEN)
    fig.savefig(OUT / "lovo_loso.png")
    plt.close(fig)


def kisi_f1() -> None:
    """Slayt 7: kişi başına F1, EAR (varsayılan 0,70, N=2) ve Haar (en iyi, N=3); tüm veri.

    results/eval_per_video_all_settings.csv'den toplanır (toplamlar 0,905 ve 0,324)."""
    d = pd.read_csv(ROOT / "results" / "eval_per_video_all_settings.csv")
    d = d[d.policy == "all"]
    ear = d[(d.method == "EAR") & (d["mode"] == "calibrated") & (d.param == 0.7) & (d.N == 2)]
    haar = d[(d.method == "Haar") & (d.N == 3)]

    def f1(x: pd.DataFrame) -> pd.Series:
        g = x.groupby("subject")[["TP", "FP", "FN"]].sum()
        return 2 * g.TP / (2 * g.TP + g.FP + g.FN)

    e, h = f1(ear), f1(haar)
    fig, ax = plt.subplots(figsize=(8.0, 3.6))
    x = np.arange(len(e))
    w = 0.38
    be = ax.bar(x - w / 2, e.values, w, color=PINK, label="EAR (bizim)")
    bh = ax.bar(x + w / 2, h.values, w, color="#BDBDBD", label="Haar")
    for bars in (be, bh):
        for b in bars:
            ax.text(
                b.get_x() + b.get_width() / 2,
                b.get_height() + 0.02,
                f"{b.get_height():.2f}".replace(".", ","),
                ha="center",
                va="bottom",
                fontsize=15,
                color=DARK,
            )
    ax.set_xticks(x, [f"Kişi {k[1:]}" for k in e.index], fontsize=16)
    ax.set_ylim(0, 1.12)
    ax.set_yticks([0, 0.5, 1.0], ["0", "0,5", "1"], fontsize=14)
    ax.set_ylabel("F1", fontsize=16)
    ax.legend(frameon=False, fontsize=15, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.16))
    fig.savefig(OUT / "ear_haar_kisi.png")
    plt.close(fig)
    print("ear_haar_kisi:", e.round(3).to_dict(), h.round(3).to_dict())


def goz_semasi() -> None:
    """Slayt 5: açık ve kapalı göz, 6 nokta, dikey (yeşil) ve yatay (pembe) uzaklıklar."""
    fig, axes = plt.subplots(1, 2, figsize=(7.3, 2.3))
    durumlar = (("Açık göz · EAR ≈ 0,33", 0.33 / 0.2887), ("Kapalı göz · EAR ≈ 0,05", 0.05 / 0.2887))
    for ax, (baslik, h) in zip(axes, durumlar):
        ax.set_xlim(-0.8, 6.8)
        ax.set_ylim(-1.75, 1.95)
        ax.set_aspect("equal")
        ax.axis("off")
        x = np.linspace(0, 6, 100)
        up = h * np.sin(np.pi * x / 6)
        ax.fill_between(x, -up, up, color=PINK_L, alpha=0.6, lw=0)
        ax.plot(x, up, color=DARK, lw=1.8)
        ax.plot(x, -up, color=DARK, lw=1.8)
        if h > 0.5:
            ax.add_patch(plt.Circle((3, 0), 0.62, color="#5B6B7B"))
            ax.add_patch(plt.Circle((3, 0), 0.28, color="#1E1E1E"))
        pts = {
            "p1": (0, 0),
            "p4": (6, 0),
            "p2": (2, h * np.sin(np.pi * 2 / 6)),
            "p3": (4, h * np.sin(np.pi * 4 / 6)),
            "p6": (2, -h * np.sin(np.pi * 2 / 6)),
            "p5": (4, -h * np.sin(np.pi * 4 / 6)),
        }
        ax.plot([0, 6], [0, 0], color=PINK, lw=2.2)
        for a, b in (("p2", "p6"), ("p3", "p5")):
            ax.plot(*zip(pts[a], pts[b]), color=GREEN, lw=2.4)
        for k, (px, py) in pts.items():
            ax.plot(px, py, "o", ms=8, mfc="#F2B33D", mec=DARK, mew=1)
            dx = {"p1": -0.55, "p4": 0.55}.get(k, 0)
            dy = 0 if k in ("p1", "p4") else (0.42 if k in ("p2", "p3") else -0.42)
            ax.text(px + dx, py + dy, k, ha="center", va="center", fontsize=14, weight="bold", color=DARK)
        ax.set_title(baslik, fontsize=15, color=DARK, weight="bold")
    fig.savefig(OUT / "goz_semasi.png")
    plt.close(fig)


def isi_haritasi() -> None:
    """EK 2: kalibre eşik, oran × N ısı haritası (tüm veri, results/eval_grid.csv)."""
    g = pd.read_csv(ROOT / "results" / "eval_grid.csv")
    g = g[(g.policy == "all") & (g.method == "EAR") & (g["mode"] == "calibrated")]
    t = g.pivot(index="N", columns="param", values="F1").sort_index()
    fig, ax = plt.subplots(figsize=(7.6, 3.0))
    im = ax.imshow(t.values, cmap="RdPu", vmin=0.70, vmax=0.95, aspect="auto")
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            v = t.values[i, j]
            ax.text(j, i, _virgul(v, 3), ha="center", va="center", fontsize=12, color="white" if v > 0.87 else DARK)
    ax.set_xticks(range(t.shape[1]), [_virgul(c, 2) for c in t.columns], fontsize=12)
    ax.set_yticks(range(t.shape[0]), [str(n) for n in t.index], fontsize=12)
    ax.set_xlabel("eşik oranı (× açık göz EAR)", fontsize=13)
    ax.set_ylabel("N (ardışık kare)", fontsize=13)
    j70 = list(t.columns).index(0.7)
    ax.add_patch(plt.Rectangle((j70 - 0.5, 2 - 1.5), 1, 1, fill=False, ec=DARK, lw=2.5))
    for sp in ax.spines.values():
        sp.set_visible(False)
    del im
    fig.savefig(OUT / "isi_haritasi.png")
    plt.close(fig)


def kirp(src: Path, dst: str, top: int) -> None:
    """Görselin üstündeki ASCII başlık satırını kırpar (başlık slaytta Türkçe yazılır)."""
    im = Image.open(src)
    im.crop((0, top, im.width, im.height)).save(OUT / dst)


def ekran(src: Path, dst: str, box: tuple[int, int, int, int]) -> None:
    """Arayüz ekran görüntüsünden ana bölgeyi kırpar (kenar çubuğu slaytta okunmaz)."""
    Image.open(src).crop(box).save(OUT / dst)


def qr() -> None:
    import qrcode

    img = qrcode.make("https://github.com/hazanyezdan/goz_kirpma_tespiti", border=1, box_size=12)
    img.save(OUT / "qr_github.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    kalibrasyon()
    durum_makinesi()
    morfolojik_acma()
    eslestirme()
    loso()
    kisi_f1()
    goz_semasi()
    isi_haritasi()
    ea = ROOT / "results" / "error_analysis"
    kirp(ea / "fp_gulumseme.png", "fp_gulumseme.png", 36)
    kirp(ea / "fp_asagi_bakma.png", "fp_asagi_bakma.png", 36)
    shots = ROOT / "docs" / "screenshots"
    ekran(shots / "1_canli_kamera.png", "arayuz_canli.png", (750, 700, 2725, 1810))
    ekran(shots / "2_video_analizi.png", "arayuz_video.png", (750, 1250, 2725, 2010))
    qr()
    print("görseller:", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
