"""Kullanıcının yüklediği etiket CSV'sini okuma ve doğrulama.

Beklenen biçim (Eyeblink8'den dönüştürülenlerle aynı): `blink_id, start_frame, end_frame`
[, `full_closure`]. Kare numaraları videonun 0'dan başlayan kare sırasıdır; `end_frame`
kapanmanın son karesidir (dahil).
"""
from __future__ import annotations

import io

import pandas as pd

REQUIRED = ("start_frame", "end_frame")


class LabelError(ValueError):
    """Etiket dosyası beklenen biçimde değil (mesaj kullanıcıya gösterilecek Türkçe metin)."""


def read_labels(file) -> pd.DataFrame:
    """Etiket CSV'sini okur, doğrular ve `start_frame` sırasına dizer.

    Ayırıcı olarak virgül ya da noktalı virgül kabul edilir (Türkçe Excel `;` kullanır).
    Boş satırlar atılır; sayı olmayan, negatif ya da başı sonundan büyük satırda
    hangi satırın bozuk olduğu söylenerek LabelError fırlatılır.
    """
    raw = file.read() if hasattr(file, "read") else open(file, "rb").read()
    if isinstance(raw, bytes):
        # utf-8-sig: Excel'in eklediği BOM sütun adını bozmasın.
        raw = raw.decode("utf-8-sig", errors="replace")
    if not raw.strip():
        raise LabelError("Etiket dosyası boş.")
    first = raw.splitlines()[0]
    sep = ";" if first.count(";") > first.count(",") else ","
    try:
        df = pd.read_csv(io.StringIO(raw), sep=sep, skipinitialspace=True)
    except Exception as e:
        raise LabelError(f"CSV okunamadı ({e.__class__.__name__}).") from e
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise LabelError(f"Eksik sütun: {', '.join(missing)}. Beklenen başlık: "
                         "blink_id,start_frame,end_frame")
    df = df.dropna(subset=list(REQUIRED), how="all")
    for c in REQUIRED:
        num = pd.to_numeric(df[c], errors="coerce")
        bad = num.isna() | (num % 1 != 0)
        if bad.any():
            row = int(df.index[bad.to_numpy()][0]) + 2   # +1 başlık, +1 insan sayımı
            raise LabelError(f"{row}. satırda '{c}' tam sayı değil: {df[c][bad].iloc[0]!r}")
        df[c] = num.astype(int)
    if (df[list(REQUIRED)] < 0).to_numpy().any():
        raise LabelError("Kare numaraları negatif olamaz.")
    inv = df.start_frame > df.end_frame
    if inv.any():
        row = int(df.index[inv.to_numpy()][0]) + 2
        raise LabelError(f"{row}. satırda start_frame, end_frame'den büyük.")
    if "blink_id" not in df.columns:
        df.insert(0, "blink_id", range(1, len(df) + 1))
    return df.sort_values("start_frame").reset_index(drop=True)
