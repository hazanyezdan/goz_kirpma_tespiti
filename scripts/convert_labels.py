"""Eyeblink8 `.tag` etiketlerini projenin ortak CSV formatına çevirir.

Eyeblink8 .tag satır formatı (kare başına bir satır, ':' ile ayrılmış):
    kare_no : blink_id : NF : LE_FC : LE_NV : RE_FC : RE_NV : yüz_x : yüz_y : yüz_w : yüz_h : göz köşeleri...
  - blink_id : -1 = kırpma yok, aksi hâlde kırpmanın numarası (kırpma süresince sabit)
  - NF       : 'N' = yüz cepheden değil (non-frontal)
  - xx_FC    : 'C' = o göz TAM kapalı (sol / sağ)
  - xx_NV    : 'N' = o göz görünmüyor
`#start` ile `#end` arasındaki satırlar veridir.

Çıktılar (data/labels/):
  <video_id>.csv : blink_id, start_frame, end_frame, full_closure
      full_closure = kırpma boyunca en az bir karede göz tam kapandı mı
      (False olanlar "yarım kırpma"dır; değerlendirmede ayrıca raporlanır).
  index.csv      : video_id, subject, video_path, label_path, fps, n_frames,
                   annot_start, annot_end, n_blinks, n_partial
      annot_start/end: etiketlenmiş kare aralığı. Bazı videolarda etiketleme
      kare 0'dan başlamaz; bu aralığın dışı değerlendirmeye katılmaz.

Kullanım:
    python scripts/convert_labels.py [--dataset-dir data/eyeblink8] [--out-dir data/labels]
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
from pathlib import Path

import _bootstrap  # noqa: F401
import pandas as pd

from blink.config import DATA_DIR, ROOT_DIR
from blink.video import video_info

# Video klasörü -> kişi. Veri seti "4 kişi, 8 video" olarak tanımlanır ama hangi videonun
# kime ait olduğu dosyalarda yazmaz. Eşleme karelere bakılarak yapıldı: her çiftte aynı kişi,
# aynı kıyafet, aynı oda ve aynı kayıt günü (dosya adındaki tarih) var.
#   K1: 1, 2 (26.12.2013)   K2: 3, 4 (26.12.2013)
#   K3: 8, 9 (27.12.2013)   K4: 10, 11 (27.12.2013; 11 numaralı videoda gözlük var)
# NEDEN önemli: değerlendirmede aynı kişinin bir videosu eğitimde, diğeri testte olursa
# kişiye özgü göz yapısı "sızar" ve sonuç iyimser çıkar (bkz. evaluate.py, LOSO).
SUBJECTS: dict[int, str] = {1: "K1", 2: "K1", 3: "K2", 4: "K2", 8: "K3", 9: "K3", 10: "K4", 11: "K4"}


def parse_tag_file(path: Path) -> tuple[pd.DataFrame, int, int]:
    """Bir .tag dosyasını okur.

    Returns:
        (kırpma tablosu, ilk etiketli kare, son etiketli kare)
    """
    in_data = False
    frames: list[int] = []
    blinks: OrderedDict[int, dict] = OrderedDict()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line == "#start":
            in_data = True
            continue
        if line == "#end":
            break
        if not in_data or not line or line.startswith("#"):
            continue
        parts = line.split(":")
        frame, blink_id = int(parts[0]), int(parts[1])
        frames.append(frame)
        if blink_id == -1:
            continue
        fully_closed = parts[3] == "C" or parts[5] == "C"
        b = blinks.setdefault(blink_id, {"start_frame": frame, "end_frame": frame, "full_closure": False})
        b["start_frame"] = min(b["start_frame"], frame)
        b["end_frame"] = max(b["end_frame"], frame)
        b["full_closure"] |= fully_closed

    df = pd.DataFrame(
        [{"blink_id": i + 1, **v} for i, v in enumerate(blinks.values())],
        columns=["blink_id", "start_frame", "end_frame", "full_closure"],
    )
    # Etiket numaralarını 1'den ardışık yapıyoruz; orijinal id'ler bazı
    # dosyalarda atlamalı olabilir ve bizim için yalnızca sıra önemli.
    return df.sort_values("start_frame").reset_index(drop=True), min(frames), max(frames)


def convert(dataset_dir: Path, out_dir: Path) -> pd.DataFrame:
    """Tüm .tag dosyalarını çevirir ve index tablosunu döndürür."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    tag_files = sorted(dataset_dir.glob("*/*.tag"), key=lambda p: int(p.parent.name))
    if not tag_files:
        raise SystemExit(f"{dataset_dir} altında .tag dosyası yok. Önce download_dataset.py çalıştırın.")
    for tag in tag_files:
        video = tag.with_suffix(".avi")
        video_id = f"eb8_{int(tag.parent.name):02d}"
        df, a0, a1 = parse_tag_file(tag)
        df["blink_id"] = range(1, len(df) + 1)
        label_path = out_dir / f"{video_id}.csv"
        df.to_csv(label_path, index=False)

        fps, n_frames = video_info(video)
        rows.append(
            {
                "video_id": video_id,
                "subject": SUBJECTS.get(int(tag.parent.name), f"?{tag.parent.name}"),
                "video_path": str(video.relative_to(ROOT_DIR)),
                "label_path": str(label_path.relative_to(ROOT_DIR)),
                "fps": fps,
                "n_frames": n_frames,
                "annot_start": a0,
                "annot_end": a1,
                "n_blinks": len(df),
                "n_partial": int((~df["full_closure"]).sum()),
            }
        )
        print(
            f"{video_id} ({rows[-1]['subject']}): {len(df):3d} kırpma ({rows[-1]['n_partial']} yarım), "
            f"etiketli kareler {a0}-{a1} / {n_frames}"
        )
    index = pd.DataFrame(rows)
    index.to_csv(out_dir / "index.csv", index=False)
    print(f"Toplam: {index['n_blinks'].sum()} kırpma, {index['n_partial'].sum()} yarım -> {out_dir}")
    return index


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset-dir", type=Path, default=DATA_DIR / "eyeblink8")
    ap.add_argument("--out-dir", type=Path, default=DATA_DIR / "labels")
    a = ap.parse_args()
    convert(a.dataset_dir, a.out_dir)
