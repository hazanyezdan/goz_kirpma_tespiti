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


def kalibrasyon() -> None:
    """eb8_09'un ilk 8 saniyesi: 3 sn pencere, kırpılmış ortalama ve eşik (gerçek veri)."""
    df = pd.read_csv(ROOT / "results" / "cache" / "eb8_09.csv")
    df = df[df.time <= 8.0]
    # Projenin kendi Calibrator sınıfı: grafik, uygulamanın bulduğu eşiği birebir gösterir.
    cal = Calibrator(seconds=3.0, ratio=0.70)
    for e, t in zip(df.ear, df.time):
        if cal.update(None if np.isnan(e) else float(e), float(t)):
            break
    open_ear, thr = cal.open_ear, cal.threshold
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.axvspan(0, 3, color=PINK_L, alpha=0.55, lw=0)
    ax.text(0.1, 0.37, "kalibrasyon penceresi (3 sn)", ha="left", color=PINK, fontsize=16, weight="bold")
    ax.plot(df.time, df.ear, color=DARK, lw=1.6, label="EAR")
    ax.axhline(open_ear, color=GREEN, lw=1.6, ls="-")
    ax.text(8.05, open_ear, f"açık göz EAR\n= {open_ear:.3f}", color=GREEN, va="center", fontsize=15)
    ax.axhline(thr, color=PINK, lw=2, ls="--")
    ax.text(8.05, thr, f"eşik = 0.70 × {open_ear:.3f}\n= {thr:.3f}", color=PINK, va="center", fontsize=15)
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 0.41)
    ax.set_xlabel("zaman (s)")
    ax.set_ylabel("EAR")
    ax.set_title("Eyeblink8 eb8_09, ilk 8 saniye (gerçek veri)", color=MID, fontsize=15, loc="left")
    ax.tick_params(labelsize=13)
    fig.savefig(OUT / "kalibrasyon.png")
    plt.close(fig)
    print(f"kalibrasyon: açık göz {open_ear:.4f}, eşik {thr:.4f}")


def durum_makinesi() -> None:
    """OPEN -> CLOSING -> CLOSED durum makinesi."""
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0.3, 4.5)
    ax.axis("off")
    nodes = {"AÇIK\n(OPEN)": (1.3, 2.6), "KAPANIYOR\n(CLOSING)": (5.0, 2.6), "KAPALI\n(CLOSED)": (8.7, 2.6)}
    for i, (name, (x, y)) in enumerate(nodes.items()):
        fill = "white" if i < 2 else PINK
        tc = DARK if i < 2 else "white"
        ax.add_patch(
            FancyBboxPatch(
                (x - 1.05, y - 0.55), 2.1, 1.1, boxstyle="round,pad=0.05,rounding_size=0.5", fc=fill, ec=PINK, lw=2
            )
        )
        ax.text(x, y, name, ha="center", va="center", fontsize=17, weight="bold", color=tc)

    def arrow(p, q, text, rad=0.0, ty=0.0, color=DARK):
        ax.add_patch(
            FancyArrowPatch(
                p, q, arrowstyle="-|>", mutation_scale=18, lw=1.8, color=color, connectionstyle=f"arc3,rad={rad}"
            )
        )
        mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + ty
        ax.text(mx, my, text, ha="center", va="center", fontsize=15, color=color)

    arrow((2.4, 2.75), (3.9, 2.75), "EAR < eşik", ty=0.3)
    arrow((6.1, 2.75), (7.6, 2.75), "EAR < eşik\nsayaç ≥ N", ty=0.5)
    arrow((4.6, 3.2), (1.7, 3.2), "EAR ≥ eşik, sayaç < N → gürültü, sayılmaz", rad=0.35, ty=0.95, color=MID)
    arrow((8.6, 2.0), (1.1, 1.95), "EAR ≥ eşik → 1 KIRPMA SAY", rad=-0.42, ty=-0.95, color=PINK)
    fig.savefig(OUT / "durum_makinesi.png")
    plt.close(fig)


def morfolojik_acma() -> None:
    """N ardışık kare kuralı = ikili kapalı-göz sinyaline 1-B morfolojik açma (örnek dizi)."""
    seq = np.array([0, 0, 1, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 1, 1, 0, 0])
    n = 2
    k = np.ones(n, int)
    er = np.array([int(all(seq[i : i + n])) if i + n <= len(seq) else 0 for i in range(len(seq))])
    op = np.zeros_like(seq)
    for i, v in enumerate(er):
        if v:
            op[i : i + n] = 1
    del k
    rows = [("ham: EAR < eşik", seq), ("açma (N = 2) sonrası", op)]
    fig, ax = plt.subplots(figsize=(10, 2.6))
    ax.axis("off")
    for r, (name, s) in enumerate(rows):
        y = 1.2 - r * 1.0
        ax.text(-0.3, y + 0.35, name, ha="right", va="center", fontsize=17, color=DARK)
        for i, v in enumerate(s):
            ax.add_patch(plt.Rectangle((i, y), 0.9, 0.7, fc=PINK if v else "white", ec=PINK if v else LINE, lw=1.2))
    for i in (2, 13):
        ax.annotate(
            "tek kare:\nsilindi",
            xy=(i + 0.45, 1.2),
            xytext=(i + 0.45, 2.35),
            ha="center",
            fontsize=15,
            color=MID,
            arrowprops={"arrowstyle": "->", "color": MID},
        )
    ax.text(7.45, -0.25, "≥ N kare: korundu → kırpma", ha="center", va="center", fontsize=15, color=PINK)
    ax.set_xlim(-8.0, 20.5)
    ax.set_ylim(-0.5, 2.9)
    ax.text(17.5, -0.25, "kare →", ha="center", va="center", fontsize=15, color=MID)
    fig.savefig(OUT / "morfolojik_acma.png")
    plt.close(fig)


def eslestirme() -> None:
    """Olay tabanlı eşleştirme: TP / FP / FN ve ±0.2 s tolerans (örnek)."""
    fig, ax = plt.subplots(figsize=(10, 2.9))
    ax.axis("off")
    ax.set_xlim(0, 20)
    ax.set_ylim(-0.6, 2.6)
    ax.text(-0.2, 1.75, "etiket", ha="right", va="center", fontsize=13)
    ax.text(-0.2, 0.75, "tespit", ha="right", va="center", fontsize=13)
    labels = [(2, 3.2), (8, 9), (15, 16.2)]
    preds = [(2.4, 3.0), (12.4, 13.1), (9.25, 9.55)]
    for a, b in labels:
        ax.add_patch(plt.Rectangle((a, 1.5), b - a, 0.5, fc="#F4A261", alpha=0.7, lw=0))
        ax.add_patch(plt.Rectangle((a - 0.6, 1.5), b - a + 1.2, 0.5, fill=False, ec=MID, ls=":", lw=1.2))
    for a, b in preds:
        ax.add_patch(plt.Rectangle((a, 0.5), b - a, 0.5, fc=PINK, lw=0))
    ax.text(2.6, -0.2, "TP", ha="center", fontsize=15, weight="bold", color=GREEN)
    ax.text(8.9, -0.2, "TP (±0.2 s içinde)", ha="center", fontsize=13, weight="bold", color=GREEN)
    ax.text(12.75, -0.2, "FP", ha="center", fontsize=15, weight="bold", color=PINK)
    ax.text(15.6, -0.2, "FN", ha="center", fontsize=15, weight="bold", color="#C0392B")
    ax.text(15.6, 2.35, "noktalı çerçeve: ±0.2 s (6 kare) tolerans", ha="center", fontsize=11, color=MID)
    fig.savefig(OUT / "eslestirme.png")
    plt.close(fig)


def loso() -> None:
    """LOVO ve LOSO katları: 8 video, 4 kişi."""
    subj = ["K1", "K1", "K2", "K2", "K3", "K3", "K4", "K4"]
    vids = ["01", "02", "03", "04", "08", "09", "10", "11"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
    for ax, title, test in (
        (axes[0], "LOVO (8 kat): test = 1 video", [2]),
        (axes[1], "LOSO (4 kat): test = 1 kişinin 2 videosu", [2, 3]),
    ):
        ax.axis("off")
        ax.set_xlim(0, 8)
        ax.set_ylim(-1.2, 1.6)
        ax.set_title(title, fontsize=16, color=DARK, loc="left")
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
            ax.text(i + 0.5, 0.58, vids[i], ha="center", fontsize=16, color="white" if is_test else DARK)
            ax.text(i + 0.5, 0.25, subj[i], ha="center", fontsize=14, color="white" if is_test else MID)
        if len(test) == 1:
            ax.annotate(
                "",
                xy=(3.5, -0.05),
                xytext=(2.5, -0.05),
                arrowprops={"arrowstyle": "<->", "color": "#C0392B", "lw": 1.5},
            )
            ax.text(
                3.0, -0.6, "aynı kişinin öbür videosu\neğitimde: sızıntı", ha="center", fontsize=14, color="#C0392B"
            )
        else:
            ax.text(4.0, -0.6, "test kişisi eğitimde hiç görülmez", ha="center", fontsize=14, color=GREEN)
    fig.savefig(OUT / "lovo_loso.png")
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
