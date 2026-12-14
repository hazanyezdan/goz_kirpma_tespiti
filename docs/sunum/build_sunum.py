# ruff: noqa: E501  (slayt metinleri ve kaynakça satırları bölünmeden okunur kalsın)
"""Ders sunumunu üretir: docs/sunum/sunum.pptx (+ konuşma süresi tahmini).

Çalıştırma (repo kökünden):
    python docs/sunum/gorseller.py      # yöntem görselleri (img/)
    python docs/sunum/build_sunum.py    # sunum.pptx
    soffice --headless --convert-to pdf --outdir docs/sunum docs/sunum/sunum.pptx

Bütün sayılar results/ altındaki CSV'lerden ve README'den alındı; kaynağı slayt
notlarında ya da olasi_sorular.md'de yazıyor.

Konuşmacı notu biçimi: önce konuşulacak metin; "Soru gelirse:" ile başlayan kısım
yalnızca hazırlık içindir, süre tahminine katılmaz.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _tasarim import (  # noqa: E402
    CODE_BG,
    DARK,
    LIGHT,
    LINE,
    MID,
    MX,
    PINK,
    PINK_BG,
    PINK_LIGHT,
    SW,
    WHITE,
    Deck,
    arrow,
    bullets,
    card,
    code,
    image,
    label,
    line,
    neden,
    rect,
    stat,
    table,
    text,
)

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
IMG = HERE / "img"
FIG = ROOT / "results" / "figures"
SHOT = ROOT / "docs" / "screenshots"

H, C = "Hazan", "Çağan"
WPM = 130  # konuşma hızı (kelime/dk)
DEMO_S = 150  # canlı demo için ayrılan süre (s)

d = Deck()

# =============================================================================
# 1. KAPAK
# =============================================================================
s = d.plain(
    "Kapak",
    H,
    """Herkese merhaba. Ben Hazan Yezdan Yıldırım, arkadaşım Çağan Oban. Sayısal Görüntü İşleme
dersi için hazırladığımız projeyi anlatacağız: bir kameradan ya da videodan göz kırpmalarını
otomatik sayan bir sistem. Sunumun ilk yarısını, yani problemi ve yöntemi ben anlatacağım;
uygulamayı, canlı demoyu ve değerlendirmeyi Çağan anlatacak. Kodun tamamı GitHub'da,
QR kodla açabilirsiniz.""",
)
rect(s, 0, 0, 0.28, 7.5, fill=PINK)
text(
    s,
    0.95,
    0.7,
    9,
    0.35,
    "TEKİRDAĞ NAMIK KEMAL ÜNİVERSİTESİ · BİLGİSAYAR MÜHENDİSLİĞİ",
    13,
    PINK,
    bold=True,
    spacing=150,
)
text(s, 0.95, 1.55, 9.2, 1.0, "Otomatik Göz Kırpma Tespiti", 50, DARK, bold=True)
text(
    s,
    0.95,
    2.6,
    9.0,
    0.9,
    "Yüz noktaları, göz en-boy oranı (EAR) ve kişiye özel eşik ile gerçek zamanlı sayım",
    22,
    MID,
)
line(s, 0.95, 3.75, 3.4, 3.75, PINK, 2)
text(
    s,
    0.95,
    3.95,
    7.5,
    1.6,
    [
        [("Ders: ", {"color": MID}), ("Sayısal Görüntü İşleme", {"bold": True})],
        [("Öğretim üyesi: ", {"color": MID}), ("Ahmet Saygılı", {"bold": True})],
        [("Dönem: ", {"color": MID}), ("2026–2027 Güz", {"bold": True})],
    ],
    18,
    DARK,
    line_spacing=1.25,
)
text(
    s,
    0.95,
    5.45,
    8,
    1.0,
    [
        [("Hazan Yezdan Yıldırım", {"bold": True}), ("   1220606057", {"color": MID})],
        [("Çağan Oban", {"bold": True}), ("   1230606044", {"color": MID})],
    ],
    18,
    DARK,
    line_spacing=1.25,
)
image(s, IMG / "qr_github.png", 10.15, 3.7, 2.4, 2.4)
text(s, 9.4, 6.2, 3.9, 0.3, "github.com/hazanyezdan/goz_kirpma_tespiti", 11, MID, align=PP_ALIGN.CENTER)

# =============================================================================
# 2. KAZANIMLAR + İÇERİK
# =============================================================================
s = d.content(
    "Yol haritası",
    "Bu sunumun sonunda",
    H,
    """Sunumun sonunda dört şeyi net anlatmış olmak istiyoruz. Bir: göz kırpmayı neden ölçmek
isteriz. İki: bir videodan, sadece altı noktayla ve bir oranla kırpmayı nasıl çıkarıyoruz.
Üç: sonucu dürüst ölçmek ne demek; yani sistemi hiç görmediği bir kişide nasıl test ettik.
Dört: yöntemin nerede zorlandığı ve bunu nasıl iyileştirebileceğimiz. Sağda bölümleri
görüyorsunuz: problem, yöntem, uygulama ve demo, değerlendirme.""",
)
label(s, MX, 1.7, "Kazanımlar")
items = [
    ("01", "Göz kırpma neden ölçülür?"),
    ("02", "Videodan EAR ile kırpma nasıl çıkar?"),
    ("03", "Sonuç dürüstçe nasıl ölçülür? (LOSO)"),
    ("04", "Yöntem nerede zorlanır, nasıl düzelir?"),
]
for i, (n, t) in enumerate(items):
    y = 2.15 + i * 1.12
    text(s, MX, y, 0.9, 0.8, n, 34, PINK, bold=True)
    text(s, MX + 1.0, y + 0.12, 6.0, 0.8, t, 22, DARK)
    if i < 3:
        line(s, MX, y + 0.98, 7.4, y + 0.98, LINE)
label(s, 8.3, 1.7, "İçerik")
toc = [
    ("01", "Problem", "Hazan"),
    ("02", "Yöntem", "Hazan"),
    ("03", "Uygulama + Demo", "Çağan"),
    ("04", "Değerlendirme", "Çağan"),
]
for i, (n, t, who) in enumerate(toc):
    y = 2.15 + i * 1.12
    rect(s, 8.3, y, 4.45, 0.9, fill=PINK_BG if i % 2 == 0 else WHITE, border=LINE, rounded=True)
    text(s, 8.5, y + 0.1, 0.8, 0.7, n, 24, PINK, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 9.3, y + 0.1, 2.3, 0.7, t, 19, DARK, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 11.3, y + 0.1, 1.3, 0.7, who, 14, MID, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

# =============================================================================
# 01 PROBLEM
# =============================================================================
d.divider("01", "Problem", H, "Neden göz kırpmayı ölçmek istiyoruz?", "Önce problemle başlayalım.")

s = d.content(
    "Problem · Uygulama alanları",
    "Göz kırpma beş alanda işe yarıyor",
    H,
    """Göz kırpma istemsiz bir davranış ve kameradan, kişiye hiçbir şey takmadan ölçülebiliyor.
Bu yüzden birçok alanda kullanılıyor. Sürücü yorgunluğunda PERCLOS diye bir ölçü var:
gözün en az yüzde seksen kapalı kaldığı sürenin oranı; Amerikan karayolu idaresinin raporunda
uyanıklıkla ilişkisi gösterilmiş. Konuşamayan, ağır engelli kişiler kırpmayla bilgisayara
komut verebiliyor. Ekrana bakarken kırpma hızı ortalama beş kat düşüyor; bu da kuru gözle
ilişkili. Yüz tanımada bir fotoğrafın kameraya tutulup tutulmadığını kırpmayla anlayabiliyoruz.
Son olarak eğitimde dikkat tahmini için ön çalışmalar var. Her kartın altında kaynağı yazıyor.
Soru gelirse: ALS ve yoğun bakım örnekleri için doğrulanmış bir kaynak bulamadığımızdan
slayta koymadık; Grauman ve arkadaşlarının çalışması 'ağır engelli kullanıcılar' için.""",
)
cards = [
    ("Sürücü yorgunluğu", "PERCLOS: gözün ≥%80 kapalı kaldığı süre oranı; uyanıklıkla ilişkili", "[1] FHWA, 1998"),
    ("Engelli iletişimi", "Konuşamayan kişi kırpmayla bilgisayara komut verir", "[2] Grauman vd., 2003"),
    ("Ekran ve kuru göz", "Ekran başında kırpma hızı ortalama 5 kat düşüyor", "[3] Patel vd., 1991"),
    ("Canlılık testi", "Kameraya tutulan fotoğraf göz kırpamaz", "[4] Pan vd., 2007"),
    ("Eğitimde dikkat", "Kırpmadan dikkat düzeyi tahmini (ön çalışma)", "[5] Daza vd., 2021"),
]
cw, gap = 2.3, 0.13
for i, (t, b, src) in enumerate(cards):
    x = MX + i * (cw + gap)
    rect(s, x, 1.75, cw, 4.0, fill=WHITE, border=LINE, rounded=True)
    text(s, x + 0.2, 1.95, 0.8, 0.6, f"{i + 1:02d}", 26, PINK, bold=True)
    text(s, x + 0.2, 2.65, cw - 0.4, 0.8, t, 19, DARK, bold=True, line_spacing=1.0)
    text(s, x + 0.2, 3.55, cw - 0.4, 1.7, b, 15, MID, line_spacing=1.05)
    line(s, x + 0.2, 5.2, x + cw - 0.2, 5.2, LINE)
    text(s, x + 0.2, 5.28, cw - 0.4, 0.35, src, 11, LIGHT)
neden(
    s,
    MX,
    5.95,
    SW - 2 * MX,
    0.9,
    "Kırpma istemsizdir ve kameradan, kişiye bir şey takmadan ölçülür: ucuz ve temassız bir sinyal.",
    16,
    title="Neden göz kırpma?",
)

s = d.content(
    "Problem · Hedef",
    "Ne yapmak istedik, ne yapmadık?",
    H,
    """Hedefimiz dört maddeydi. Webcam ya da videoda kırpmaları gerçek zamanlı saymak. Eşiği
herkese aynı vermek yerine kişiye göre otomatik ayarlamak. Göz uzun süre kapalı kalırsa
uyarı vermek. Ve en önemlisi, sonucu herkese açık, etiketli bir veri setinde dürüstçe
ölçmek. Kapsam dışında bıraktıklarımız da önemli: bu bir tıbbi teşhis aracı değil,
yorgunluk teşhisi koymuyoruz, PERCLOS hesaplamıyoruz; tek kişiyi izliyoruz ve normal bir
webcam kullanıyoruz, kızılötesi kamera yok.""",
)
card(s, MX, 1.75, 6.0, 3.75, top_label="Hedefler")
bullets(
    s,
    MX + 0.3,
    2.35,
    5.5,
    3.0,
    [
        "Kırpmayı gerçek zamanlı saymak",
        "Eşiği kişiye göre otomatik bulmak",
        "Uzun kapanmada uyarı vermek",
        "Açık veri setinde dürüst ölçmek",
    ],
    23,
    gap=18,
)
card(s, 6.85, 1.75, 5.88, 3.75, top_label="Kapsam dışı", fill=WHITE)
bullets(
    s,
    7.15,
    2.35,
    5.4,
    3.0,
    [
        "Tıbbi teşhis ya da yorgunluk tanısı",
        "PERCLOS hesabı",
        "Aynı anda birden fazla kişi",
        "Kızılötesi / gece kamerası",
    ],
    23,
    color=MID,
    gap=18,
    marker_color=LIGHT,
)
neden(
    s,
    MX,
    5.75,
    SW - 2 * MX,
    1.05,
    "Hiç görülmemiş bir kişide, herkese açık Eyeblink8 verisinde F1 (kesinlik ve duyarlılığın dengesi).",
    16,
    title="Başarı ölçütü",
)

s = d.content(
    "Problem · Literatür",
    "Önceki çalışmalar ve bizim farkımız",
    H,
    """Bu tabloda dayandığımız çalışmalar var. Viola ve Jones'un Haar kaskadı klasik yüz ve göz
bulucu; biz onu karşılaştırma için kullandık. Kazemi ve Sullivan'ın yöntemi dlib'in altmış
sekiz yüz noktası. Soukupová ve Čech 2016'da EAR'ı tanımladı: eşikle ve SVM ile kırpma
buldular; bizim temel dayanağımız bu. Eyeblink8 veri setini Drutarovsky ve Fogelton yayınladı,
hareket vektörleriyle kırpma buldular; biz aynı veriyle ölçtük. MediaPipe ise yüz ağı ve iris
modeli; yüz noktalarını biz buradan alıyoruz. Bizim katkımız: eşiği kişiye göre kalibre etmek,
gürültüye karşı durum makinesi ve kişi-dışarıda-bırak ile dürüst ölçüm.""",
)
rows = [
    ["Çalışma", "Ne yaptılar?", "Bizden farkı"],
    [
        "Viola & Jones, 2001 [6]",
        "Haar + AdaBoost kaskadı ile hızlı yüz/göz bulma",
        "Biz yalnızca karşılaştırma tabanı yaptık",
    ],
    [
        "Kazemi & Sullivan, 2014 [14]",
        "Regresyon ağaçlarıyla 68 yüz noktası (dlib)",
        "Biz MediaPipe'ın 478 noktasını kullandık",
    ],
    [
        "Soukupová & Čech, 2016 [9]",
        "EAR'ı tanımladı; eşik ve SVM ile kırpma",
        "Eşiği kişiye kalibre ettik; LOSO ile ölçtük",
    ],
    [
        "Drutarovsky & Fogelton, 2014 [7]",
        "Eyeblink8 veri seti; hareket vektörleri",
        "Aynı veri; biz yüz noktası tabanlı",
    ],
    [
        "Kartynnik vd., 2019 [11, 12]",
        "MediaPipe yüz ağı (468) + iris (10 nokta)",
        "Hazır model; üstüne karar katmanı kurduk",
    ],
]
table(s, MX, 1.8, [3.45, 4.55, 4.13], rows, size=15, row_h=0.72, align=["l", "l", "l"], bold_cols=(0,))
text(s, MX, 6.35, 12, 0.4, "Numaralar kaynakçadaki sırayı gösterir (EK).", 12, LIGHT)

# =============================================================================
# 02 YÖNTEM
# =============================================================================
d.divider("02", "Yöntem", H, "Bir kareden bir kırpma sayısına", "Şimdi yöntemi adım adım anlatacağım.")

s = d.content(
    "Yöntem · Genel akış",
    "Beş adımlı işlem hattı",
    H,
    """Sistemin tamamı beş adım; dersin ilk haftasında gördüğümüz görüntü işleme adımlarına
birebir oturuyor. Önce görüntü edinme: kamera ya da video karesi. Sonra yüz ve yüz noktaları;
burası işin öğrenmeli kısmı, hazır bir sinir ağı kullanıyoruz. Üçüncü adım öznitelik
çıkarımı: noktalar arası Öklid uzaklığından EAR hesaplıyoruz. Dördüncü adım karar: kişiye özel
eşik ve durum makinesi. Son adım çıktı: sayaç, dakikadaki kırpma ve uyarı. Yani zor işi,
yüzü bulmayı öğrenmeli modele bırakıp, kararı açıklanabilir klasik yöntemlerle veriyoruz.
Soru gelirse: uçtan uca derin öğrenme için dört kişilik, 408 kırpmalık veri az; o veriyi
eğitime harcarsak test için veri kalmaz ve model kişileri ezberler.""",
)
steps = [
    ("1", "Görüntü edinme", "Kamera / video karesi", "Hafta 1", None),
    ("2", "Yüz + noktalar", "MediaPipe, 478 nokta", "Hafta 13", "ÖĞRENMELİ"),
    ("3", "Öznitelik: EAR", "Öklid uzaklığı oranı", "Hafta 2", "KLASİK"),
    ("4", "Karar", "Kişisel eşik + durum makinesi", "Hafta 6–7", "KLASİK"),
    ("5", "Çıktı", "Sayaç, kırpma/dk, uyarı", "Hafta 1", None),
]
bw, bg = 2.15, 0.33
for i, (n, t, b, wk, badge) in enumerate(steps):
    x = MX + i * (bw + bg)
    y = 2.0
    strong = badge == "KLASİK"
    rect(s, x, y, bw, 2.55, fill=PINK_BG if strong else WHITE, border=PINK if strong else LINE, rounded=True)
    text(s, x + 0.2, y + 0.15, 0.8, 0.6, n, 30, PINK, bold=True)
    text(s, x + 0.2, y + 0.85, bw - 0.35, 0.75, t, 18, DARK, bold=True, line_spacing=1.0)
    text(s, x + 0.2, y + 1.6, bw - 0.35, 0.85, b, 14, MID, line_spacing=1.0)
    text(s, x, y + 2.7, bw, 0.35, wk, 13, MID, bold=True, align=PP_ALIGN.CENTER)
    if badge:
        rect(s, x + 0.35, y - 0.2, bw - 0.7, 0.38, fill=PINK if strong else DARK, rounded=True, radius=0.5)
        text(
            s,
            x + 0.35,
            y - 0.2,
            bw - 0.7,
            0.38,
            badge,
            11,
            WHITE,
            bold=True,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
            spacing=100,
        )
    if i < 4:
        arrow(s, x + bw + 0.02, y + 1.27, x + bw + bg - 0.02, y + 1.27, PINK, 3)
text(s, MX, 5.15, 6.2, 0.3, "Hafta numaraları: dersin ilgili konusu", 12, LIGHT)
neden(
    s,
    MX,
    5.6,
    SW - 2 * MX,
    1.2,
    "Neden uçtan uca derin öğrenme değil? 4 kişi, 408 kırpma eğitime az; zor kısım (yüz bulma) hazır modelde, "
    "karar ise açıklanabilir ve eğitim verisi istemiyor.",
    16,
    title="Neden klasik + öğrenmeli birlikte?",
)

s = d.content(
    "Yöntem · Yüz noktaları",
    "MediaPipe: her karede 478 yüz noktası",
    H,
    """Yüz noktalarını Google'ın MediaPipe Face Landmarker modeliyle alıyoruz. Bu bir evrişimli
sinir ağı; her karede yüzün üç boyutlu ağını çıkarıyor: 468 yüz noktası ve 10 iris noktası,
toplam 478. Biz bunlardan her göz için 6 nokta seçiyoruz: iki köşe, üst kapaktan iki,
alt kapaktan iki. Bu altı noktanın doğru yerde olduğunu kendimiz kontrol ettik: elle
işaretlediğimiz göz köşelerine ortalama uzaklık 1,78 piksel; göz genişliği yaklaşık 26 piksel
olduğu için bu yüzde yedinin altında bir hata. Neden MediaPipe: tek pip paketiyle kuruluyor,
normal işlemcide gerçek zamanlı çalışıyor ve kapak konumunu veriyor; Haar yalnızca göz kutusu
verir. Soru gelirse: dlib'in 68 noktası da olurdu ama Windows'ta kurulumu derleme istiyor ve
göz başına yine 6 nokta veriyor.""",
)
image(s, ROOT / "results" / "index_check" / "eye_indices.png", MX, 1.75, 7.0, 3.2, border=True)
text(s, MX, 5.05, 7.0, 0.3, "Seçilen 6 göz noktası; Eyeblink8 karesi üzerinde (verify_eye_indices.py)", 12, LIGHT)
stat(s, 7.95, 1.75, 2.3, 1.6, "478", "yüz noktası\n(468 + 10 iris)", 44)
stat(s, 10.43, 1.75, 2.3, 1.6, "6", "nokta / göz\n(EAR için)", 44)
stat(s, 7.95, 3.5, 4.78, 1.5, "1,78 px", "elle işaretlenen köşelere ortalama uzaklık\n(göz genişliği ≈ 26 px)", 40)
neden(
    s,
    MX,
    5.5,
    SW - 2 * MX,
    1.3,
    "MediaPipe: tek paket, normal işlemcide gerçek zamanlı ve göz kapağının yerini veriyor (Haar yalnız kutu verir). "
    "6 nokta: EAR tanımı 2 köşe + her kapaktan 2 nokta ister [9].",
    15,
)

s = d.content(
    "Yöntem · Öznitelik",
    "EAR: gözün yüksekliği bölü genişliği",
    H,
    """EAR, göz en-boy oranı demek. Pay kısmında iki dikey uzaklık var, paydada yatay uzaklığın
iki katı; iki katı çünkü iki dikey ölçümün ortalamasını almış oluyoruz. Uzaklıklar Öklid
uzaklığı, ikinci haftada gördüğümüz. Elle bir örnek: göz köşeleri arası 30 piksel, iki dikey
uzaklık 10'ar piksel. EAR, 20 bölü 60, yani 0,33. Göz kapanınca dikeyler 1,5 piksele iniyor:
3 bölü 60, 0,05. Kişi kameraya iki kat yaklaşırsa bütün uzaklıklar iki katına çıkar ama oran
aynı kalır; bu yüzden EAR ölçekten bağımsız. Neden EAR: tek bir sayı, eğitim gerektirmiyor
ve kameraya uzaklıktan etkilenmiyor. Soru gelirse: Öklid uzaklığı döndürmede de değişmez,
yani baş hafif eğilince EAR bozulmaz.""",
)
rect(s, MX, 1.75, 6.6, 1.3, fill=PINK_BG, rounded=True)
text(
    s,
    MX,
    1.75,
    6.6,
    1.3,
    [[("EAR = ", {"bold": True}), ("( ‖p2 − p6‖ + ‖p3 − p5‖ ) / ( 2 · ‖p1 − p4‖ )", {})]],
    24,
    DARK,
    align=PP_ALIGN.CENTER,
    anchor=MSO_ANCHOR.MIDDLE,
)
image(s, ROOT / "assets" / "eye_schema.png", MX, 3.2, 6.6, 2.25)
text(s, MX, 5.5, 6.6, 0.3, "‖·‖: Öklid uzaklığı (Hafta 2)", 13, MID)
label(s, 7.6, 1.75, "Elle örnek (piksel)")
rows = [
    ["Durum", "Dikeyler", "Yatay", "EAR"],
    ["Açık", "10 + 10", "30", "20 / 60 = 0,33"],
    ["Kapalı", "1,5 + 1,5", "30", "3 / 60 = 0,05"],
    ["2× yakın", "20 + 20", "60", "40 / 120 = 0,33"],
]
table(s, 7.6, 2.15, [1.3, 1.35, 0.9, 1.6], rows, size=16, row_h=0.55, highlight=(3,))
text(s, 7.6, 4.45, 5.1, 0.6, "Yaklaşınca tüm uzaklıklar 2 katına çıkar, oran aynı kalır.", 14, MID)
neden(
    s,
    7.6,
    5.15,
    5.13,
    1.65,
    "EAR tek bir sayı, eğitim istemez ve kameraya uzaklıktan etkilenmez (ölçekten bağımsız).",
    15,
)

s = d.content(
    "Yöntem · Kalibrasyon",
    "Eşik herkese aynı değil: kişiye göre bulunuyor",
    H,
    """Gözü kapalı saymak için bir eşik gerekiyor. Ama açık göz EAR'ı kişiden kişiye değişiyor;
bizim veride 0,22 ile 0,31 arası. Bu yüzden eşiği sabit vermek yerine kişiye göre buluyoruz;
bu, dersteki uyarlanır eşiklemenin zamandaki karşılığı. Yüz ilk göründüğü andan itibaren üç
saniye boyunca EAR topluyoruz. Kişi bu sırada kırpabilir; o yüzden en düşük yüzde yirmiyi
atıp kalanın ortalamasını alıyoruz. Eşik, bu açık göz değerinin yüzde yetmişi. Grafikte
gerçek bir video var: açık göz 0,2185, eşik 0,153. Neden kalibrasyon: göz yapısı küçük bir
kişide açık göz EAR'ı 0,18 olunca sabit 0,21 eşiği hiç kırpma saymadı, kalibre eşik saydı.
Soru gelirse: Otsu neden değil? Otsu iki tepeli bir histogram ister; üç saniyede karelerin
çoğu açık göz, kırpma karelerin yaklaşık yüzde beşi, histogram iki tepeli değil.""",
)
image(s, IMG / "kalibrasyon.png", MX, 1.65, 8.0, 3.37)
text(s, MX, 5.05, 8.0, 0.3, "Gerçek veri: eb8_09'un ilk 8 saniyesi; projenin Calibrator sınıfıyla", 12, LIGHT)
label(s, 8.95, 1.75, "Nasıl?")
bullets(
    s,
    8.95,
    2.15,
    3.8,
    3.0,
    [
        "Yüz görülünce 3 s EAR topla",
        "En düşük %20'yi at",
        "Kalanın ortalaması = açık göz",
        "Eşik = 0,70 × açık göz",
    ],
    18,
    gap=12,
)
neden(
    s,
    MX,
    5.5,
    SW - 2 * MX,
    1.3,
    "Açık göz EAR'ı kişiden kişiye 0,22–0,31 arası değişiyor. Küçük gözlü testte (açık 0,18) sabit 0,21 eşik "
    "0 kırpma saydı, kalibre eşik saydı. Hafta 7: uyarlanır eşikleme.",
    15,
    title="Neden kalibrasyon?",
)

s = d.content(
    "Yöntem · Karar",
    "Durum makinesi: kapan, açıl, bir kez say",
    H,
    """Eşiğin altına inmek tek başına kırpma demek değil. Tek karelik gürültüde de EAR bir anlık
düşebilir. Bu yüzden üç durumlu bir makine kullanıyoruz: açık, kapanıyor, kapalı. EAR en az
N ardışık kare eşiğin altında kalırsa göz kapalı sayılıyor; göz tekrar açılınca bir kırpma
sayılıyor. N'den kısa düşüşler gürültü olarak atılıyor. Bu aslında altıncı haftadaki
morfolojik açmanın tek boyutlu hâli: ikili diziden N'den kısa parçaları siliyoruz. N'yi
iki seçtik çünkü etiketlerde en kısa kırpma 4 kare, ortanca 8 kare, yani 267 milisaniye;
30 fps'de bir kırpma 6 ila 13 kare sürüyor, iki kare şartı gerçek kırpmaya dar gelmiyor.
Soru gelirse: 15 fps kamerada eşik altındaki kısım 1-2 kareye iner; orada N=1 önerilir.""",
)
image(s, IMG / "durum_makinesi.png", MX, 1.6, 6.5, 3.06)
image(s, IMG / "morfolojik_acma.png", MX, 4.75, 6.5, 1.79)
text(s, MX, 6.55, 6.5, 0.3, "Alt: N=2 ile 1-B morfolojik açma (Hafta 6); temsilî dizi", 12, LIGHT)
stat(s, 7.45, 1.75, 2.55, 1.55, "8 kare", "ortanca kırpma\n(267 ms, 30 fps)", 36)
stat(s, 10.18, 1.75, 2.55, 1.55, "6–13", "kare: kırpmaların\n%80'i (200–433 ms)", 36)
text(s, 7.45, 3.4, 5.3, 0.3, "Eyeblink8 etiketleri, 408 kırpma (Hafta 2: zamanda örnekleme)", 12, LIGHT)
neden(
    s,
    7.45,
    3.85,
    5.28,
    2.95,
    "Kare kare eşik bir kırpmayı birden çok sayabilir; durum makinesi kapanma→açılma döngüsünü bir kez sayar. "
    "N=2: tek karelik gürültü atılır, en kısa kırpma (4 kare) yine sayılır.",
    15,
    title="Neden durum makinesi ve N=2?",
)

s = d.content(
    "Yöntem · Karşılaştırma tabanı",
    "Klasik yöntem: Haar kaskadı neden zayıf kaldı?",
    H,
    """Yöntemimizin gerçekten bir şey kattığını görmek için klasik bir taban yöntemle
karşılaştırdık: OpenCV'nin Haar göz kaskadı. Bu kaskad açık göz görüntüsüyle eğitilmiş;
kapalı gözü çoğunlukla bulamıyor. Biz de 'yüz var ama göz yok' durumunu kapalı saydık ve
aynı durum makinesine verdik; böylece fark sadece sinyalin kalitesinden geliyor. Sonuç:
Haar en iyi ayarında F1 0,32; EAR yöntemi 0,905. Sorun şu: göz kutusu yalnızca kırpmada değil,
başını çevirince, ışık değişince, gözlükte de kayboluyor. N=1'de 2428 yanlış alarm verdi.
Grafikte her video için iki yöntemin F1 değerini görüyorsunuz.""",
)
image(s, FIG / "ear_vs_haar_per_video.png", MX, 1.65, 8.1, 3.08)
text(s, MX, 4.8, 8.1, 0.3, "Video başına F1: EAR (en iyi ayar) ve Haar (en iyi ayar)", 12, LIGHT)
stat(s, 9.0, 1.75, 3.73, 1.45, "0,905", "EAR, varsayılan ayar (F1)", 44)
stat(s, 9.0, 3.35, 3.73, 1.45, "0,324", "Haar, en iyi ayar N=3 (F1)", 44)
bullets(
    s,
    MX,
    5.3,
    12,
    1.6,
    [
        "Haar açık gözle eğitilmiş; kapalı gözü bulamıyor",
        "“Göz kayboldu = kapalı” kuralı bakışta, ışıkta da tetikleniyor",
        "N=1'de 2428 yanlış alarm; aynı durum makinesiyle adil kıyas",
    ],
    17,
    gap=6,
)

# =============================================================================
# 03 UYGULAMA
# =============================================================================
d.divider(
    "03",
    "Uygulama",
    C,
    "Kütüphaneler, kritik kod, arayüz ve canlı demo",
    "Teşekkürler Hazan. Ben uygulama tarafını, demoyu ve sonuçları anlatacağım.",
)

s = d.content(
    "Uygulama · Kütüphaneler",
    "Hangi kütüphaneyi neden kullandık?",
    C,
    """Bunlar kullandığımız kütüphaneler. OpenCV video okuma, karelere çizim ve Haar taban yöntemi
için. MediaPipe yüz noktaları ve yüz ifadesi skorları için. NumPy ile Öklid uzaklığını tek
satırda hesaplıyoruz. Arayüz Streamlit ile yazıldı; tarayıcıdaki kamerayı Python'a
streamlit-webrtc getiriyor. Değerlendirme tabloları ve grafikler için pandas ve matplotlib,
kod kalitesi için pytest ve ruff. Neden Streamlit: arayüz için ayrı HTML ve JavaScript yazmadan,
algılama koduyla aynı dilde kaldık ve zamanı görüntü işleme kısmına ayırdık.
Soru gelirse: proje yapısı EK slaytta; her modül tek bir işi yapıyor.""",
)
rows = [
    ["Kütüphane", "Ne için?", "Neden bu?"],
    ["OpenCV", "Video okuma, çizim, Haar tabanı", "Standart, hızlı, Haar dahil"],
    ["MediaPipe", "478 yüz noktası, ifade skorları", "İşlemcide gerçek zamanlı"],
    ["NumPy", "EAR, vektör işlemleri", "Öklid uzaklığı tek satır"],
    ["Streamlit", "Web arayüzü", "Saf Python, ayrı JS yok"],
    ["streamlit-webrtc", "Tarayıcı kamerası", "Kareyi Python'a getirir"],
    ["pandas, matplotlib", "Sonuç tabloları, grafikler", "CSV + grafik kolay"],
    ["pytest, ruff", "140 test, kod stili", "Değişiklik bir şeyi bozmasın"],
]
table(s, MX, 1.75, [2.75, 4.0, 3.55], rows, size=16, row_h=0.5, align=["l", "l", "l"], bold_cols=(0,))
neden(
    s,
    MX,
    5.95,
    10.3,
    0.85,
    "Streamlit: arayüzü algılama koduyla aynı dilde yazdık; zamanı görüntü işlemeye ayırdık.",
    15,
)
image(s, IMG / "qr_github.png", 11.2, 4.85, 1.5, 1.5)
text(s, 10.9, 6.4, 2.1, 0.3, "kodun tamamı", 11, LIGHT, align=PP_ALIGN.CENTER)

EAR_SRC = """def eye_aspect_ratio(eye):
    p1, p2, p3, p4, p5, p6 = eye
    vertical = np.linalg.norm(p2 - p6) + np.linalg.norm(p3 - p5)
    horizontal = np.linalg.norm(p1 - p4)
    if horizontal < _EPS:
        return float("nan")
    return float(vertical / (2.0 * horizontal))"""

CAL_SRC = """def robust_open_eye_ear(samples, trim_percent=20.0):
    ...
    cut = np.percentile(arr, trim_percent)
    kept = arr[arr >= cut]
    return float(kept.mean())
# Calibrator.update(ear, t) içinden:
if self._t0 is None:
    self._t0 = t  # süre ilk geçerli örnekle (yüz görülünce) başlar
...
if (t - self._t0 >= self.seconds
        and len(self._samples) >= self.min_samples):
    self.open_ear = robust_open_eye_ear(self._samples, self.trim_percent)
    self.threshold = self.ratio * self.open_ear"""

s = d.content(
    "Uygulama · Kritik kod 1/2",
    "EAR ve kalibrasyon: formül koda birebir",
    C,
    """Kodun kritik iki parçası. Üstte EAR fonksiyonu: altı noktayı açıyoruz, iki dikey ve bir
yatay Öklid uzaklığını NumPy'ın norm fonksiyonuyla alıyoruz ve formüldeki oranı döndürüyoruz.
Yatay uzaklık sıfıra çok yakınsa, yani nokta geometrisi bozuksa, sıfıra bölmek yerine NaN
dönüyoruz; durum makinesi bu kareyi yok sayıyor. Altta kalibrasyon: yüzdelik dilimle en düşük
yüzde yirmiyi kesiyoruz, kalanın ortalaması açık göz değeri. Süre yüz ilk görüldüğünde
başlıyor ve en az on örnek toplanmadan bitmiyor. Eşik, oran çarpı açık göz.
Soru gelirse: neden NaN? Sıfır dönseydik o kare 'kapalı göz' sayılırdı.""",
)
end = code(s, MX, 1.55, 8.6, EAR_SRC, highlight=(3, 4, 7), size=11, title="src/blink/ear.py")
code(s, MX, end + 0.12, 8.6, CAL_SRC, highlight=(3, 4, 12, 13), size=11, title="src/blink/calibration.py (kısaltılmış)")
label(s, 9.55, 1.65, "Ne yapıyor?")
bullets(
    s,
    9.55,
    2.0,
    3.2,
    2.0,
    [
        "İki dikey, bir yatay uzaklık",
        "Bozuk geometri → NaN, 0 değil",
    ],
    15,
    gap=8,
)
bullets(
    s,
    9.55,
    4.1,
    3.2,
    2.6,
    [
        "En düşük %20 atılır",
        "Süre yüz görülünce başlar",
        "En az 10 örnek şartı",
        "Eşik = oran × açık göz",
    ],
    15,
    gap=8,
)

SM_SRC = """def update(self, ear, frame_idx, t):
    if not _is_valid(ear):            # yüz yok: durum değişmez
        ...                           # 0,5 s'den uzun kayıpta sıfırla
        return None
    if ear < self.threshold:          # göz kapalı
        if self.state == EyeState.OPEN:
            self._closed_count = 0
        self._closed_count += 1
        if self._closed_count >= self.consec_frames:
            self.state = EyeState.CLOSED
        else:
            self.state = EyeState.CLOSING
        return None
    if self.state == EyeState.CLOSED:  # göz yeniden açıldı
        self.blink_count += 1         # 1 kırpma
        ...
        self._reset_to_open()
        return blink
    if self.state == EyeState.CLOSING: # N'den kısa: gürültü
        self.short_rejected += 1
    self._reset_to_open()
    return None"""

s = d.content(
    "Uygulama · Kritik kod 2/2",
    "Durum makinesi: her kare için tek fonksiyon",
    C,
    """Bu da durum makinesinin her karede çağrılan fonksiyonu. Üç dal var. Yüz yoksa durumu
değiştirmiyoruz; çünkü yüzün görünmemesi gözün kapalı olduğunu göstermez. Yüz yarım
saniyeden uzun kaybolursa yarım kalan kırpmayı iptal ediyoruz. EAR eşiğin altındaysa kapalı
kare sayısını artırıyoruz; N'e ulaşınca durum kapalı oluyor. Göz tekrar açıldığında, eğer
kapalı durumdaysak bir kırpma sayıyoruz; sadece kapanıyor durumundaysak bu bir gürültü
düşüşüydü, sayılmıyor. Canlı kamera ve video analizi aynı sınıfı kullanıyor; yani ölçtüğümüz
kodla çalışan kod birebir aynı. Satır sonundaki yorumlar slayt için kısaltıldı.""",
)
code(
    s,
    MX,
    1.55,
    8.3,
    SM_SRC,
    highlight=(9, 10, 15, 20),
    size=11,
    title="src/blink/detector.py · BlinkStateMachine (kısaltılmış)",
)
label(s, 9.25, 1.65, "Üç dal")
dallar = [
    ("Yüz yok", "Durum değişmez; 0,5 s'den uzunsa iptal"),
    ("EAR < eşik", "Sayaç artar; N'e ulaşınca KAPALI"),
    ("Göz açıldı", "KAPALI'dan → 1 kırpma; KAPANIYOR'dan → gürültü"),
]
for i, (t, b) in enumerate(dallar):
    card(s, 9.25, 2.05 + i * 1.5, 3.48, 1.35, title=t, body=b, body_size=14, title_size=17)
text(s, 9.25, 6.6, 3.5, 0.3, "Canlı ve video aynı sınıfı kullanır.", 12, MID)

s = d.content(
    "Uygulama · Arayüz",
    "İki sekme: canlı kamera ve video analizi",
    C,
    """Arayüzde iki sekme var. Solda canlı kamera: görüntünün üstünde göz noktaları, yan panelde
kırpma sayısı, dakikadaki kırpma, eşik ve EAR grafiği. İlk üç saniye kalibrasyon; ekranda geri
sayım çıkıyor. Yüz yoksa ya da ortam çok karanlıksa ekranda yazıyor. Sağda video analizi: bir
video yüklüyorsunuz, isterseniz etiket dosyası da; sistem her kırpmayı bulup tabloya yazıyor,
etiket varsa doğru, yanlış ve kaçırılan kırpmaları ve F1'i hesaplıyor. İşlenmiş videoyu da
indirebiliyorsunuz. Hepsini birazdan canlı göstereceğim.""",
)
image(s, IMG / "arayuz_canli.png", MX, 1.65, 7.1, 4.0, border=True)
text(s, MX, 5.75, 7.1, 0.35, "1 · Canlı kamera: göz noktaları, sayaç, kırpma/dk", 15, DARK, bold=True)
text(s, MX, 6.15, 7.1, 0.6, "Ayar değişince sayaç korunur; ilk 3 s kalibrasyon geri sayımı", 13, MID)
image(s, IMG / "arayuz_video.png", 7.95, 1.65, 4.78, 1.84, border=True)
text(s, 7.95, 3.6, 4.78, 0.35, "2 · Video analizi: etiket varsa P/R/F1", 15, DARK, bold=True)
text(s, 7.95, 4.0, 4.78, 0.6, "eb8_09: 44 kırpma, eşik 0,153, F1 0,976", 13, MID)
label(s, 7.95, 4.75, "Ekranda başka ne var?")
bullets(
    s,
    7.95,
    5.1,
    4.78,
    1.8,
    ["EAR – zaman grafiği", "“Yüz yok”, “Ortam çok karanlık” uyarısı", "İşaretli videoyu indirme"],
    15,
    gap=6,
)

s = d.content(
    "Uygulama · Demo",
    "Canlı demo",
    C,
    """[Demo için yaklaşık 2,5 dakika] Şimdi canlı gösteriyorum. Adımlar:
1) Canlı Kamera sekmesini aç, Başlat. Üç saniye kameraya normal bak: 'Kameraya bakın, 3 sn'
yazısı; bitince eşik yan panelde görünür. 'Kalibrasyon yüz görülünce başlıyor' de.
2) Birkaç kez normal kırp: her kırpmada çerçeve parlar, sayaç artar.
3) Geniş gülümse, gözler kısılsın: büyük ihtimalle bir yanlış kırpma sayılır. 'Yanlış alarmların
yüzde 47'si buydu' de.
4) Kenar çubuğunda ifade filtresini aç, yine gülümse: 'Gülümseme' etiketiyle bastırılır, sayaç artmaz.
5) Gözünü bir saniye kapalı tut: kırmızı çerçeve ve 'UYANIK KALIN!' uyarısı (0,4 s'den uzun kapanma).
6) Kenar çubuğunda N'yi 2'den 3'e değiştir: sayaç sıfırlanmaz, eşik korunur.
7) Kamera çalışmazsa yedek plan: Video Analizi sekmesinde eb8_09 videosunu ve etiketini yükle:
44 kırpma, eşik 0,153, F1 0,976 çıkar.""",
)
rect(s, MX, 1.7, 6.0, 4.95, fill=PINK, rounded=True)
text(s, MX + 0.4, 2.0, 5.3, 0.5, "CANLI DEMO", 16, WHITE, bold=True, spacing=300)
text(s, MX + 0.4, 2.55, 5.3, 2.2, "Kamera açılıyor…", 44, WHITE, bold=True)
text(
    s,
    MX + 0.4,
    4.6,
    5.3,
    1.8,
    "Kamera çalışmazsa: Video Analizi sekmesi, eb8_09 videosu (44 kırpma, F1 0,976)",
    16,
    WHITE,
    line_spacing=1.1,
)
label(s, 7.0, 1.7, "Göstereceklerimiz")
demo = [
    "3 s kalibrasyon, eşik bulunur",
    "Normal kırpma sayılır",
    "Gülümseme: yanlış alarm",
    "İfade filtresi bunu düzeltir",
    "1 s göz kapalı: “UYANIK KALIN!”",
    "N değişir, sayaç korunur",
]
for i, t in enumerate(demo):
    y = 2.15 + i * 0.75
    text(s, 7.0, y, 0.6, 0.6, f"{i + 1}", 22, PINK, bold=True)
    text(s, 7.55, y + 0.05, 5.2, 0.6, t, 19, DARK)
    if i < len(demo) - 1:
        line(s, 7.0, y + 0.66, 12.73, y + 0.66, LINE)

# =============================================================================
# 04 DEĞERLENDİRME
# =============================================================================
d.divider(
    "04",
    "Değerlendirme",
    C,
    "Ne kadar iyi çalışıyor ve bunu nasıl ölçtük?",
    "Demoda nasıl çalıştığını gördük; şimdi ne kadar iyi çalıştığını sayılarla gösterelim.",
)

s = d.content(
    "Değerlendirme · Veri ve protokol",
    "Eyeblink8 ve kırpma nasıl “doğru” sayılır?",
    C,
    """Ölçüm için Eyeblink8 veri setini kullandık: 4 kişi, 8 video, 30 fps, toplam 408 etiketli
kırpma, yaklaşık 40 dakika. Neden bu veri: herkese açık, her kare etiketli, normal webcam
koşulunda ve Soukupová da kullanmış; sonuçlar kıyaslanabilir. Bir tespit,
bir etiketle artı eksi 0,2 saniye toleransla çakışıyorsa doğru sayılıyor; eşleştirme birebir.
Eşleşen tespit TP, eşleşmeyen tespit FP, bulunamayan etiket FN. Doğru negatif tanımsız: 'kırpma
olmayan olay' sayılamaz. Bu yüzden doğruluk, yani accuracy kullanmıyoruz: kareler üzerinden
bakarsak hiç kırpma yok diyen bir sistem bile karelerin yüzde 94,8'inde doğru olurdu.
Onun yerine kesinlik, duyarlılık ve F1 kullanıyoruz.""",
)
for i, (n, cap) in enumerate(
    (("8", "video"), ("4", "kişi"), ("408", "etiketli kırpma"), ("~40 dk", "30 fps, 71 356 kare"))
):
    stat(s, MX + i * 2.05, 1.7, 1.9, 1.35, n, cap, 34, 12)
image(s, IMG / "eslestirme.png", MX, 3.25, 8.05, 2.3)
text(s, MX, 5.6, 8.05, 0.3, "Tespit ile etiket ±0,2 s toleransla birebir eşleşir (temsilî)", 12, LIGHT)
card(s, 8.95, 1.7, 3.78, 3.85, top_label="Neden accuracy değil?")
text(
    s,
    9.17,
    2.25,
    3.4,
    1.5,
    "TN tanımsız. Karelerin yalnız %5,2'si kırpma: “hiç kırpma yok” diyen sistem %94,8 doğru olurdu.",
    15,
    MID,
    line_spacing=1.05,
)
text(
    s,
    9.17,
    3.85,
    3.4,
    1.6,
    [
        [("P", {"bold": True, "color": PINK}), (" = TP / (TP + FP)", {})],
        [("R", {"bold": True, "color": PINK}), (" = TP / (TP + FN)", {})],
        [("F1", {"bold": True, "color": PINK}), (" = 2PR / (P + R)", {})],
    ],
    17,
    DARK,
    line_spacing=1.2,
)
neden(
    s,
    MX,
    6.0,
    SW - 2 * MX,
    0.82,
    "Eyeblink8: açık, kare kare etiketli, webcam koşulu; Soukupová da kullandı, sonuç kıyaslanabilir.",
    15,
    title="Neden Eyeblink8?",
)

s = d.content(
    "Değerlendirme · Çapraz doğrulama",
    "Ayarı seçtiğimiz veriyle test etmiyoruz",
    C,
    """Önemli bir tuzak var: oran ve N ayarlarını seçip aynı veride test edersek, sonuç iyimser
olur; bu aşırı uyum. Bu yüzden çapraz doğrulama yaptık. LOVO'da her seferinde bir videoyu
dışarıda bırakıp ayarı kalan yedi videoda seçiyoruz. Ama aynı kişinin diğer videosu seçimde
kaldığı için sistem o kişiyi bir bakıma tanıyor; bu bir sızıntı. LOSO'da bir kişinin iki
videosunu birden dışarıda bırakıyoruz: dört kat, her katta test kişisi hiç görülmemiş.
Yeni bir kullanıcıda ne olacağını en dürüst LOSO söylüyor; bu yüzden ana sonucumuz LOSO.""",
)
image(s, IMG / "lovo_loso.png", MX, 1.6, 7.6, 2.68)
rows = [
    ["Yöntem", "LOVO F1", "LOSO F1", "LOSO en kötü kişi"],
    ["EAR kalibre", "0,901", "0,892", "0,795 (K2)"],
    ["EAR sabit eşik", "0,919", "0,895", "0,720 (K2)"],
    ["Haar", "0,290", "0,294", "—"],
]
table(s, MX, 4.55, [2.6, 1.5, 1.5, 2.0], rows, size=16, row_h=0.5, highlight=(1,))
text(s, MX, 6.6, 7.6, 0.3, "Ayar her katta yalnız eğitim kısmında seçildi (results/cv_results.csv)", 12, LIGHT)
neden(
    s,
    8.6,
    1.7,
    4.13,
    2.6,
    "Aynı kişinin başka videosu seçimde kalırsa sistem o kişiyi “tanır”. Yeni kullanıcıyı ölçmek için kişiyi tümden dışarıda bırakırız.",
    15,
    title="Neden LOSO?",
)
card(
    s,
    8.6,
    4.55,
    4.13,
    2.0,
    top_label="Aşırı uyum",
    body="Ayarı test verisinde seçmek = testi görmek. Tüm veride en iyi ayar 0,920; LOSO'da 0,892.",
    body_size=15,
)

s = d.content(
    "Değerlendirme · Sonuçlar",
    "Varsayılan ayarla 408 kırpmanın 385'i bulundu",
    C,
    """Ana sonuçlar. Varsayılan ayarımız, oran 0,70 ve N=2, tüm veride 408 kırpmanın 385'ini
buluyor; 58 yanlış alarm ve 23 kaçırma var. Kesinlik 0,869, duyarlılık 0,944, F1 0,905.
Dürüst ölçüm, yani kişi dışarıda bırakılınca F1 0,892. Klasik Haar en iyi ayarında bile 0,324.
Tabloda ayrıca tüm veride en iyi ayarları görüyorsunuz; bunlar biraz daha yüksek ama test
verisi üzerinde seçildikleri için iyimser; onları varsayılan yapmadık. Neden 0,70 seçtiğimizi
bir sonraki slayt anlatıyor.""",
)
stat(s, MX, 1.7, 3.9, 1.55, "0,905", "F1 · varsayılan (0,70, N=2), tüm veri", 46)
stat(s, MX + 4.12, 1.7, 3.9, 1.55, "0,892", "F1 · LOSO (yeni kişi), dürüst sonuç", 46, border=PINK)
stat(s, MX + 8.24, 1.7, 3.89, 1.55, "0,324", "F1 · Haar, en iyi ayarında", 46)
rows = [
    ["Ayar (tüm veri, 408 kırpma)", "TP", "FP", "FN", "P", "R", "F1"],
    ["EAR kalibre · varsayılan (0,70, N=2)", "385", "58", "23", "0,869", "0,944", "0,905"],
    ["EAR kalibre · en iyi (0,55, N=1)*", "375", "32", "33", "0,921", "0,919", "0,920"],
    ["EAR sabit · en iyi (0,16, N=2)*", "378", "33", "30", "0,920", "0,926", "0,923"],
    ["Haar · en iyi (N=3)*", "220", "730", "188", "0,232", "0,539", "0,324"],
]
table(s, MX, 3.55, [4.8, 1.1, 1.1, 1.1, 1.35, 1.35, 1.33], rows, size=16, row_h=0.52, highlight=(1,))
text(
    s,
    MX,
    6.25,
    12,
    0.5,
    "* Test verisinde seçilmiş ayar: iyimser, varsayılan yapılmadı. Kaynak: results/best_settings.csv, eval_grid.csv",
    12,
    LIGHT,
)

s = d.content(
    "Değerlendirme · Ayar seçimi",
    "Neden oran 0,70? En kötü kişiyi koruyor",
    C,
    """Bu ısı haritası farklı oran ve N değerlerinde F1'i gösteriyor. Tüm veride en iyi değer 0,55
civarında ama bu ortalama. Biz ayarı ortalamaya göre değil, en kötü kişiye göre seçtik. Sağdaki
tabloda her oranda genel F1 ile en kötü kişinin F1'i var. 0,55'te genel F1 0,912 ama en kötü
kişi 0,795'e düşüyor. 0,70'te genel F1 biraz düşük, 0,905, ama en kötü kişi 0,881 ile en
yüksek. Yeni kullanıcı o 'zor kişi' gibi olabilir; ona en iyi davranan ayarı seçtik.
Soru gelirse: 0,80'de yanlış alarm artıyor, en kötü kişi 0,768.""",
)
image(s, FIG / "f1_heatmap.png", MX, 1.6, 7.1, 2.96)
text(s, MX, 4.6, 7.1, 0.3, "F1 ısı haritası: oran × N, tüm veri (results/figures)", 12, LIGHT)
rows = [
    ["Oran (N=2)", "Genel F1", "En kötü kişi"],
    ["0,55", "0,912", "0,795"],
    ["0,60", "0,911", "0,849"],
    ["0,65", "0,914", "0,856"],
    ["0,70", "0,905", "0,881"],
    ["0,75", "0,890", "0,843"],
    ["0,80", "0,846", "0,768"],
]
table(s, 8.05, 1.7, [1.55, 1.5, 1.63], rows, size=16, row_h=0.47, highlight=(4,))
text(s, 8.05, 5.1, 4.7, 0.3, "results/subject_robustness.csv", 12, LIGHT)
neden(
    s,
    MX,
    5.5,
    SW - 2 * MX,
    1.3,
    "Ortalamayı değil en kötü kişiyi koruyoruz: 0,70'te en kötü kişi 0,881 (0,55'te 0,795). "
    "Yeni kullanıcı o “zor kişi” gibi olabilir.",
    16,
    title="Neden 0,70?",
)

s = d.content(
    "Değerlendirme · Literatürle kıyas",
    "Soukupová & Čech ile aynı protokolde kıyas",
    C,
    """Sonucu makaleyle kıyaslamak için onların protokolünü uyguladık: aralıkların kesişimi
birleşimin yüzde yirmisinden büyükse eşleşme. Burada dürüst olmamız gerekiyor. Onların basit
eşik yöntemi F1 0,779; bizim sabit eşikli EAR'ımız 0,906, kalibre varsayılanımız 0,893. Yani
eşik yöntemini geçiyoruz; bunun büyük kısmı daha iyi yüz noktası modelinden geliyor
olabilir. Ama onların SVM yöntemi 0,952 ile bizden iyi. SVM, 13 karelik EAR penceresine bakan
öğrenmeli bir sınıflandırıcı ve başka veri setleriyle eğitilmiş. Ayrıca onların tezi 394
kırpma sayıyor, biz 408; birebir aynı koşul değil. Makaleyi geçtik demiyoruz.""",
)
rows = [
    ["Yöntem", "Yüz noktası", "P", "R", "F1"],
    ["Soukupová: EAR eşik [9, 10]", "Intraface", "0,779", "0,779", "0,779"],
    ["Soukupová: EAR + SVM [9, 10]", "Intraface", "0,943", "0,962", ("0,952", PINK)],
    ["Bizim: EAR sabit eşik (0,16, N=1)", "MediaPipe", "0,893", "0,919", "0,906"],
    ["Bizim: EAR kalibre, varsayılan", "MediaPipe", "0,858", "0,931", "0,893"],
]
table(s, MX, 1.75, [4.9, 2.0, 1.35, 1.35, 1.35], rows, size=17, row_h=0.6, highlight=(2,))
text(s, MX, 4.85, 11, 0.3, "Protokol: IoU > 0,2, birebir eşleşme (tezden). results/paper_comparison.csv", 12, LIGHT)
card(
    s,
    MX,
    5.3,
    6.0,
    1.5,
    top_label="Dürüst sonuç",
    body="Eşik yöntemini geçiyoruz; SVM bizden iyi. “Makaleyi geçtik” demiyoruz.",
    body_size=16,
)
card(
    s,
    6.85,
    5.3,
    5.88,
    1.5,
    top_label="Aynı koşul değil",
    body="Tez 394 kırpma sayıyor, biz 408. Farklı yüz noktası modeli; SVM başka veriyle eğitilmiş.",
    body_size=15,
)

s = d.content(
    "Değerlendirme · Hata analizi",
    "Yanlış alarmların %88'i iki ifadeden geliyor",
    C,
    """58 yanlış alarmın tek tek nedenine baktık. 27'si gülümseme: yanaklar alt kapağı itiyor, göz
kısılıyor, EAR eşiğin altına iniyor. 24'ü aşağı bakma: üst kapak iniyor, göz açık olduğu
hâlde EAR düşüyor. İkisi birlikte yüzde 88. MediaPipe bu iki ifadeyi zaten skor olarak
veriyor; biz de bir ifade filtresi yazdık. Filtrenin eşiklerini dürüst olsun diye LOSO içinde
seçtik: F1 0,905'ten 0,929'a çıktı, yanlış alarm 58'den 20'ye indi. Ama kaçırma 23'ten 37'ye
çıktı ve bir kişide, K2'de, F1 düştü. Bu yüzden filtre isteğe bağlı, varsayılan kapalı.
Soru gelirse: 23 kaçırmanın 16'sında EAR eşiğe hiç inmedi; çoğu yarım kırpma.""",
)
image(s, IMG / "fp_gulumseme.png", MX, 1.6, 3.6, 2.56, border=True)
image(s, IMG / "fp_asagi_bakma.png", MX + 3.75, 1.6, 3.6, 2.56, border=True)
text(s, MX, 4.2, 3.6, 0.3, "Gülümseme: 27 / 58", 14, DARK, bold=True, align=PP_ALIGN.CENTER)
text(s, MX + 3.75, 4.2, 3.6, 0.3, "Aşağı bakma: 24 / 58", 14, DARK, bold=True, align=PP_ALIGN.CENTER)
label(s, 8.2, 1.65, "İfade filtresi, LOSO")
rows = [
    ["", "Kapalı", "Açık"],
    ["F1", "0,905", "0,929"],
    ["Yanlış alarm (FP)", "58", "20"],
    ["Kaçırma (FN)", "23", "37"],
    ["K2 kişisinin F1'i", "0,884", ("0,817", PINK)],
]
table(s, 8.2, 2.0, [2.3, 1.1, 1.13], rows, size=16, row_h=0.47)
text(s, 8.2, 4.45, 4.5, 0.3, "results/expression_filter_*.csv", 12, LIGHT)
neden(
    s,
    MX,
    4.75,
    7.35,
    2.05,
    "Yanlış alarmların %88'i gülümseme ve aşağı bakma; MediaPipe bu ifadeleri zaten ölçüyor, ek model gerekmiyor. "
    "Bir kişide kötüleştiği için varsayılan kapalı.",
    15,
    title="Neden ifade filtresi?",
)
card(
    s,
    8.2,
    4.95,
    4.53,
    1.85,
    top_label="Kaçırmalar (23)",
    body="16'sında EAR eşiğe inmedi (çoğu yarım kırpma); 4 eşleştirme, 3 N'den kısa.",
    body_size=15,
)

s = d.content(
    "Kapanış · Kısıtlar",
    "Kısıtlar ve nasıl iyileştirilir?",
    H,
    """Teşekkürler Çağan. Kapanışa geçmeden kısıtlarımızı açıkça söylemek istiyoruz. Veri setinde kişi bilgisi yok; videoları kişilere
biz eşledik: kıyafet, oda ve kayıt saatine bakarak. Veride yalnız bir video gözlüklü; gözlük
yansımasında genelleme ölçülmedi. Karanlıkta yüz bulunamayabiliyor; uygulama bunu söylüyor ama
algılamayı iyileştirmiyor; burada histogram eşitleme, örneğin CLAHE, denenebilir. Kadrajda iki
kişi varsa yalnız biri izleniyor. Geliştirme Linux'ta yapıldı; gerçek Windows ve fiziksel
kamerayla test edemedik, canlı kısmı sahte kamerayla uçtan uca test ettik. En büyük iyileştirme
ise Soukupová gibi EAR penceresine bakan öğrenmeli bir sınıflandırıcı; ama o da LOSO ile
ölçülmeli.""",
)
rows = [
    ["Kısıt", "Etkisi", "İyileştirme"],
    ["Kişi bilgisi veride yok", "Eşlemeyi biz yaptık (görsel)", "Kişi bilgisi olan veri seti"],
    ["Gözlük: 1 video", "Yansımada genelleme ölçülmedi", "Gözlüklü veriyle test"],
    ["Karanlık ortam", "Yüz bulunamayabilir", "Histogram eşitleme (CLAHE)"],
    ["Kadrajda iki yüz", "Yalnız biri izlenir", "Yüz takibi / kişi seçimi"],
    ["Windows + gerçek kamera", "Test edilmedi (sahte kamera)", "Gerçek cihazda deneme"],
    ["Basit eşik kararı", "SVM'in gerisinde (0,906 – 0,952)", "Öğrenmeli sınıflandırıcı + LOSO"],
]
table(s, MX, 1.75, [3.6, 4.2, 4.33], rows, size=16, row_h=0.62, align=["l", "l", "l"], bold_cols=(0,))
text(s, MX, 6.3, 12, 0.4, "Ayrıntı: README, “Bilinen kısıtlar” bölümü", 12, LIGHT)

# =============================================================================
# KAPANIŞ
# =============================================================================
s = d.content(
    "Kapanış",
    "Akılda kalması gerekenler",
    H,
    """Toparlarsak, akılda kalmasını istediğimiz beş şey var. Bir: göz kırpmayı göz başına altı
nokta ve tek bir oranla, EAR ile ölçüyoruz. İki: eşik herkese aynı değil; üç saniyelik
kalibrasyonla kişiye göre bulunuyor. Üç: durum makinesi gürültüyü atıyor ve her kırpmayı bir
kez sayıyor. Dört: hiç görmediği bir kişide F1 0,892; klasik Haar ise 0,324. Beş: hatalarımızın
çoğu gülümseme ve aşağı bakmadan geliyor ve bunu dürüstçe raporladık; makaledeki SVM hâlâ
bizden iyi.""",
)
keys = [
    ("6 nokta + 1 oran", "EAR göz kırpmayı ölçeğe bağlı olmadan ölçer"),
    ("Kişiye özel eşik", "3 s kalibrasyon, eşik = 0,70 × açık göz"),
    ("Durum makinesi", "Gürültüyü atar, kırpmayı bir kez sayar"),
    ("Dürüst ölçüm", "Yeni kişide (LOSO) F1 0,892; Haar 0,324"),
    ("Sınırını biliyor", "Hatalar gülümseme ve aşağı bakmada; SVM daha iyi"),
]
for i, (t, b) in enumerate(keys):
    y = 1.75 + i * 1.0
    text(s, MX, y, 0.8, 0.8, f"{i + 1}", 34, PINK, bold=True)
    text(s, MX + 0.85, y + 0.08, 4.0, 0.6, t, 22, DARK, bold=True)
    text(s, MX + 5.0, y + 0.12, 7.1, 0.6, b, 19, MID)
    if i < 4:
        line(s, MX, y + 0.88, SW - MX, y + 0.88, LINE)

s = d.plain(
    "Sorular",
    H,
    """Son cümlemiz şu: göz kırpmayı altı nokta ve bir oranla, kişiye göre ayarlayarak sayıyoruz ve
ne kadar iyi saydığımızı hiç görmediğimiz bir kişide ölçtük. Dinlediğiniz için teşekkürler;
sorularınızı alabiliriz.""",
)
rect(s, 0, 0, 0.28, 7.5, fill=PINK)
text(s, 0.95, 1.0, 8.5, 0.4, "KAPANIŞ", 13, PINK, bold=True, spacing=200)
text(
    s,
    0.95,
    1.5,
    8.6,
    2.4,
    "Göz kırpmayı 6 nokta ve bir oranla, kişiye göre ayarlayarak sayıyoruz; başarısını hiç görmediğimiz bir kişide ölçtük.",
    30,
    DARK,
    bold=True,
    line_spacing=1.05,
)
line(s, 0.95, 4.25, 3.4, 4.25, PINK, 2)
text(s, 0.95, 4.5, 8, 1.2, "Teşekkürler · Sorular?", 48, PINK, bold=True)
text(s, 0.95, 5.75, 8, 0.8, "Hazan Yezdan Yıldırım · Çağan Oban", 18, MID)
image(s, IMG / "qr_github.png", 10.0, 2.2, 2.6, 2.6)
text(s, 9.3, 4.9, 4.0, 0.3, "github.com/hazanyezdan/goz_kirpma_tespiti", 11, MID, align=PP_ALIGN.CENTER)
MAIN_LAST = d.page

# =============================================================================
# EK
# =============================================================================
d.divider(
    "EK",
    "Yedek slaytlar",
    "Soru gelirse",
    "Kaynaklar, terimler, türetme ve tüm tablolar",
    "Soru gelirse açılacak slaytlar.",
)

REFS = [
    "[1] Federal Highway Administration, “PERCLOS: A valid psychophysiological measure of alertness as assessed by psychomotor vigilance,” Tech Brief FHWA-MCRT-98-006, Oct. 1998.",
    "[2] K. Grauman, M. Betke, J. Lombardi, J. Gips, G. R. Bradski, “Communication via eye blinks and eyebrow raises: video-based human-computer interfaces,” Univ. Access Inf. Soc., vol. 2, 2003, doi:10.1007/s10209-003-0062-x.",
    "[3] S. Patel, R. Henderson, L. Bradley, B. Galloway, L. Hunter, “Effect of visual display unit use on blink rate and tear stability,” Optom. Vis. Sci., vol. 68, no. 11, pp. 888–892, 1991.",
    "[4] G. Pan, L. Sun, Z. Wu, S. Lao, “Eyeblink-based anti-spoofing in face recognition from a generic webcamera,” in Proc. IEEE ICCV, 2007, pp. 1–8, doi:10.1109/ICCV.2007.4409068.",
    "[5] R. Daza, D. DeAlcala, A. Morales, R. Tolosana, R. Cobos, J. Fierrez, “ALEBk: Feasibility study of attention level estimation via blink detection applied to e-learning,” arXiv:2112.09165, 2021.",
    "[6] P. Viola, M. Jones, “Rapid object detection using a boosted cascade of simple features,” in Proc. IEEE CVPR, 2001.",
    "[7] T. Drutarovsky, A. Fogelton, “Eye blink detection using variance of motion vectors,” in ECCV 2014 Workshops, LNCS vol. 8927, Springer, 2015.",
    "[8] A. Fogelton, W. Benesova, “Eye blink detection based on motion vectors analysis,” Comput. Vis. Image Underst., vol. 148, pp. 23–33, 2016.",
]
REFS2 = [
    "[9] T. Soukupová, J. Čech, “Real-time eye blink detection using facial landmarks,” in Proc. 21st Computer Vision Winter Workshop (CVWW), 2016.",
    "[10] T. Soukupová, “Eye blink detection using facial landmarks,” Research Report CTU-CMP-2016-05, Czech Technical University in Prague, 2016.",
    "[11] Y. Kartynnik, A. Ablavatski, I. Grishchenko, M. Grundmann, “Real-time facial surface geometry from monocular video on mobile GPUs,” CVPR Workshops, 2019, arXiv:1907.06724.",
    "[12] A. Ablavatski, A. Vakunov, I. Grishchenko, K. Raveendran, M. Zhdanovich, “Real-time pupil tracking from monocular video for digital puppetry,” arXiv:2006.11341, 2020.",
    "[13] C. Lugaresi vd., “MediaPipe: A framework for building perception pipelines,” arXiv:1906.08172, 2019.",
    "[14] V. Kazemi, J. Sullivan, “One millisecond face alignment with an ensemble of regression trees,” in Proc. IEEE CVPR, 2014, pp. 1867–1874.",
    "[15] N. Dalal, B. Triggs, “Histograms of oriented gradients for human detection,” in Proc. IEEE CVPR, 2005, vol. 1, pp. 886–893.",
]
for part, refs in ((1, REFS), (2, REFS2)):
    s = d.content("EK · Kaynaklar", f"Kaynaklar ({part}/2)", "", "IEEE biçiminde kaynakça.")
    text(s, MX, 1.7, SW - 2 * MX, 5.2, refs, 14, DARK, line_spacing=1.12)
    for p in s.shapes[-1].text_frame.paragraphs:
        p.space_after = Pt(8)

s = d.content("EK · Terimler", "Terimler: Türkçe – İngilizce", "", "Sunumdaki terimlerin İngilizce karşılıkları.")
terms = [
    ["Türkçe", "İngilizce"],
    ["Göz kırpma", "Eye blink"],
    ["Yüz noktası", "Facial landmark"],
    ["Göz en-boy oranı", "Eye Aspect Ratio (EAR)"],
    ["Uyarlanır eşikleme", "Adaptive thresholding"],
    ["Kırpılmış ortalama", "Trimmed mean"],
    ["Durum makinesi", "State machine"],
    ["Morfolojik açma", "Morphological opening"],
    ["Yüz ifadesi skorları", "Blendshapes"],
]
terms2 = [
    ["Türkçe", "İngilizce"],
    ["Doğru / yanlış pozitif", "True / false positive (TP / FP)"],
    ["Yanlış negatif (kaçırma)", "False negative (FN)"],
    ["Kesinlik / duyarlılık", "Precision / recall"],
    ["Bir video / kişi dışarıda", "Leave-one-video / subject-out"],
    ["Veri sızıntısı", "Data leakage"],
    ["Aşırı uyum", "Overfitting"],
    ["Canlılık testi", "Liveness detection"],
    ["Karşılaştırma tabanı", "Baseline"],
]
table(s, MX, 1.7, [2.8, 3.1], terms, size=15, row_h=0.5, align=["l", "l"], bold_cols=(0,))
table(s, 6.83, 1.7, [2.8, 3.1], terms2, size=15, row_h=0.5, align=["l", "l"], bold_cols=(0,))

s = d.content("EK · Proje yapısı", "Proje yapısı: her modül tek iş", "", "Modüller ve görevleri.")
rows = [
    ["Dosya", "Görev"],
    ["src/blink/ear.py", "EAR formülü"],
    ["src/blink/landmarks.py", "MediaPipe FaceLandmarker (VIDEO modu)"],
    ["src/blink/calibration.py", "Kişiye özel eşik (kırpılmış ortalama)"],
    ["src/blink/detector.py", "Durum makinesi + kırpma/dk"],
    ["src/blink/expression.py", "İfade filtresi (gülümseme / aşağı bakma)"],
    ["src/blink/baseline_haar.py", "Haar karşılaştırma yöntemi"],
    ["src/blink/metrics.py", "Toleranslı eşleştirme, P/R/F1, IoU protokolü"],
    ["src/blink/pipeline.py", "Canlı + video için ortak işlem hattı"],
    ["app.py", "Streamlit arayüzü (2 sekme)"],
    ["scripts/evaluate.py", "Izgara arama, LOVO, LOSO, makale kıyası"],
]
table(s, MX, 1.7, [4.3, 7.8], rows, size=15, row_h=0.46, align=["l", "l"], bold_cols=(0,))

s = d.content("EK · EAR türetimi", "EAR neden ölçekten ve dönmeden bağımsız?", "", "Ölçek ve dönme değişmezliği.")
bullets(
    s,
    MX,
    1.75,
    7.4,
    4.9,
    [
        ("Ölçek: ", "tüm noktalar s katına çıkarsa her uzaklık s ile çarpılır; pay ve payda s ile sadeleşir."),
        ("Dönme/öteleme: ", "Öklid uzaklığı katı dönüşümde değişmez; EAR da değişmez."),
        ("Paydadaki 2: ", "iki dikey ölçümün ortalaması tek yatay ölçümle oranlanır."),
        ("Sınır: ", "kafa yana dönünce (perspektif) yatay uzaklık kısalır, EAR değişir."),
    ],
    18,
    gap=14,
)
rect(s, 8.3, 1.75, 4.43, 3.0, fill=PINK_BG, rounded=True)
text(
    s,
    8.5,
    1.95,
    4.0,
    2.6,
    [
        "EAR(s·p) =",
        "(s‖p2−p6‖ + s‖p3−p5‖) / (2s‖p1−p4‖)",
        "= EAR(p)",
    ],
    17,
    DARK,
    line_spacing=1.4,
)

s = d.content(
    "EK · Tüm sonuçlar", "Tüm en iyi ayarlar ve çapraz doğrulama", "", "results/best_settings.csv ve cv_results.csv."
)
rows = [
    ["Politika", "Yöntem", "Ayar", "TP", "FP", "FN", "F1"],
    ["Tüm etiketler", "EAR kalibre", "0,55 / N=1", "375", "32", "33", "0,920"],
    ["Tüm etiketler", "EAR sabit", "0,16 / N=2", "378", "33", "30", "0,923"],
    ["Tüm etiketler", "Haar", "N=3", "220", "730", "188", "0,324"],
    ["Yalnız tam kırpma", "EAR kalibre", "0,55 / N=1", "374", "32", "14", "0,942"],
    ["Yalnız tam kırpma", "EAR sabit", "0,14 / N=1", "373", "30", "15", "0,943"],
    ["Yalnız tam kırpma", "Haar", "N=3", "208", "730", "180", "0,314"],
]
table(s, MX, 1.7, [2.6, 2.0, 1.7, 0.9, 0.9, 0.9, 1.1], rows, size=14, row_h=0.42)
rows = [
    ["Çapraz doğrulama", "TP", "FP", "FN", "F1", "En kötü kat"],
    ["LOVO · EAR kalibre", "377", "52", "31", "0,901", "0,722"],
    ["LOSO · EAR kalibre", "369", "50", "39", "0,892", "0,795"],
    ["LOVO · EAR sabit", "378", "37", "30", "0,919", "0,815"],
    ["LOSO · EAR sabit", "357", "33", "51", "0,895", "0,720"],
]
table(s, MX, 4.85, [3.3, 0.9, 0.9, 0.9, 1.1, 1.6], rows, size=14, row_h=0.38)
text(s, 9.6, 4.9, 3.1, 1.8, "Yalnız tam kırpma LOSO: kalibre 0,913, sabit 0,914, Haar 0,283.", 13, MID)

s = d.content(
    "EK · Kişi bazında", "LOSO katları ve kişi bazında F1", "", "results/cv_folds.csv, subject_robustness.csv."
)
rows = [
    ["Kişi (videolar)", "LOSO kat F1 (seçilen ayar)", "Varsayılan (0,70, N=2) F1"],
    ["K1 (eb8_01, 02)", "0,868 (0,65 / N=1)", "0,881"],
    ["K2 (eb8_03, 04)", "0,795 (0,55 / N=2)", "0,884"],
    ["K3 (eb8_08, 09)", "0,959 (0,55 / N=1)", "0,946"],
    ["K4 (eb8_10, 11)", "0,949 (0,55 / N=1)", "0,922"],
]
table(s, MX, 1.7, [3.2, 4.0, 3.6], rows, size=16, row_h=0.55)
text(
    s,
    MX,
    4.7,
    12,
    1.5,
    "Video başına FP/FN (varsayılan): 01 22/2 · 02 7/2 · 03 5/11 · 04 0/5 · 08 6/0 · 09 1/1 · 10 11/1 · 11 6/1",
    15,
    MID,
)

s = d.content("EK · Kalibrasyon süresi", "Kalibrasyon süresi: 3 s neden yeterli?", "", "results/calib_sensitivity.csv.")
rows = [
    ["Süre", "Varsayılan F1", "LOVO F1", "LOSO F1", "LOSO en kötü kişi"],
    ["3 s", "0,905", "0,901", "0,892", "0,795"],
    ["5 s", "0,907", "0,889", "0,893", "0,828"],
    ["10 s", "0,916", "0,904", "0,888", "0,790"],
]
table(s, MX, 1.7, [1.6, 2.2, 2.0, 2.0, 2.6], rows, size=17, row_h=0.55, highlight=(1,))
bullets(
    s,
    MX,
    4.2,
    12,
    2.5,
    [
        "10 s tüm veride F1'i artırıyor ama LOSO'da artırmıyor",
        "Uzun kalibrasyon ilk sonucu geciktiriyor",
        "Düzeltme öncesi (süre kamera açılınca başlıyordu): LOSO 0,875",
    ],
    17,
    gap=10,
)

s = d.content("EK · Test", "Test kapsamı: 140 test, %95", "", "pytest + pytest-cov.")
stat(s, MX, 1.75, 3.0, 1.6, "140", "otomatik test (pytest)", 48)
stat(s, MX, 3.55, 3.0, 1.6, "%95", "satır kapsamı (src/blink)", 48)
rows = [
    ["Modül", "Kapsam"],
    ["ear, config, expression, metrics", "%100"],
    ["calibration", "%98"],
    ["detector", "%97"],
    ["baseline_haar", "%96"],
    ["labels", "%95"],
    ["pipeline", "%94"],
    ["landmarks", "%93"],
    ["video", "%87"],
]
table(s, 4.1, 1.75, [4.2, 1.5], rows, size=15, row_h=0.47)
bullets(
    s,
    10.1,
    1.85,
    2.7,
    4.5,
    ["EAR, durum makinesi", "Eşleştirme, P/R/F1", "Uç durumlar", "Arayüz (AppTest)"],
    15,
    gap=10,
)

# =============================================================================
# Kaydet + süre tahmini
# =============================================================================
out = HERE / "sunum.pptx"
d.save(out)
print(f"Kaydedildi: {out.relative_to(ROOT)} ({d.page} sayfa; ana akış {MAIN_LAST})")


def spoken_seconds(note: str, title: str) -> float:
    if title == "Canlı demo":
        return DEMO_S
    spoken = note.split("Soru gelirse:")[0]
    words = len(re.findall(r"\w+", spoken))
    return words / WPM * 60


tot = {H: 0.0, C: 0.0}
for page, title, speaker, note in d.notes:
    if page > MAIN_LAST:
        continue
    sec = spoken_seconds(note, title)
    tot[speaker] = tot.get(speaker, 0.0) + sec
    print(f"{page:>2} {speaker:<6} {sec:5.0f} s  {title}")
for k in (H, C):
    print(f"{k}: {tot[k] / 60:.1f} dk")
print(f"Toplam: {(tot[H] + tot[C]) / 60:.1f} dk")

_ = (CODE_BG, LINE, PINK_LIGHT)  # bazı renkler yalnız _tasarim içinde kullanılıyor
