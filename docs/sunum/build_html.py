# ruff: noqa: E501  (HTML parçaları bölünmeden okunur kalsın)
"""Sunulacak HTML sürümünü üretir: docs/sunum/html/index.html (reveal.js, internetsiz).

Çalıştırma (repo kökünden):
    python docs/sunum/build_html.py

Şablon: docs/sunum/sunum_sablon.html (tasarım, ana akış slaytları, animasyonlar).
Bu betik şablona şunları doldurur; hepsi build_sunum.py'den alınır, böylece PPTX ile HTML
aynı içeriği taşır:
  * konuşmacı notları (+ "▶ TIK n" tıklama noktaları ve tahmini süre),
  * kritik kod parçaları (Pygments ile renklendirilir),
  * proje ağacı, demo adımları, EK slaytları ve kaynakça.
Not: build_sunum.py çalıştırıldığı için sunum.pptx de yeniden yazılır.
"""

from __future__ import annotations

import contextlib
import html
import io
import re
import runpy
from pathlib import Path

from pygments.lexers import PythonLexer
from pygments.token import Comment, Keyword, Name, Number, Operator, String

HERE = Path(__file__).resolve().parent
WPM = 130

with contextlib.redirect_stdout(io.StringIO()):
    G = runpy.run_path(str(HERE / "build_sunum.py"))
NOTES = {page: (title, speaker, note) for page, title, speaker, note in G["d"].notes}
EK_NOTES = {page: (title, speaker, note) for page, title, speaker, note in G["e"].notes}

# -- tıklama noktaları: bu ifadelerden hemen önce "▶ TIK n" yazılır -------------------
TIK = {
    2: ["Hasta takibinde", "Ekrana bakarken", "Son olarak yüz tanımada", "Bizim hedefimiz"],
    4: ["İkinci adım", "Üçüncü adım", "Dördüncü adım", "Son adım"],
    5: ["Göz açıkken EAR", "Gerçek bir Eyeblink8", "Kişi kameraya yaklaşınca"],
    6: ["Eşiğin altına inmek", "Bu, morfolojik açmanın", "Biz N'i iki kare seçtik"],
    7: ["Bunun ne kattığını", "Sonuç: Haar", "Göz kutusu sadece"],
    9: ["Altta durum makinesinin", "Göz tekrar açıldığında"],
    12: ["Bir tespit, bir etiketle", "Neden accuracy", "Bu yüzden kesinlik"],
    13: ["Makaleyle de"],
    14: ["MediaPipe bu iki ifadeyi", "Filtre yanlış alarmları"],
    15: ["noktalardan tek bir oran", "kişiye özel eşik;", "gürültüyü atan", "ve sonucu hiç"],
}
ENTRY = {
    2: "İlk kart slaytla gelir.",
    5: "Formül slaytla gelir.",
    6: "Kalibrasyon grafiği slaytla çizilir.",
    13: "Sayılar ve NEDEN kutusu slayt açılınca gelir.",
}


def notes_html(page: int) -> str:
    title, speaker, note = NOTES[page]
    text = " ".join(note.split())
    spoken, _, soru = text.partition("Soru gelirse:")
    secs = len(re.findall(r"\w+", spoken)) / WPM * 60
    spoken = html.escape(spoken.strip(), quote=False)
    for i, phrase in enumerate(TIK.get(page, []), 1):
        ph = html.escape(phrase, quote=False)
        assert spoken.count(ph) == 1, (page, phrase)
        spoken = spoken.replace(ph, f'<b style="color:#D94A7A">▶ TIK {i}</b> ' + ph)
    if title == "Canlı demo":
        spoken = re.sub(r" (\d\)) ", r"<br>\1 ", spoken).replace(" Demodan sonra:", "<br>Demodan sonra:")
        head = "~3,5 dk (canlı demo)"
    else:
        head = f"~{secs:.0f} sn"
    out = f"<p><b>Anlatan: {speaker}</b> · {head}"
    if page in ENTRY:
        out += f" · {ENTRY[page]}"
    if TIK.get(page):
        out += f" · {len(TIK[page])} tık"
    out += f"</p><p>{spoken}</p>"
    if soru:
        out += f"<p><i><b>Soru gelirse:</b> {html.escape(soru.strip(), quote=False)}</i></p>"
    return out


def ek_notes_html(page: int) -> str:
    _, _, note = EK_NOTES[page]
    out = "<p><b>EK (soru gelirse)</b></p>"
    for line in note.splitlines():
        key, sep, rest = line.partition(":")
        if sep and key in ("Soru", "Cevap özeti"):
            out += f"<p><b>{key}:</b> {html.escape(rest.strip(), quote=False)}</p>"
        elif line.strip():
            out += f"<p>{html.escape(line.strip(), quote=False)}</p>"
    return out


# -- kod ---------------------------------------------------------------------------
_CLS = [
    (Comment, "cm"),
    (String, "st"),
    (Number, "nm"),
    (Keyword, "kw"),
    (Operator.Word, "kw"),
    (Name.Builtin.Pseudo, "sf"),
    (Name.Function, "fn"),
    (Name.Builtin, "fn"),
]


def _cls(tt):
    for base, c in _CLS:
        if tt in base:
            return c
    return None


def code_html(src: str, on=(), frag: dict[int, int] | None = None) -> str:
    """Satır satır <span class="ln">; `on`: hep vurgulu satırlar, `frag`: satır → fragman sırası."""
    lines, cur = [], ""
    for tt, val in PythonLexer().get_tokens(src):
        parts = val.split("\n")
        for k, part in enumerate(parts):
            if part:
                c = _cls(tt)
                esc = html.escape(part, quote=False)
                cur += f'<span class="{c}">{esc}</span>' if c else esc
            if k < len(parts) - 1:
                lines.append(cur)
                cur = ""
    if cur:
        lines.append(cur)
    while lines and not lines[-1].strip():
        lines.pop()
    out = []
    for n, ln in enumerate(lines, 1):
        cls = "ln" + (" on" if n in on else "")
        attr = ""
        if frag and n in frag:
            cls += " fragment"
            attr = f' data-fragment-index="{frag[n]}"'
        out.append(f'<span class="{cls}"{attr}>{ln or " "}</span>')
    return "".join(out)


# -- yardımcılar -------------------------------------------------------------------
def table(rows, widths=None, hl=(), num_from=1, size=20, bold_first=False, pink=()):
    h = f'<table class="t" style="font-size:{size}px">'
    for r, row in enumerate(rows):
        cells = ""
        for c, v in enumerate(row):
            tag = "th" if r == 0 else "td"
            cl = []
            if c >= num_from:
                cl.append("num")
            if r and bold_first and c == 0:
                cl.append("b")
            if (r, c) in pink:
                cl.append("pk")
            w = f' style="width:{widths[c]}"' if (r == 0 and widths and widths[c]) else ""
            cls = f' class="{" ".join(cl)}"' if cl else ""
            cells += f"<{tag}{cls}{w}>{html.escape(v, quote=False)}</{tag}>"
        trc = ' class="hl"' if r in hl else ""
        h += f"<tr{trc}>{cells}</tr>"
    return h + "</table>"


def bullets(items, size=21):
    li = "".join(f"<li>{x}</li>" for x in items)
    return f'<ul class="sq" style="font-size:{size}px">{li}</ul>'


def ek(page, kicker, title, body, sid=None):
    idattr = f' id="{sid}"' if sid else ""
    return f"""<section class="content"{idattr}>
  <div class="kicker">{html.escape(kicker, quote=False)}</div><a class="ek-back" href="#/0">↩ İçindekiler</a>
  <h2>{title}</h2>
  {body}
  <aside class="notes">{ek_notes_html(page)}</aside>
</section>
"""


KICK = G["EK_KICK"]
EK = []
# İçindekiler: her satır ilgili EK'e bağlantı
idx_rows = "".join(
    f'<tr><td class="b"><a href="#/{n}">{html.escape(a)}</a></td><td>{html.escape(b)}</td><td>{html.escape(c)}</td></tr>'
    for n, (a, b, c) in enumerate(G["EK_INDEX"], 1)
)
EK.append(
    f"""<section class="content" id="icindekiler">
  <div class="kicker">{KICK}İçindekiler</div><a class="ek-back" href="index.html#/sorular">↩ Ana sunum</a>
  <h2>Hangi soru, hangi EK?</h2>
  <table class="t" style="font-size:20px"><tr><th style="width:11%">EK</th><th style="width:36%">Konu</th><th>Hangi soruya cevap?</th></tr>{idx_rows}</table>
  <aside class="notes">{ek_notes_html(1)}</aside>
</section>
"""
)
EK.append(
    ek(
        2,
        f"{KICK}EK 1 · EAR",
        "EAR elle hesap, türetim ve nokta doğruluğu",
        f"""<div class="row" style="gap:30px"><div style="width:600px"><div class="lbl">Elle örnek (piksel)</div>
{table([["Durum", "Dikeyler", "Yatay", "EAR"], ["Açık", "10 + 10", "30", "20 / 60 = 0,33"], ["Kapalı", "1,5 + 1,5", "30", "3 / 60 = 0,05"], ["2× yakın", "20 + 20", "60", "40 / 120 = 0,33"]], hl=(3,), size=22)}</div>
<div class="pinkbox grow" style="padding:20px 26px;font-size:23px;line-height:1.8;height:fit-content">Ölçek s ile:<br>EAR(s·p) = (s‖p2−p6‖ + s‖p3−p5‖) / (2s‖p1−p4‖)<br>= EAR(p)</div></div>
<div style="margin-top:26px">{bullets(["<b>Ölçek:</b> her uzaklık s ile çarpılır; pay ve payda s ile sadeleşir.", "<b>Dönme/öteleme:</b> Öklid uzaklığı katı dönüşümde değişmez; EAR da değişmez.", "<b>Paydadaki 2:</b> iki dikey ölçümün ortalaması tek yatay ölçümle oranlanır.", "<b>Sınır:</b> kafa yana dönünce (perspektif) yatay uzaklık kısalır, EAR değişir.", "<b>Nokta doğruluğu:</b> elle işaretlenen göz köşelerinden ortalama 1,78 px uzak (göz ≈ 26 px)."], 21)}</div>""",
    )
)
EK.append(
    ek(
        3,
        f"{KICK}EK 2 · Kalibrasyon",
        "Kalibrasyon: eşik nasıl bulunuyor, 3 s neden yeterli?",
        f"""<div class="row" style="gap:26px"><img src="img/kalibrasyon.png" alt="Kalibrasyon grafiği" style="width:560px;display:block">
<div class="pinkbox grow" style="padding:18px 22px">{bullets(["Açık göz EAR'ı kişiden kişiye 0,22–0,31", "Örnek (eb8_09): açık göz 0,218 → eşik = 0,70 × 0,218 = 0,153", "Kırpılmış ortalama: en düşük %20 atılır"], 21)}</div></div>
<div style="margin-top:14px;width:900px">{table([["Süre", "Varsayılan F1", "LOVO F1", "LOSO F1", "LOSO en kötü kişi"], ["3 s", "0,905", "0,901", "0,892", "0,795"], ["5 s", "0,907", "0,889", "0,893", "0,828"], ["10 s", "0,916", "0,904", "0,888", "0,790"]], hl=(1,), size=20)}</div>
<div class="cap" style="font-size:17px;margin-top:8px">10 s tüm veride F1'i artırıyor, LOSO'da artırmıyor ve ilk sonucu geciktiriyor. Düzeltme öncesi (süre kamera açılınca başlıyordu): LOSO 0,875.</div>""",
    )
)
EK.append(
    ek(
        4,
        f"{KICK}EK 3 · Ayar seçimi",
        "Isı haritası ve neden oran 0,70?",
        f"""<div class="row" style="gap:30px"><div style="width:700px"><img src="img/isi_haritasi.png" alt="F1 ısı haritası" style="width:700px;display:block">
<div class="cap">F1 ısı haritası: kalibre eşik, oran × N, tüm veri (çerçeve: varsayılan 0,70 / N=2)</div></div>
<div class="grow">{table([["Oran (N=2)", "Genel F1", "En kötü kişi"], ["0,55", "0,912", "0,795"], ["0,60", "0,911", "0,849"], ["0,65", "0,914", "0,856"], ["0,70", "0,905", "0,881"], ["0,75", "0,890", "0,843"], ["0,80", "0,846", "0,768"]], hl=(4,), size=20)}</div></div>
<div style="margin-top:16px">{bullets(["Tüm veride en iyi: 0,55 / N=1, F1 0,920 (test verisinde seçildi, iyimser)", "0,70: genel F1 biraz düşük, en kötü kişi en yüksek (K1 0,881 · K2 0,884 · K3 0,946 · K4 0,922)", "Sabit eşikte en iyi: 0,16 / N=2, F1 0,923; küçük gözlü testte sabit 0,21 hiç kırpma saymadı"], 19)}</div>""",
    )
)
EK.append(
    ek(
        5,
        f"{KICK}EK 4 · Sonuç tabloları",
        "Sonuç tabloları: TP / FP / FN ve kişi başına F1",
        f"""{table([["Yöntem", "TP", "FP", "FN", "P", "R", "F1"], ["EAR kalibre, varsayılan (0,70, N=2) · tüm veri", "385", "58", "23", "0,869", "0,944", "0,905"], ["EAR kalibre · LOSO (yeni kişi)", "369", "50", "39", "0,881", "0,904", "0,892"], ["Haar, en iyi ayar (N=3) · tüm veri", "220", "730", "188", "0,232", "0,539", "0,324"]], widths=["44%", None, None, None, None, None, None], hl=(2,), size=19)}
<div class="row" style="gap:30px;margin-top:18px"><div style="width:360px"><div class="lbl">Kişi başına F1 (slayt 7)</div>{table([["Kişi", "EAR", "Haar"], ["K1", "0,881", "0,284"], ["K2", "0,884", "0,332"], ["K3", "0,946", "0,237"], ["K4", "0,922", "0,531"]], size=19)}</div>
<div class="grow" style="padding-top:28px">{bullets(["Eyeblink8: 8 video, 4 kişi, 408 kırpma, ~40 dk, 30 fps, 71 356 kare", "Kırpma kareleri %5,2: “hep açık” diyen sistem %94,8 doğru görünür", "Eşleştirme toleransı ±0,2 s (6 kare); bulunan kırpma 385 / 408 = %94", "Haar, N=1: 2428 yanlış alarm (göz kutusu bakışta ve ışıkta kayboluyor)", "Demo yedeği eb8_09: 44 kırpma, eşik 0,153, F1 0,976"], 18)}</div></div>""",
    )
)
EK.append(
    ek(
        6,
        f"{KICK}EK 5 · Çapraz doğrulama",
        "LOVO ve LOSO ayrıntısı",
        f"""<div class="row" style="gap:30px"><div style="width:700px"><img src="img/lovo_loso.png" alt="LOVO ve LOSO katları" style="width:640px;display:block">
<div style="margin-top:14px">{table([["Yöntem", "LOVO F1", "LOSO F1", "LOSO en kötü"], ["EAR kalibre", "0,901", "0,892", "0,795 (K2)"], ["EAR sabit eşik", "0,919", "0,895", "0,720 (K2)"], ["Haar", "0,290", "0,294", "—"]], hl=(1,), size=20)}</div></div>
<div class="grow">{table([["LOSO katı", "F1", "Seçilen ayar"], ["K1 (eb8_01, 02)", "0,868", "0,65 / N=1"], ["K2 (eb8_03, 04)", "0,795", "0,55 / N=2"], ["K3 (eb8_08, 09)", "0,959", "0,55 / N=1"], ["K4 (eb8_10, 11)", "0,949", "0,55 / N=1"]], size=19)}
<div style="font-size:19px;color:var(--mid);margin-top:16px;line-height:1.35">LOVO'da test kişisinin öbür videosu ayar seçiminde kalır (sızıntı). LOSO'da kişi tümden dışarıda: yeni kullanıcıyı temsil eder. Yalnız tam kırpmalarla LOSO: kalibre 0,913, sabit 0,914, Haar 0,283.</div></div></div>""",
    )
)
EK.append(
    ek(
        7,
        f"{KICK}EK 6 · Literatür",
        "Soukupová &amp; Čech ile tam karşılaştırma",
        f"""{table([["Yöntem", "Yüz noktası", "P", "R", "F1"], ["Soukupová: EAR eşik [9, 10]", "Intraface", "0,779", "0,779", "0,779"], ["Soukupová: EAR + SVM [9, 10]", "Intraface", "0,943", "0,962", "0,952"], ["Bizim: EAR sabit eşik (0,16, N=1)", "MediaPipe", "0,893", "0,919", "0,906"], ["Bizim: EAR kalibre, varsayılan", "MediaPipe", "0,858", "0,931", "0,893"]], widths=["40%", None, None, None, None], hl=(2,), size=22, pink={(2, 4)})}
<div style="margin-top:26px">{bullets(["Protokol tezden: aralık IoU &gt; 0,2, birebir eşleşme. Bizim ±0,2 s protokolde: 0,918 ve 0,905", "Soukupová eşiği (0,08) test verisinde en iyi F1'e göre seçilmiş; SVM 13 karelik EAR penceresiyle başka veride eğitilmiş", "Tez 394 kırpma sayıyor, biz 408: koşul birebir aynı değil; “makaleyi geçtik” demiyoruz"], 20)}</div>""",
    )
)
EK.append(
    ek(
        8,
        f"{KICK}EK 7 · Hata analizi",
        "Yanlış alarmlar, ifade filtresi ve kaçırmalar",
        f"""<div class="row" style="gap:40px"><div style="width:480px"><div class="lbl">Yanlış alarm nedeni (58)</div>{table([["Neden", "Sayı", "Pay"], ["Gülümseme", "27", "%47"], ["Aşağı bakma", "24", "%41"], ["Diğer", "7", "%12"], ["Toplam", "58", "%100"]], hl=(1, 2), size=19)}</div>
<div class="grow"><div class="lbl">İfade filtresi · LOSO deneyi</div>{table([["", "Filtre kapalı", "Filtre açık"], ["F1", "0,905", "0,929"], ["Yanlış alarm (FP)", "58", "20"], ["Kaçırma (FN)", "23", "37"], ["K2 kişisinin F1'i", "0,884", "0,817"]], size=19, pink={(4, 2)})}</div></div>
<div style="margin-top:20px">{bullets(["İki sütun aynı deneyden: dedektör sabit (0,70, N=2), filtre eşikleri 3 kişide seçildi, 4.'de test edildi", "0,892 ayrı deney: orada dedektörün oranı ve N'si de LOSO ile seçiliyor", "Filtre eşikleri tüm veride seçilseydi F1 0,946 (test verisinde seçildiği için iyimser)", "Kaçırmalar (23): 16'sında EAR eşiğe inmedi (çoğu yarım kırpma), 4 eşleştirme, 3 N'den kısa"], 19)}</div>""",
    )
)
EK.append(
    ek(
        9,
        f"{KICK}EK 8 · Test",
        "Test kapsamı: 140 test, %95",
        f"""<div class="row" style="gap:30px"><div class="col" style="width:280px"><div class="stat"><div class="n">140</div><div class="c">otomatik test (pytest)</div></div><div class="stat"><div class="n">%95</div><div class="c">satır kapsamı (src/blink)</div></div></div>
<div style="width:520px">{table([["Modül", "Kapsam"], ["ear, config, expression, metrics", "%100"], ["calibration", "%98"], ["detector", "%97"], ["baseline_haar", "%96"], ["labels", "%95"], ["pipeline", "%94"], ["landmarks", "%93"], ["video", "%87"]], size=19)}</div>
<div class="grow">{bullets(["EAR, durum makinesi", "Eşleştirme, P/R/F1", "Uç durumlar", "Arayüz (AppTest)"], 21)}</div></div>""",
    )
)
EK.append(
    ek(
        10,
        f"{KICK}EK 9 · Terimler",
        "Anahtar terimler: Türkçe – İngilizce",
        f"""<div class="row" style="gap:30px"><div class="grow">{table(G["TERMS"], widths=["46%", None], num_from=9, size=19, bold_first=True)}</div><div class="grow">{table(G["TERMS2"], widths=["46%", None], num_from=9, size=19, bold_first=True)}</div></div>""",
    )
)


def refs(lst):
    return "".join(f'<p style="margin:0 0 9px">{html.escape(r, quote=False)}</p>' for r in lst)


EK.append(
    ek(
        11,
        f"{KICK}EK 10 · Kaynaklar",
        "Kaynaklar (IEEE)",
        f"""<div class="row" style="gap:34px;font-size:16.5px;line-height:1.3;margin-top:-8px"><div class="grow">{refs(G["REFS"])}</div><div class="grow">{refs(G["REFS2"])}</div></div>""",
    )
)
assert len(EK) == G["e"].page, (len(EK), G["e"].page)

# -- doldur ------------------------------------------------------------------------
tree = "".join(
    f'<div style="display:flex"><span style="font-family:JBMono,monospace;width:250px;{"font-weight:700" if not f.startswith(" ") else "padding-left:22px;box-sizing:border-box"}">{html.escape(f.strip())}</span><span class="muted">{html.escape(desc)}</span></div>'
    for f, desc in G["TREE"]
)
demo = "".join(
    f'<div style="display:flex;gap:18px;align-items:baseline;padding:12px 0;{"border-bottom:1px solid var(--line)" if i < len(G["demo"]) else ""}"><span style="font-size:29px;font-weight:700;color:var(--pink);width:22px">{i}</span><span style="font-size:25px">{html.escape(t)}</span></div>'
    for i, t in enumerate(G["demo"], 1)
)

tpl = (HERE / "sunum_sablon.html").read_text(encoding="utf-8")
out = tpl.replace("{{EAR_CODE}}", code_html(G["EAR_SRC"], on=(3, 4, 7)))
out = out.replace("{{SM_CODE}}", code_html(G["SM_SRC"], frag={1: 1, 2: 1, 3: 1, 4: 1, 6: 2, 7: 2}))
out = out.replace("{{TREE}}", tree).replace("{{DEMO_LIST}}", demo)
for page in range(1, G["MAIN_N"] + 1):
    out = out.replace(f"{{{{NOT:{page}}}}}", notes_html(page))
left = re.findall(r"\{\{[A-Z_]+(?::\d+)?\}\}", out)
assert not left, left
assert out.count("<section") == G["MAIN_N"], out.count("<section")

# EK dosyası: aynı baş ve betik, ana slaytların yerine EK slaytları
a, b = tpl.index("<!--ANA-->"), tpl.index("<!--/ANA-->") + len("<!--/ANA-->")
ek_out = tpl[:a] + "".join(EK) + tpl[b:]
ek_out = ek_out.replace(
    "<title>Otomatik Göz Kırpma Tespiti</title>", "<title>EK – Soru gelirse · Otomatik Göz Kırpma Tespiti</title>"
)
assert ek_out.count("<section") == G["e"].page

for name, txt in (("index.html", out), ("ek.html", ek_out)):
    dst = HERE / "html" / name
    dst.write_text(txt, encoding="utf-8")
    print(f"Kaydedildi: {dst.relative_to(HERE.parents[1])} ({txt.count('<section')} slayt)")
