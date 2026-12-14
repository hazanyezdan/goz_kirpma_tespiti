"""Yöntem anlatımı için şema görseli üretir: assets/eye_schema.png

Açık ve kapalı bir göz üzerinde p1..p6 noktaları, dikey (p2-p6, p3-p5) ve yatay
(p1-p4) mesafeler çizilir. Gösterilen EAR değerleri `blink.ear` ile hesaplanır.

Kullanım:
    python scripts/make_method_figures.py
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import _bootstrap  # noqa: F401, E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from blink.config import ROOT_DIR  # noqa: E402
from blink.ear import eye_aspect_ratio  # noqa: E402

OUT = ROOT_DIR / "assets" / "eye_schema.png"


def eye_points(opening: float) -> np.ndarray:
    """Genişliği 3 birim, açıklığı `opening` olan sentetik göz (p1..p6)."""
    return np.array(
        [[0.0, 0.0], [1.0, opening / 2], [2.0, opening / 2], [3.0, 0.0], [2.0, -opening / 2], [1.0, -opening / 2]]
    )


def draw(ax, opening: float, title: str) -> None:
    p = eye_points(opening)
    # Göz kapağı eğrileri (görsel amaçlı): üst kapak p1-p2-p3-p4, alt kapak p4-p5-p6-p1.
    xs = np.linspace(0, 3, 100)
    upper = opening / 2 * np.sin(np.pi * xs / 3) * 1.15
    ax.fill_between(xs, -upper, upper, color="#f1faee", zorder=0)
    ax.plot(xs, upper, color="#1d3557", lw=2)
    ax.plot(xs, -upper, color="#1d3557", lw=2)
    if opening > 0.3:
        ax.add_patch(plt.Circle((1.5, 0), min(0.45, opening / 2), color="#457b9d", zorder=1))
        ax.add_patch(plt.Circle((1.5, 0), min(0.2, opening / 4), color="#1d1d1d", zorder=2))
    # Mesafeler
    for a, b in ((1, 5), (2, 4)):
        ax.annotate("", p[b], p[a], arrowprops=dict(arrowstyle="<->", color="#2a9d8f", lw=2))
    ax.annotate("", p[3], p[0], arrowprops=dict(arrowstyle="<->", color="#e63946", lw=2))
    offs = {0: (-0.35, -0.02), 1: (-0.15, 0.12), 2: (0.0, 0.12), 3: (0.1, -0.02), 4: (0.0, -0.22), 5: (-0.15, -0.22)}
    for k, (x, y) in enumerate(p):
        ax.plot(x, y, "o", color="#ffb703", mec="black", ms=9, zorder=5)
        dx, dy = offs[k]
        ax.text(x + dx, y + dy, f"p{k + 1}", fontsize=12, weight="bold")
    ear = eye_aspect_ratio(p)
    ax.set_title(f"{title}\nEAR = {ear:.2f}", fontsize=12)
    ax.set_xlim(-0.6, 3.6)
    ax.set_ylim(-0.75, 0.8)
    ax.set_aspect("equal")
    ax.axis("off")


def main() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    draw(axes[0], 1.0, "Açık göz")
    draw(axes[1], 0.15, "Kapalı göz (kırpma)")
    fig.text(
        0.5,
        0.06,
        "yeşil: dikey mesafeler ||p2−p6||, ||p3−p5||   ·   kırmızı: yatay mesafe ||p1−p4||   ·   "
        "EAR = (||p2−p6|| + ||p3−p5||) / (2·||p1−p4||)",
        ha="center",
        fontsize=9.5,
        color="#333",
    )
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, dpi=150, bbox_inches="tight")
    print(f"Kaydedildi: {OUT}")


if __name__ == "__main__":
    main()
