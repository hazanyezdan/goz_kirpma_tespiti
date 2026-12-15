# ruff: noqa: E501  (slayt metinleri ve kaynakça satırları bölünmeden okunur kalsın)
"""Ders sunumunu üretir: docs/sunum/sunum.pptx (ana sunum) ve docs/sunum/ek_slaytlar.pptx (EK).

Çalıştırma (repo kökünden):
    python docs/sunum/gorseller.py      # yöntem görselleri (img/)
    python docs/sunum/build_sunum.py    # sunum.pptx + ek_slaytlar.pptx
    python docs/sunum/build_html.py     # html/index.html + html/ek.html
    soffice --headless --convert-to pdf --outdir docs/sunum docs/sunum/sunum.pptx docs/sunum/ek_slaytlar.pptx

Ana sunum: 16 slayt (15-20 dk, canlı demo dahil); sayı az, yalnız akılda kalacak olanlar
(2 ondalık). Ayrıntılı tablo ve sayılar ayrı EK dosyasında (soru gelirse açılır).
Bütün sayılar results/ altındaki CSV'lerden ve README'den.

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

H, C = "Hazan", "Çağan"
WPM = 130  # konuşma hızı (kelime/dk)
DEMO_S = 210  # canlı demo için ayrılan süre (s), 3-4 dk
MAIN_N = 16
EK_KICK = "EK – Soru gelirse · "

d = Deck()

# =============================================================================
# 1. KAPAK
# =============================================================================
s = d.plain(
    "Kapak",
    H,
    """Herkese merhaba. Ben Hazan Yezdan Yıldırım, arkadaşım Çağan Oban. Projemiz bir kameradan
ya da videodan göz kırpmalarını otomatik sayan bir sistem. Ben problemi ve yöntemi, Çağan
uygulamayı ve canlı demoyu anlatacak; sonuçları birlikte anlatacağız. Kodun tamamı GitHub'da,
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
text(s, 9.4, 6.2, 3.9, 0.3, "github.com/hazanyezdan/goz_kirpma_tespiti", 12, MID, align=PP_ALIGN.CENTER)

# =============================================================================
# 2. PROBLEM
# =============================================================================
s = d.content(
    "01 Problem",
    "Göz kırpmayı neden otomatik sayalım?",
    H,
    """Göz kırpma istemsiz bir davranış ve kameradan, kişiye hiçbir şey takmadan ölçülebiliyor.
Bu yüzden dört alanda işe yarıyor. Sürücü yorgunluğunda gözün uzun süre kapalı kalması
yorgunluğun işareti; ABD karayolu idaresinin raporunda bu ölçünün uyanıklıkla ilişkisi
gösterilmiş. Hasta takibinde, konuşamayan ağır engelli kişiler kırpmayla bilgisayara komut
verebiliyor; ALS hastaları için de kamerayla kırpma tabanlı iletişim üzerine yeni ön çalışmalar
var. Ekrana bakarken çok daha az kırpıyoruz; bu kuru gözle ilişkili. Son olarak yüz tanımada,
kameraya tutulan bir fotoğraf kırpamayacağı için kırpma canlılık testi olarak kullanılıyor.
Bizim hedefimiz bu alanların hepsinin ortak ilk adımı: kırpmayı güvenilir biçimde saymak;
teşhis koymak kapsam dışı.
Soru gelirse: yorgunluk ölçüsü PERCLOS, gözün en az yüzde 80 kapalı kaldığı süre oranı [1];
ekran başında kırpma hızı ortalama 5 kat düşüyor [3]. ALS kaynağı [16] hakemden geçmemiş bir
arXiv ön çalışması. Kaynakların tamamı EK 10'da.""",
)
cards = [
    ("Sürücü yorgunluğu", "Gözün uzun süre kapalı kalması yorgunluğun işareti", "[1]"),
    ("Hasta takibi ve iletişim", "Konuşamayan hasta kırpmayla iletişim kurabilir", "[2], [16]"),
    ("Ekran ve kuru göz", "Ekrana bakarken çok daha az kırpıyoruz", "[3]"),
    ("Canlılık testi", "Fotoğraf göz kırpamaz: sahte yüz ayırt edilir", "[4]"),
]
cw, gap = 2.93, 0.14
for i, (t, b, src) in enumerate(cards):
    x = MX + i * (cw + gap)
    rect(s, x, 1.7, cw, 3.95, fill=WHITE, border=LINE, rounded=True)
    text(s, x + 0.22, 1.88, 0.8, 0.6, f"{i + 1:02d}", 28, PINK, bold=True)
    text(s, x + 0.22, 2.6, cw - 0.44, 0.8, t, 20, DARK, bold=True, line_spacing=1.0)
    text(s, x + 0.22, 3.5, cw - 0.44, 1.5, b, 18, MID, line_spacing=1.05)
    line(s, x + 0.22, 5.1, x + cw - 0.22, 5.1, LINE)
    text(s, x + 0.22, 5.18, cw - 0.44, 0.35, src, 12, LIGHT)
neden(
    s,
    MX,
    5.9,
    SW - 2 * MX,
    0.92,
    "Kırpma istemsizdir ve kameradan, kişiye bir şey takmadan ölçülür: ucuz ve temassız bir sinyal.",
    16,
    title="Neden göz kırpma?",
)

# =============================================================================
# 3. LİTERATÜR
# =============================================================================
s = d.content(
    "01 Problem · Literatür",
    "Önceki çalışmalar ve bizim yaklaşımımız",
    H,
    """Dört çalışmaya dayandık. Viola ve Jones'un Haar kaskadı klasik yüz ve göz bulucu; biz onu
karşılaştırma tabanı olarak kullandık. Soukupová ve Čech göz en-boy oranını, yani EAR'ı tanımladı;
kırpmayı eşikle ve SVM ile buldular. Eyeblink8 veri setini Drutarovsky ve Fogelton yayınladı; biz
de aynı veriyle ölçtük, böylece sonuçlarımız kıyaslanabilir. MediaPipe ise yüz noktalarını
aldığımız hazır model: 468 yüz noktası ve 10 iris noktası, toplam 478. Bizim yaklaşımımız üç şey
ekliyor: eşiği herkese aynı vermek yerine kişiye göre kısa bir kalibrasyonla buluyoruz, gürültüyü
bir durum makinesiyle atıyoruz ve sistemi hiç görmediği bir kişide test ediyoruz. Bu üçü sunumun
omurgası; her birini sırayla anlatacağız ve sonunda sayılarla göstereceğiz.
Soru gelirse: dlib'in 68 noktası [14] da EAR için kullanılabilirdi. Yayın yılları kaynakçada
(EK 10); makaleyle sayısal karşılaştırma EK 6'da.""",
)
rows = [
    ["Çalışma", "Ne yaptılar?", "Bizden farkı"],
    ["Viola & Jones [6]", "Haar kaskadı ile hızlı yüz/göz bulma", "Bizde yalnız karşılaştırma tabanı"],
    ["Soukupová & Čech [9]", "EAR'ı tanımladı; eşik ve SVM", "Biz eşiği kişiye kalibre ediyoruz"],
    ["Drutarovsky & Fogelton [7]", "Eyeblink8 veri seti", "Aynı veriyle ölçtük"],
    ["Kartynnik vd. [11]", "MediaPipe: 468 nokta (+10 iris = 478)", "Hazır model; üstüne karar katmanı"],
]
table(s, MX, 1.7, [3.4, 4.6, 4.13], rows, size=17, row_h=0.62, align=["l", "l", "l"], bold_cols=(0,))
label(s, MX, 5.05, "Bizim yaklaşımımız")
for i, (t, b) in enumerate(
    (
        ("Kişiye özel eşik", "Kısa kalibrasyon"),
        ("Durum makinesi", "Gürültüyü atar"),
        ("Dürüst ölçüm", "Yeni kişide test (LOSO)"),
    )
):
    x = MX + i * 4.1
    rect(s, x, 5.4, 3.93, 1.35, fill=PINK_BG, border=PINK, rounded=True)
    text(s, x + 0.25, 5.55, 3.5, 0.5, t, 19, DARK, bold=True)
    text(s, x + 0.25, 6.08, 3.5, 0.5, b, 16, MID)

# =============================================================================
# 4. İŞLEM HATTI
# =============================================================================
s = d.content(
    "02 Yöntem · Genel akış",
    "Beş adımlı işlem hattı",
    H,
    """Sistemin tamamı beş adım ve klasik görüntü işleme zincirine birebir oturuyor: edinme,
öznitelik, karar. Birinci adım görüntü edinme: kameradan ya da videodan bir kare. İkinci adım yüz
ve yüz noktaları: burası işin öğrenmeli kısmı, hazır bir sinir ağı her karede 478 nokta veriyor.
Üçüncü adım öznitelik çıkarımı: göz noktaları arasındaki Öklid uzaklıklarından tek bir sayı, EAR,
hesaplıyoruz. Dördüncü adım karar: kişiye özel eşik ve durum makinesi gözün kapanıp açıldığına
karar veriyor. Son adım çıktı: sayaç, dakikadaki kırpma ve uzun kapanmada uyarı. Her adım veriyi
sadeleştiriyor: bir kareden 478 noktaya, oradan tek bir sayıya, oradan da açık-kapalı kararına.
Bütün bu hat geliştirme bilgisayarımızda gerçek zamanlı çalışıyor.
Soru gelirse: kare başına ortalama yaklaşık 16 milisaniye.""",
)
steps = [
    ("1", "Görüntü edinme", "Kamera / video karesi", "kare", None),
    ("2", "Yüz + noktalar", "MediaPipe yüz ağı", "478 nokta", "ÖĞRENMELİ"),
    ("3", "Öznitelik: EAR", "Öklid uzaklığı oranı", "tek sayı", "KLASİK"),
    ("4", "Karar", "Kişisel eşik + durum makinesi", "açık / kapalı", "KLASİK"),
    ("5", "Çıktı", "Sayaç, kırpma/dk, uyarı", "kırpma sayısı", None),
]
bw, bg = 2.15, 0.33
for i, (n, t, b, wk, badge) in enumerate(steps):
    x = MX + i * (bw + bg)
    y = 2.05
    strong = badge == "KLASİK"
    rect(s, x, y, bw, 2.55, fill=PINK_BG if strong else WHITE, border=PINK if strong else LINE, rounded=True)
    text(s, x + 0.2, y + 0.15, 0.8, 0.6, n, 30, PINK, bold=True)
    text(s, x + 0.2, y + 0.85, bw - 0.35, 0.75, t, 18, DARK, bold=True, line_spacing=1.0)
    text(s, x + 0.2, y + 1.6, bw - 0.35, 0.85, b, 16, MID, line_spacing=1.0)
    text(s, x, y + 2.7, bw, 0.35, wk, 15, MID, bold=True, align=PP_ALIGN.CENTER)
    if badge:
        rect(s, x + 0.35, y - 0.2, bw - 0.7, 0.38, fill=PINK if strong else DARK, rounded=True, radius=0.5)
        text(
            s,
            x + 0.35,
            y - 0.2,
            bw - 0.7,
            0.38,
            badge,
            12,
            WHITE,
            bold=True,
            align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE,
            spacing=100,
        )
    if i < 4:
        arrow(s, x + bw + 0.02, y + 1.27, x + bw + bg - 0.02, y + 1.27, PINK, 3)
text(s, MX, 5.15, 12, 0.35, "Her adım veriyi sadeleştirir: kare → noktalar → tek sayı → açık / kapalı", 16, MID)
neden(
    s,
    MX,
    5.65,
    SW - 2 * MX,
    1.15,
    "Zor işi (yüzü bulmayı) öğrenmeli modele bırakıp kararı açıklanabilir klasik adımlarla veriyoruz.",
    17,
    title="Neden bu yapı?",
)

# =============================================================================
# 5. EAR
# =============================================================================
s = d.content(
    "02 Yöntem · Öznitelik",
    "478 noktadan 6'sı, 6 noktadan tek sayı: EAR",
    H,
    """MediaPipe Face Landmarker bir evrişimli sinir ağı; her karede 468 yüz ve 10 iris noktası,
toplam 478 nokta veriyor. Biz her göz için 6 nokta seçiyoruz: iki köşe, üst kapaktan iki, alt
kapaktan iki. Bu altı noktadan EAR'ı hesaplıyoruz: iki dikey uzaklığın toplamı bölü yatay
uzaklığın iki katı; uzaklıklar Öklid uzaklığı. Göz açıkken EAR büyük, yaklaşık üçte bir; göz
kapandıkça dikey uzaklıklar kısalıyor ve EAR sıfıra yaklaşıyor. Gerçek bir Eyeblink8 karesinde
seçtiğimiz noktalar böyle görünüyor; elle işaretlediğimiz göz köşeleriyle karşılaştırdık, noktalar
birkaç piksel içinde doğru. Kişi kameraya yaklaşınca bütün uzaklıklar aynı oranda büyüyor, oran
değişmiyor; yani EAR ölçekten bağımsız ve eğitim gerektirmiyor. Kısacası öğrenmeli model
noktaları veriyor, kırpma kararı için gereken tek sayıyı biz hesaplıyoruz.
Soru gelirse: ortalama fark 1,78 piksel, göz yaklaşık 26 piksel geniş; açık göz EAR'ı yaklaşık
0,33, kapalı 0,05; elle hesap ve ölçek türetimi EK 1'de. Neden dlib değil? dlib Windows'ta
derleme istiyor ve göz başına yine 6 nokta veriyor; MediaPipe tek paket ve ifade skorlarını da
veriyor.""",
)
rect(s, MX, 1.65, 7.3, 1.05, fill=PINK_BG, rounded=True)
text(
    s,
    MX,
    1.65,
    7.3,
    1.05,
    [[("EAR = ", {"bold": True}), ("( ‖p2 − p6‖ + ‖p3 − p5‖ ) / ( 2 · ‖p1 − p4‖ )", {})]],
    23,
    DARK,
    align=PP_ALIGN.CENTER,
    anchor=MSO_ANCHOR.MIDDLE,
)
image(s, IMG / "goz_semasi.png", MX, 2.85, 7.3, 2.35)
text(s, MX, 5.32, 7.3, 0.3, "Yeşil: dikey uzaklıklar · pembe: yatay uzaklık · ‖·‖ = Öklid uzaklığı", 14, MID)
image(s, ROOT / "results" / "index_check" / "eye_indices.png", 8.2, 1.65, 4.53, 2.05, border=True)
text(s, 8.2, 3.75, 4.53, 0.3, "Seçilen 6 nokta, Eyeblink8 karesi", 12, LIGHT)
stat(s, 8.2, 4.15, 2.2, 1.45, "478", "yüz noktası", 32, 14)
stat(s, 10.53, 4.15, 2.2, 1.45, "6", "nokta / göz", 32, 14)
neden(
    s,
    MX,
    5.85,
    SW - 2 * MX,
    0.95,
    "EAR bir oran: kameraya uzaklık değişince tüm uzaklıklar aynı oranda değişir, EAR değişmez.",
    16,
    title="Neden EAR?",
)

# =============================================================================
# 6. KALİBRASYON + DURUM MAKİNESİ
# =============================================================================
s = d.content(
    "02 Yöntem · Karar",
    "Kişiye özel eşik ve durum makinesi",
    H,
    """Gözü kapalı saymak için bir eşik gerekiyor, ama açık göz EAR'ı kişiden kişiye değişiyor. Bu
yüzden eşiği kişiye göre buluyoruz; bu, uyarlanır eşiklemenin zamandaki karşılığı. Yüz göründükten
sonra üç saniye EAR topluyoruz, en düşük yüzde yirmiyi atıyoruz, kalanın ortalamasının yüzde
yetmişi eşik oluyor. Soldaki grafik gerçek bir videonun ilk saniyeleri: yeşil çizgi açık göz
değeri, kesikli çizgi eşik. Eşiğin altına inmek tek başına kırpma değil; bir karelik gürültü de
olabilir. Durum makinesi EAR en az N ardışık kare eşiğin altında kalırsa gözü kapalı sayıyor, göz
açılınca bir kırpma sayıyor. Bu, morfolojik açmanın tek boyutlu hâli: N'den kısa parçalar
siliniyor. Biz N'i iki kare seçtik; gerçek kırpmalar bundan çok daha uzun sürüyor.
Soru gelirse: açık göz EAR'ı bizim veride 0,22 ile 0,31 arası; grafikteki örnekte açık göz 0,218,
eşik 0,153 (EK 2). Etiketlerde ortanca kırpma 8 kare, en kısası 4 kare. Otsu neden değil? Üç
saniyede karelerin çoğu açık göz, histogram iki tepeli değil. 0,70 oranının gerekçesi EK 3'te.""",
)
image(s, IMG / "kalibrasyon.png", MX, 1.6, 6.0, 2.53)
image(s, IMG / "durum_makinesi.png", 6.83, 1.6, 5.9, 2.53)
label(s, MX, 4.25, "Kalibrasyon = uyarlanır eşik")
bullets(
    s,
    MX,
    4.6,
    6.0,
    1.4,
    ["Yüz görülünce 3 s açık göz EAR'ı", "En düşük %20 atılır (kırpılmış ortalama)", "Eşik = 0,70 × açık göz"],
    16,
    gap=5,
)
label(s, 6.83, 4.25, "N ardışık kare = 1-B morfolojik açma", w=5.9)
image(s, IMG / "morfolojik_acma.png", 6.83, 4.55, 5.9, 1.45)
neden(
    s,
    MX,
    6.1,
    SW - 2 * MX,
    0.78,
    "Herkesin açık göz değeri farklı; tek bir sabit eşik herkese uymuyor.",
    15,
    title="Neden kalibrasyon?",
)

# =============================================================================
# 7. KLASİK + ÖĞRENMELİ, HAAR
# =============================================================================
s = d.content(
    "02 Yöntem · Karşılaştırma",
    "Klasik ve öğrenmeli birlikte; Haar neden zayıf?",
    H,
    """Yöntemimiz klasik ve öğrenmeli parçaları birleştiriyor. Öğrenmeli kısım MediaPipe: farklı yüz,
ışık ve pozda noktaları bulmak gibi zor işi o yapıyor. Klasik kısım EAR, eşik ve durum makinesi:
eğitim verisi istemiyor ve her kararı açıklayabiliyoruz. Bunun ne kattığını görmek için tamamen
klasik bir tabanla karşılaştırdık: OpenCV'nin Haar göz kaskadı. Haar açık gözle eğitildiği için
kapalı gözü bulamıyor; biz de 'göz bulunamadı' durumunu kapalı saydık ve aynı durum makinesine
verdik. Sonuç: Haar en iyi ayarında bile F1 0,32, bizim yöntem 0,90; grafikte görüldüğü gibi fark
dört kişinin her birinde açık. Göz kutusu sadece kırpmada değil, bakış ya da ışık değişince de
kayboluyor; bu yüzden çok yanlış alarm veriyor. Şimdi bunun nasıl koda döküldüğünü Çağan anlatacak.
Soru gelirse: kişi başına değerler ve ayarlar EK 4'te (EAR 0,70 / N=2: F1 0,905; Haar en iyi N=3:
0,324; Haar N=1'de 2428 yanlış alarm). Uçtan uca ağ için 4 kişi ve 408 kırpma az; ağ kişileri
ezberler, test için de veri kalmaz.""",
)
card(
    s,
    MX,
    1.7,
    4.4,
    1.75,
    top_label="Öğrenmeli",
    title="MediaPipe",
    body="Yüz noktaları: farklı yüz, ışık, poz",
    body_size=16,
)
card(
    s,
    MX,
    3.6,
    4.4,
    1.75,
    top_label="Klasik",
    title="EAR + eşik + durum makinesi",
    body="Eğitim istemez, her karar açıklanabilir",
    body_size=16,
    title_size=18,
)
image(s, IMG / "ear_haar_kisi.png", 5.25, 1.6, 7.48, 3.0)
text(s, 5.25, 4.62, 7.48, 0.3, "Kişi başına F1: EAR (bizim) ve klasik Haar", 13, LIGHT)
stat(s, 5.25, 5.0, 3.65, 1.25, "0,90", "EAR (bizim) · F1", 40, 15, border=PINK)
stat(s, 9.08, 5.0, 3.65, 1.25, "0,32", "Klasik Haar · F1", 40, 15)
neden(s, MX, 5.5, 4.4, 1.3, "Veri küçük: uçtan uca bir ağı eğitmeye yetmez.", 15, title="Neden uçtan uca DL değil?")
text(
    s,
    5.25,
    6.4,
    7.48,
    0.5,
    "Haar kapalı gözü bulamıyor; “göz yok = kapalı” kuralı bakışta ve ışıkta da tetikleniyor.",
    13,
    MID,
)

# =============================================================================
# 8. KÜTÜPHANELER + PROJE YAPISI
# =============================================================================
s = d.content(
    "03 Uygulama · Araçlar",
    "Kütüphaneler ve proje yapısı",
    C,
    """Teşekkürler Hazan. Uygulamada kullandığımız kütüphaneler solda. OpenCV video okuma, çizim ve
Haar tabanı için; MediaPipe yüz noktaları için; NumPy uzaklık hesapları için. Arayüz Streamlit
ile yazıldı, tarayıcı kamerasını Python'a streamlit-webrtc getiriyor. Testler pytest ile; 140
test var. Sağda proje yapısı: her modül tek bir iş yapıyor. EAR, kalibrasyon ve durum makinesi
ayrı dosyalarda; canlı kamera ve video analizi aynı işlem hattını kullanıyor. Yani ölçtüğümüz
kodla arayüzde çalışan kod birebir aynı. Sonuç tablolarını ve grafikleri pandas ve matplotlib ile
ürettik; kod stilini ruff ile denetledik. Neden Streamlit seçtik: arayüz için ayrı HTML ve
JavaScript yazmak yerine algılama koduyla aynı dilde kaldık, böylece zamanımızı görüntü işleme
kısmına ayırabildik.
Soru gelirse: test kapsamı yüzde 95, ayrıntı EK 8'de.""",
)
rows = [
    ["Kütüphane", "Ne için?"],
    ["OpenCV", "Video okuma, çizim, Haar"],
    ["MediaPipe", "Yüz noktaları, ifade skorları"],
    ["NumPy", "EAR, Öklid uzaklığı"],
    ["Streamlit", "Web arayüzü (saf Python)"],
    ["streamlit-webrtc", "Tarayıcı kamerası → Python"],
    ["pandas, matplotlib", "Sonuç tabloları, grafikler"],
    ["pytest, ruff", "140 test, kod stili"],
]
table(s, MX, 1.7, [2.6, 3.65], rows, size=16, row_h=0.5, align=["l", "l"], bold_cols=(0,))
TREE = [
    ("src/blink/", ""),
    ("  ear.py", "EAR formülü"),
    ("  landmarks.py", "MediaPipe noktaları"),
    ("  calibration.py", "kişiye özel eşik"),
    ("  detector.py", "durum makinesi"),
    ("  expression.py", "ifade filtresi"),
    ("  baseline_haar.py", "Haar tabanı"),
    ("  metrics.py", "eşleştirme, P/R/F1"),
    ("  pipeline.py", "canlı + video ortak"),
    ("app.py", "Streamlit arayüzü"),
    ("scripts/evaluate.py", "ızgara, LOVO, LOSO"),
]
rect(s, 7.2, 1.7, 5.53, 4.25, fill=CODE_BG, rounded=True)
for i, (f, desc) in enumerate(TREE):
    y = 1.85 + i * 0.37
    text(s, 7.4, y, 2.6, 0.35, f, 14, DARK, bold=not f.startswith(" "), font="Consolas")
    text(s, 9.95, y, 2.75, 0.35, desc, 14, MID)
neden(
    s,
    MX,
    6.05,
    SW - 2 * MX,
    0.78,
    "Streamlit ile arayüzü algılama koduyla aynı dilde yazdık; zamanı görüntü işlemeye ayırdık.",
    15,
    title="Neden Streamlit?",
)

# =============================================================================
# 9. KRİTİK KOD
# =============================================================================
EAR_SRC = """def eye_aspect_ratio(eye):
    p1, p2, p3, p4, p5, p6 = eye
    vertical = norm(p2 - p6) + norm(p3 - p5)
    horizontal = norm(p1 - p4)
    if horizontal < _EPS:
        return float("nan")
    return float(vertical / (2.0 * horizontal))"""

SM_SRC = """if ear < self.threshold:              # göz kapalı
    self._closed_count += 1
    if self._closed_count >= self.consec_frames:
        self.state = EyeState.CLOSED
    return None
if self.state == EyeState.CLOSED:     # yeniden açıldı
    self.blink_count += 1             # +1 kırpma
self._reset_to_open()                 # kısa düşüş: gürültü"""

s = d.content(
    "03 Uygulama · Kritik kod",
    "Formül ve durum makinesi koda birebir",
    C,
    """Kodun en kritik iki parçası. Üstte EAR fonksiyonu: altı noktayı açıyoruz, iki dikey ve bir
yatay uzaklığı NumPy'ın norm fonksiyonuyla alıp formüldeki oranı döndürüyoruz. Yatay uzaklık
sıfıra çok yakınsa sıfıra bölmek yerine NaN dönüyoruz; sıfır dönseydik o kare kapalı göz
sayılırdı. Altta durum makinesinin her karede çalışan kısmı: EAR eşiğin altındaysa kapalı kare
sayacını artırıyoruz, N'e ulaşınca durum kapalı oluyor. Göz tekrar açıldığında kapalı
durumdaysak bir kırpma sayıyoruz; sadece kapanıyor durumundaysak bu bir gürültü düşüşüydü,
sayılmıyor. Kodda gösteremediğimiz bir ayrıntı daha var: yüz bulunamazsa durumu değiştirmiyoruz,
çünkü yüzün görünmemesi gözün kapalı olduğunu göstermez. Yüz kısa bir süreden uzun kaybolursa da
yarım kalan kırpmayı iptal ediyoruz; yoksa kişi kadrajdan çıkıp dönünce sahte bir kırpma oluşurdu.
Soru gelirse: yüz kaybı sınırı yarım saniye.""",
)
end = code(s, MX, 1.5, 8.6, EAR_SRC, highlight=(3, 4, 7), size=15, title="src/blink/ear.py (norm = np.linalg.norm)")
code(
    s, MX, end + 0.12, 8.6, SM_SRC, highlight=(3, 4, 7), size=15, title="src/blink/detector.py · update() (kısaltılmış)"
)
label(s, 9.45, 1.6, "Ne yapıyor?", w=3.3)
for i, (t, b) in enumerate(
    (
        ("İki dikey, bir yatay uzaklık", "Formülün aynısı"),
        ("Bozuk geometri → NaN", "Sıfır dönse “kapalı” sayılırdı"),
        ("N kare eşik altı → KAPALI", "Daha kısası gürültü"),
        ("KAPALI'dan açılma → +1", "Her kırpma bir kez sayılır"),
    )
):
    card(s, 9.45, 1.95 + i * 1.22, 3.28, 1.1, title=t, body=b, body_size=14, title_size=15)

# =============================================================================
# 10. ARAYÜZ
# =============================================================================
s = d.content(
    "03 Uygulama · Arayüz",
    "İki sekme: canlı kamera ve video analizi",
    C,
    """Arayüzde iki sekme var. Solda canlı kamera: görüntünün üstünde göz noktaları, yanda kırpma
sayısı, dakikadaki kırpma ve son kırpmanın süresi. İlk üç saniye kalibrasyon; ekranda geri sayım
çıkıyor. Yüz yoksa ya da ortam çok karanlıksa ekranda yazıyor. Sağda video analizi: bir video
yüklüyorsunuz, etiket dosyası varsa sistem doğru, yanlış ve kaçırılan kırpmaları sayıp başarıyı
hesaplıyor; işlenmiş videoyu da indirebiliyorsunuz. Kenar çubuğundan eşik oranını, N'yi ve uzun
kapanma süresini değiştirebiliyorsunuz; ayar değişince sayaç sıfırlanmıyor. Göz uzun süre kapalı
kalırsa ekran kırmızı çerçeveyle uyarıyor. Şimdi bunları canlı göstereceğim.
Soru gelirse: ekrandaki örnek eb8_09 videosu: 44 kırpma, eşik 0,153, F1 0,976 (EK 4). Uzun
kapanma sınırı 0,4 saniye.""",
)
image(s, IMG / "arayuz_canli.png", MX, 1.65, 7.1, 4.0, border=True)
text(s, MX, 5.75, 7.1, 0.35, "1 · Canlı kamera: göz noktaları, sayaç, kırpma/dk", 16, DARK, bold=True)
text(s, MX, 6.15, 7.1, 0.6, "Ayar değişince sayaç korunur; ilk 3 s kalibrasyon", 14, MID)
image(s, IMG / "arayuz_video.png", 7.95, 1.65, 4.78, 1.84, border=True)
text(s, 7.95, 3.6, 4.78, 0.35, "2 · Video analizi", 16, DARK, bold=True)
text(s, 7.95, 4.0, 4.78, 0.6, "Etiket varsa başarı hesaplanır", 14, MID)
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

# =============================================================================
# 11. CANLI DEMO
# =============================================================================
s = d.content(
    "03 Uygulama · Demo",
    "Canlı demo",
    C,
    """[Demo için 3-4 dakika] Adımlar:
1) Canlı Kamera sekmesi, Başlat. Üç saniye kameraya normal bak: 'Kameraya bakın' yazısı;
bitince eşik yan panelde görünür. 'Kalibrasyon yüz görülünce başlıyor' de.
2) Birkaç kez normal kırp: her kırpmada çerçeve parlar, sayaç artar.
3) Geniş gülümse, gözler kısılsın: büyük ihtimalle yanlış bir kırpma sayılır. 'Yanlış alarmların
en büyük nedeni buydu' de.
4) Kenar çubuğunda ifade filtresini aç, yine gülümse: 'Gülümseme' etiketiyle bastırılır.
5) Gözünü bir saniye kapalı tut: 'UYANIK KALIN!' uyarısı.
6) Kenar çubuğunda N'yi değiştir: sayaç sıfırlanmaz.
7) Kamera çalışmazsa yedek: Video Analizi sekmesi, eb8_09 videosu ve etiketi.
Demodan sonra: 'Ne kadar iyi çalıştığını Hazan sayılarla anlatacak.'
Soru gelirse: yedek videonun sonucu 44 kırpma, F1 0,976 (EK 4).""",
)
rect(s, MX, 1.7, 6.0, 4.95, fill=PINK, rounded=True)
text(s, MX + 0.4, 2.0, 5.3, 0.5, "CANLI DEMO", 16, WHITE, bold=True, spacing=300)
text(s, MX + 0.4, 2.55, 5.3, 2.2, "Kamera açılıyor…", 44, WHITE, bold=True)
text(
    s, MX + 0.4, 4.6, 5.3, 1.8, "Kamera çalışmazsa: Video Analizi sekmesi, eb8_09 videosu", 17, WHITE, line_spacing=1.1
)
label(s, 7.0, 1.7, "Göstereceklerimiz")
demo = [
    "Kalibrasyon: eşik bulunur",
    "Normal kırpma sayılır",
    "Gülümseme: yanlış alarm",
    "İfade filtresi bunu düzeltir",
    "Göz uzun kapalı: “UYANIK KALIN!”",
    "N değişir, sayaç korunur",
]
for i, t in enumerate(demo):
    y = 2.15 + i * 0.75
    text(s, 7.0, y, 0.6, 0.6, f"{i + 1}", 22, PINK, bold=True)
    text(s, 7.55, y + 0.05, 5.2, 0.6, t, 19, DARK)
    if i < len(demo) - 1:
        line(s, 7.0, y + 0.66, 12.73, y + 0.66, LINE)

# =============================================================================
# 12. VERİ SETİ VE DEĞERLENDİRME
# =============================================================================
s = d.content(
    "04 Değerlendirme · Yöntem",
    "Eyeblink8 ve dürüst ölçüm",
    H,
    """Teşekkürler Çağan. Sistemi Eyeblink8 veri setiyle ölçtük: 4 kişi, 8 video, 408 etiketli kırpma.
Herkese açık, her kare etiketli ve Soukupová da aynı veriyi kullanmış. Bir tespit, bir etiketle
kısa bir tolerans içinde çakışıyorsa doğru sayılıyor; etiketsiz tespit yanlış alarm, tespitsiz
etiket kaçırma. Neden accuracy kullanmıyoruz? Karelerin yüzde 95'i zaten açık göz; hiç kırpma yok
diyen bir sistem bile yüzde 95 doğru görünürdü. Bu yüzden kesinlik, duyarlılık ve F1 kullanıyoruz.
Bir de ayarları seçtiğimiz veriyle test etmiyoruz: LOSO'da bir kişinin videolarını tümden dışarıda
bırakıp ayarı kalan kişilerde seçiyoruz. Böylece sonuç, sistemi hiç görmemiş yeni bir kullanıcıyı
temsil ediyor.
Soru gelirse: tolerans ±0,2 saniye (6 kare); veri yaklaşık 40 dakika, 71 356 kare; kırpma kareleri
%5,2, yani 'hep açık' %94,8 doğru (EK 4). LOVO, yani video dışarıda bırakma, sızıntılı; EK 5.""",
)
for i, (n, cap) in enumerate((("8", "video"), ("4", "kişi"), ("408", "etiketli kırpma"))):
    stat(s, MX + i * 2.72, 1.7, 2.58, 1.3, n, cap, 34, 15)
image(s, IMG / "eslestirme.png", MX, 3.15, 8.05, 2.3)
text(s, MX, 5.48, 8.05, 0.3, "Tespit ile etiket kısa bir tolerans içinde birebir eşleşir (temsilî)", 13, LIGHT)
card(s, 8.95, 1.7, 3.78, 2.0, top_label="Ölçütler")
text(
    s,
    9.17,
    2.1,
    3.4,
    1.5,
    [
        [("P", {"bold": True, "color": PINK}), (" = TP / (TP + FP)", {})],
        [("R", {"bold": True, "color": PINK}), (" = TP / (TP + FN)", {})],
        [("F1", {"bold": True, "color": PINK}), (" = 2PR / (P + R)", {})],
    ],
    17,
    DARK,
    line_spacing=1.2,
)
card(
    s,
    8.95,
    3.85,
    3.78,
    1.95,
    top_label="LOSO",
    body="Ayar diğer kişilerde seçilir; test kişisi hiç görülmez.",
    body_size=16,
)
neden(
    s,
    MX,
    5.95,
    SW - 2 * MX,
    0.88,
    "Karelerin %95'i zaten açık göz; “hep açık” diyen sistem bile %95 doğru görünürdü.",
    15,
    title="Neden accuracy değil?",
)

# =============================================================================
# 13. SONUÇLAR
# =============================================================================
s = d.content(
    "04 Değerlendirme · Sonuçlar",
    "Kırpmaların çoğu bulunuyor; yeni kişide de",
    H,
    """Üç sayı akılda kalsın. Varsayılan ayarımız tüm veride kırpmaların yüzde 94'ünü buluyor. Asıl
dürüst sayı ortadaki: sistemi hiç görmediği bir kişide test ettiğimizde F1 0,89. Klasik Haar ise en
iyi ayarında bile 0,32'de kalıyor. Eşik oranını, en kötü kişide de iyi çalışsın diye seçtik.
Makaleyle de karşılaştırdık: Soukupová'nın eşik yöntemini geçiyoruz, SVM yöntemini geçmiyoruz;
koşullar da birebir aynı değil, bu yüzden makaleyi geçtik demiyoruz. Bütün tablolar EK'te.
Hataların nereden geldiğini Çağan anlatacak.
Soru gelirse: tüm veride 408 kırpmanın 385'i bulundu, 58 yanlış alarm, 23 kaçırma, F1 0,905;
LOSO 369 / 50 / 39, F1 0,892 (EK 4). Neden 0,70: en kötü kişi 0,881, oran 0,55'te 0,795 (EK 3).
Literatür: Soukupová eşik 0,779, SVM 0,952, bizim eşik 0,906 (EK 6). Tüm veride en iyi ayar 0,55
ve N=1, F1 0,920, ama test verisinde seçildiği için iyimser.""",
)
stat(s, MX, 1.75, 3.9, 2.2, "%94", "kırpma bulundu (tüm veri)", 60, 17)
stat(s, MX + 4.12, 1.75, 3.9, 2.2, "0,89", "F1 · hiç görülmemiş kişide (LOSO)", 60, 17, border=PINK)
stat(s, MX + 8.24, 1.75, 3.89, 2.2, "0,32", "F1 · klasik Haar", 60, 17)
neden(
    s,
    MX,
    4.35,
    SW - 2 * MX,
    1.1,
    "Ayar test kişisinde seçilmedi: sonuç, sistemi hiç görmemiş yeni bir kullanıcıyı temsil ediyor.",
    17,
    title="Neden asıl sayı LOSO?",
)
text(s, MX, 5.85, 12, 0.5, "Literatürle karşılaştırma ve tüm tablolar EK'te.", 18, MID)

# =============================================================================
# 14. HATA ANALİZİ
# =============================================================================
s = d.content(
    "04 Değerlendirme · Hata analizi",
    "Yanlış alarmların %88'i gülümseme ve aşağı bakma",
    C,
    """Yanlış alarmların nedenine tek tek baktık. Yüzde 88'i iki ifadeden geliyor: gülümsemede
yanaklar alt kapağı itiyor, göz kısılıyor; aşağı bakınca üst kapak iniyor. Örnek karelere
bakarsanız göz gerçekten kapanmış gibi görünüyor. MediaPipe bu iki ifadeyi zaten skor olarak
veriyor, biz de bir ifade filtresi yazdık ve eşiklerini dürüst olsun diye yeni kişide test ettik.
Filtre yanlış alarmları belirgin azaltıyor. Ama bir kişide gerçek kırpmaları da kaçırmaya başladı;
bu yüzden filtre isteğe bağlı, varsayılan olarak kapalı. Demoda açıp kapattığımız ayar buydu.
Kaçırmaların çoğu ise gözün tam kapanmadığı yarım kırpmalar.
Soru gelirse: 58 yanlış alarmın 27'si gülümseme, 24'ü aşağı bakma. Filtrenin LOSO deneyinde
(dedektör sabit) F1 0,905'ten 0,929'a, yanlış alarm 58'den 20'ye; kaçırma 23'ten 37'ye, K2'de F1
0,884'ten 0,817'ye (EK 7). 23 kaçırmanın 16'sında EAR eşiğe inmedi. Burada 0,892 neden yok? O,
dedektör ayarlarını da LOSO ile seçtiğimiz ayrı deney.""",
)
image(s, IMG / "fp_gulumseme.png", MX, 1.6, 4.55, 3.24, border=True)
image(s, IMG / "fp_asagi_bakma.png", MX + 4.7, 1.6, 4.55, 3.24, border=True)
text(s, MX, 4.92, 4.55, 0.35, "Gülümseme", 17, DARK, bold=True, align=PP_ALIGN.CENTER)
text(s, MX + 4.7, 4.92, 4.55, 0.35, "Aşağı bakma", 17, DARK, bold=True, align=PP_ALIGN.CENTER)
card(
    s,
    9.95,
    1.6,
    2.78,
    3.65,
    top_label="İfade filtresi",
    body="Yanlış alarmları belirgin azaltıyor, ama bir kişide kırpma kaçırdığı için varsayılan kapalı.",
    body_size=17,
)
neden(
    s,
    MX,
    5.5,
    SW - 2 * MX,
    1.0,
    "MediaPipe bu ifadeleri zaten ölçüyor; filtre için ek bir model gerekmiyor.",
    17,
    title="Neden ifade filtresi?",
)

# =============================================================================
# 15. KISITLAR + AKILDA KALSIN
# =============================================================================
s = d.content(
    "Kapanış",
    "Kısıtlar, gelecek çalışmalar ve akılda kalanlar",
    C,
    """Kısıtlarımızı açıkça söyleyelim. Veri küçük: az kişi, gözlüklü örnek çok az. Karanlıkta yüz
bulunamayabiliyor; histogram eşitleme, örneğin CLAHE, denenebilir. Kadrajda iki kişi varsa yalnız
biri izleniyor. Gerçek Windows bilgisayarda ve fiziksel kamerayla test edemedik. En büyük
iyileştirme, Soukupová gibi öğrenmeli bir sınıflandırıcı; ama o da yeni kişide ölçülmeli. Akılda
kalmasını istediğimiz dört şey sağda: noktalardan tek bir oran; kişiye özel eşik; gürültüyü atan
durum makinesi; ve sonucu hiç görülmemiş kişide ölçmek, orada F1 0,89. Bir not daha: veri setinde
kişi bilgisi yoktu; videoları kişilere kıyafet, oda ve kayıt saatine bakarak biz eşledik. Son sözü
Hazan'a bırakıyorum.
Soru gelirse: 4 kişi, 8 videodan yalnız biri gözlüklü. Ayrıntılı tablolar ayrı EK dosyasında.""",
)
rows = [
    ["Kısıt", "Gelecek çalışma"],
    ["Küçük veri, az gözlüklü örnek", "Daha geniş, gözlüklü veri"],
    ["Karanlık ortam", "Histogram eşitleme (CLAHE)"],
    ["Kadrajda iki yüz", "Yüz takibi / kişi seçimi"],
    ["Windows + gerçek kamera", "Gerçek cihazda test"],
    ["Basit eşik kararı", "Öğrenmeli sınıflandırıcı + LOSO"],
]
table(s, MX, 1.7, [3.4, 3.5], rows, size=16, row_h=0.62, align=["l", "l"], bold_cols=(0,))
rect(s, 7.85, 1.7, 4.88, 5.1, fill=PINK_BG, border=PINK, rounded=True)
label(s, 8.1, 1.9, "Akılda kalsın")
keys = [
    ("Noktalardan tek oran", "EAR ölçekten bağımsız"),
    ("Kişiye özel eşik", "Kısa kalibrasyon"),
    ("Durum makinesi", "Gürültüyü atar, bir kez sayar"),
    ("Dürüst ölçüm", "Yeni kişide F1 0,89"),
]
for i, (t, b) in enumerate(keys):
    y = 2.35 + i * 1.1
    text(s, 8.1, y, 0.6, 0.7, f"{i + 1}", 30, PINK, bold=True)
    text(s, 8.7, y + 0.02, 3.9, 0.45, t, 19, DARK, bold=True)
    text(s, 8.7, y + 0.47, 3.9, 0.45, b, 15, MID)

# =============================================================================
# 16. SORULAR
# =============================================================================
s = d.plain(
    "Sorular",
    H,
    """Son cümlemiz: göz kırpmayı göz noktalarından tek bir oranla, kişiye göre ayarlayarak sayıyoruz
ve ne kadar iyi saydığımızı hiç görmediğimiz bir kişide ölçtük. Kodun ve bütün sonuçların yer
aldığı GitHub deposuna QR kodla ulaşabilirsiniz. Dinlediğiniz için teşekkürler; sorularınızı
alabiliriz.
Soru gelirse: ayrıntılar ayrı EK dosyasında (ek_slaytlar); ilk sayfası hangi sorunun hangi EK'te
olduğunu gösteriyor.""",
)
rect(s, 0, 0, 0.28, 7.5, fill=PINK)
text(s, 0.95, 1.0, 8.5, 0.4, "KAPANIŞ", 13, PINK, bold=True, spacing=200)
text(
    s,
    0.95,
    1.5,
    8.6,
    2.4,
    "Göz kırpmayı göz noktalarından tek bir oranla, kişiye göre ayarlayarak sayıyoruz; başarısını hiç görmediğimiz bir kişide ölçtük.",
    30,
    DARK,
    bold=True,
    line_spacing=1.05,
)
line(s, 0.95, 4.25, 3.4, 4.25, PINK, 2)
text(s, 0.95, 4.5, 8, 1.2, "Teşekkürler · Sorular?", 48, PINK, bold=True)
text(s, 0.95, 5.75, 8, 0.8, "Hazan Yezdan Yıldırım · Çağan Oban", 18, MID)
image(s, IMG / "qr_github.png", 10.0, 2.2, 2.6, 2.6)
text(s, 9.3, 4.9, 4.0, 0.3, "github.com/hazanyezdan/goz_kirpma_tespiti", 12, MID, align=PP_ALIGN.CENTER)
assert d.page == MAIN_N, d.page

# =============================================================================
# EK DOSYASI (soru gelirse): ayrı deste
# =============================================================================
e = Deck()

EK_INDEX = [
    ("EK 1", "EAR: elle hesap, nokta doğruluğu", "EAR nasıl hesaplanıyor? Noktalar ne kadar doğru?"),
    ("EK 2", "Kalibrasyon", "Eşik nasıl bulunuyor? 3 s yeterli mi?"),
    ("EK 3", "Ayar seçimi", "Neden oran 0,70 ve N=2?"),
    ("EK 4", "Sonuç tabloları", "Kaç kırpma bulundu? TP / FP / FN?"),
    ("EK 5", "Çapraz doğrulama", "LOSO nedir? Neden LOVO değil?"),
    ("EK 6", "Literatür", "Makaleden iyi misiniz?"),
    ("EK 7", "Hata analizi, ifade filtresi", "Yanlış alarmlar nereden? Filtre neden kapalı?"),
    ("EK 8", "Test kapsamı", "Kod test edildi mi?"),
    ("EK 9", "Terimler", "İngilizce karşılıklar"),
    ("EK 10", "Kaynaklar", "Kaynakça (IEEE)"),
]
s = e.content(
    EK_KICK + "İçindekiler",
    "Hangi soru, hangi EK?",
    "",
    """Soru gelince buradan ilgili EK'e geçin. Her EK slaytının notunda cevapladığı soru yazıyor.""",
)
table(
    s,
    MX,
    1.6,
    [1.3, 4.4, 6.43],
    [["EK", "Konu", "Hangi soruya cevap?"]] + [list(r) for r in EK_INDEX],
    size=16,
    row_h=0.45,
    align=["l", "l", "l"],
    bold_cols=(0,),
)


def ek(no: int, short: str, title: str, question: str, answer: str):
    return e.content(f"{EK_KICK}EK {no} · {short}", title, "", f"Soru: {question}\nCevap özeti: {answer}")


# EK 1 ------------------------------------------------------------------------
s = ek(
    1,
    "EAR",
    "EAR elle hesap, türetim ve nokta doğruluğu",
    "EAR nasıl hesaplanıyor, neden ölçekten bağımsız? Noktalar ne kadar doğru? (ana sunum slayt 5)",
    "Açık göz ≈ 0,33, kapalı ≈ 0,05; ölçek pay ve paydada sadeleşir. Seçilen noktalar elle işaretlenen köşelerden ortalama 1,78 px uzak (göz ≈ 26 px).",
)
rows = [
    ["Durum", "Dikeyler", "Yatay", "EAR"],
    ["Açık", "10 + 10", "30", "20 / 60 = 0,33"],
    ["Kapalı", "1,5 + 1,5", "30", "3 / 60 = 0,05"],
    ["2× yakın", "20 + 20", "60", "40 / 120 = 0,33"],
]
label(s, MX, 1.6, "Elle örnek (piksel)")
table(s, MX, 1.95, [1.5, 1.6, 1.1, 2.0], rows, size=17, row_h=0.55, highlight=(3,))
rect(s, 7.3, 1.6, 5.43, 2.3, fill=PINK_BG, rounded=True)
text(
    s,
    7.55,
    1.8,
    5.0,
    2.0,
    ["Ölçek s ile:", "EAR(s·p) = (s‖p2−p6‖ + s‖p3−p5‖) / (2s‖p1−p4‖)", "= EAR(p)"],
    17,
    DARK,
    line_spacing=1.35,
)
bullets(
    s,
    MX,
    4.35,
    12.1,
    2.6,
    [
        ("Ölçek: ", "her uzaklık s ile çarpılır; pay ve payda s ile sadeleşir."),
        ("Dönme/öteleme: ", "Öklid uzaklığı katı dönüşümde değişmez; EAR da değişmez."),
        ("Paydadaki 2: ", "iki dikey ölçümün ortalaması tek yatay ölçümle oranlanır."),
        ("Sınır: ", "kafa yana dönünce (perspektif) yatay uzaklık kısalır, EAR değişir."),
        ("Nokta doğruluğu: ", "elle işaretlenen göz köşelerinden ortalama 1,78 px uzak (göz ≈ 26 px)."),
    ],
    16,
    gap=6,
)

# EK 2 ------------------------------------------------------------------------
s = ek(
    2,
    "Kalibrasyon",
    "Kalibrasyon: eşik nasıl bulunuyor, 3 s neden yeterli?",
    "Eşik nasıl bulunuyor? Neden sabit eşik değil? Kalibrasyon süresi yeterli mi? (ana sunum slayt 6)",
    "Açık göz EAR'ı kişiden kişiye 0,22–0,31; örnekte 0,70 × 0,218 = 0,153. 10 s tüm veride F1'i artırıyor ama LOSO'da artırmıyor; 3 s yeterli.",
)
image(s, IMG / "kalibrasyon.png", MX, 1.6, 6.0, 2.53)
rect(s, 6.83, 1.6, 5.9, 2.53, fill=PINK_BG, border=PINK, rounded=True)
bullets(
    s,
    7.05,
    1.8,
    5.5,
    2.3,
    [
        "Açık göz EAR'ı kişiden kişiye 0,22–0,31",
        "Örnek (eb8_09): açık göz 0,218 → eşik = 0,70 × 0,218 = 0,153",
        "Kırpılmış ortalama: en düşük %20 atılır",
    ],
    16,
    gap=8,
)
rows = [
    ["Süre", "Varsayılan F1", "LOVO F1", "LOSO F1", "LOSO en kötü kişi"],
    ["3 s", "0,905", "0,901", "0,892", "0,795"],
    ["5 s", "0,907", "0,889", "0,893", "0,828"],
    ["10 s", "0,916", "0,904", "0,888", "0,790"],
]
table(s, MX, 4.35, [1.6, 2.2, 2.0, 2.0, 2.6], rows, size=16, row_h=0.47, highlight=(1,))
text(
    s,
    MX,
    6.35,
    12.1,
    0.5,
    "10 s tüm veride F1'i artırıyor, LOSO'da artırmıyor ve ilk sonucu geciktiriyor. Düzeltme öncesi (süre kamera açılınca başlıyordu): LOSO 0,875.",
    14,
    MID,
)

# EK 3 ------------------------------------------------------------------------
s = ek(
    3,
    "Ayar seçimi",
    "Isı haritası ve neden oran 0,70?",
    "Neden eşik oranı 0,70 ve N=2? Neden tüm veride en iyi ayarı (0,55) seçmediniz? (ana sunum slayt 6, 13)",
    "0,70'te genel F1 biraz düşük ama en kötü kişi en yüksek: 0,881 (0,55'te 0,795). Tüm veride en iyi ayar 0,55 / N=1, F1 0,920, ama test verisinde seçildiği için iyimser.",
)
image(s, IMG / "isi_haritasi.png", MX, 1.6, 7.3, 3.04)
text(
    s,
    MX,
    4.7,
    7.3,
    0.3,
    "F1 ısı haritası: kalibre eşik, oran × N, tüm veri (çerçeve: varsayılan 0,70 / N=2)",
    12,
    LIGHT,
)
rows = [
    ["Oran (N=2)", "Genel F1", "En kötü kişi"],
    ["0,55", "0,912", "0,795"],
    ["0,60", "0,911", "0,849"],
    ["0,65", "0,914", "0,856"],
    ["0,70", "0,905", "0,881"],
    ["0,75", "0,890", "0,843"],
    ["0,80", "0,846", "0,768"],
]
table(s, 8.15, 1.7, [1.5, 1.5, 1.58], rows, size=16, row_h=0.47, highlight=(4,))
bullets(
    s,
    MX,
    5.2,
    12.1,
    1.7,
    [
        "Tüm veride en iyi: 0,55 / N=1, F1 0,920 (test verisinde seçildi, iyimser)",
        "0,70: genel F1 biraz düşük, en kötü kişi en yüksek (K1 0,881 · K2 0,884 · K3 0,946 · K4 0,922)",
        "Sabit eşikte en iyi: 0,16 / N=2, F1 0,923; küçük gözlü testte sabit 0,21 hiç kırpma saymadı",
    ],
    15,
    gap=6,
)

# EK 4 ------------------------------------------------------------------------
s = ek(
    4,
    "Sonuç tabloları",
    "Sonuç tabloları: TP / FP / FN ve kişi başına F1",
    "Kaç kırpma bulundu, kaç yanlış alarm var? %94, 0,89, 0,90 ve 0,32 nereden geliyor? (ana sunum slayt 7, 12, 13)",
    "Tüm veri: 385 / 408 bulundu (%94), 58 FP, 23 FN, F1 0,905 ≈ 0,90. LOSO F1 0,892 ≈ 0,89. Haar en iyi (N=3) 0,324 ≈ 0,32.",
)
rows = [
    ["Yöntem", "TP", "FP", "FN", "P", "R", "F1"],
    ["EAR kalibre, varsayılan (0,70, N=2) · tüm veri", "385", "58", "23", "0,869", "0,944", "0,905"],
    ["EAR kalibre · LOSO (yeni kişi)", "369", "50", "39", "0,881", "0,904", "0,892"],
    ["Haar, en iyi ayar (N=3) · tüm veri", "220", "730", "188", "0,232", "0,539", "0,324"],
]
table(s, MX, 1.6, [5.33, 1.0, 1.0, 1.0, 1.25, 1.25, 1.3], rows, size=15, row_h=0.45, highlight=(2,))
label(s, MX, 3.55, "Kişi başına F1 (slayt 7 grafiği)")
rows = [
    ["Kişi", "EAR", "Haar"],
    ["K1", "0,881", "0,284"],
    ["K2", "0,884", "0,332"],
    ["K3", "0,946", "0,237"],
    ["K4", "0,922", "0,531"],
]
table(s, MX, 3.9, [1.4, 1.6, 1.6], rows, size=15, row_h=0.45)
bullets(
    s,
    5.6,
    3.6,
    7.13,
    3.3,
    [
        "Eyeblink8: 8 video, 4 kişi, 408 kırpma, ~40 dk, 30 fps, 71 356 kare",
        "Kırpma kareleri %5,2: “hep açık” diyen sistem %94,8 doğru görünür",
        "Eşleştirme toleransı ±0,2 s (6 kare); bulunan kırpma 385 / 408 = %94",
        "Haar, N=1: 2428 yanlış alarm (göz kutusu bakışta ve ışıkta kayboluyor)",
        "Demo yedeği eb8_09: 44 kırpma, eşik 0,153, F1 0,976",
    ],
    14,
    gap=6,
)

# EK 5 ------------------------------------------------------------------------
s = ek(
    5,
    "Çapraz doğrulama",
    "LOVO ve LOSO ayrıntısı",
    "LOSO nedir, neden LOVO değil? Hangi kişide kötü? (ana sunum slayt 12, 13)",
    "LOVO'da aynı kişinin öbür videosu ayar seçiminde kalır (sızıntı). LOSO 0,892; en kötü kat K2 0,795.",
)
image(s, IMG / "lovo_loso.png", MX, 1.6, 7.4, 2.61)
rows = [
    ["Yöntem", "LOVO F1", "LOSO F1", "LOSO en kötü"],
    ["EAR kalibre", "0,901", "0,892", "0,795 (K2)"],
    ["EAR sabit eşik", "0,919", "0,895", "0,720 (K2)"],
    ["Haar", "0,290", "0,294", "—"],
]
table(s, MX, 4.45, [2.6, 1.5, 1.5, 1.8], rows, size=16, row_h=0.5, highlight=(1,))
rows = [
    ["LOSO katı", "F1", "Seçilen ayar"],
    ["K1 (eb8_01, 02)", "0,868", "0,65 / N=1"],
    ["K2 (eb8_03, 04)", "0,795", "0,55 / N=2"],
    ["K3 (eb8_08, 09)", "0,959", "0,55 / N=1"],
    ["K4 (eb8_10, 11)", "0,949", "0,55 / N=1"],
]
table(s, 8.3, 1.7, [2.2, 1.0, 1.23], rows, size=15, row_h=0.5)
text(
    s,
    8.3,
    4.45,
    4.43,
    2.3,
    "LOVO'da test kişisinin öbür videosu ayar seçiminde kalır (sızıntı). LOSO'da kişi tümden dışarıda: yeni kullanıcıyı temsil eder. Yalnız tam kırpmalarla LOSO: kalibre 0,913, sabit 0,914, Haar 0,283.",
    15,
    MID,
    line_spacing=1.05,
)

# EK 6 ------------------------------------------------------------------------
s = ek(
    6,
    "Literatür",
    "Soukupová & Čech ile tam karşılaştırma",
    "Makaleden iyi misiniz? (ana sunum slayt 13)",
    "Aynı IoU > 0,2 protokolünde eşik yöntemini geçiyoruz (0,906 > 0,779), SVM'i geçmiyoruz (0,952). Yüz noktası modeli ve eşik seçimi farklı: “makaleyi geçtik” demiyoruz.",
)
rows = [
    ["Yöntem", "Yüz noktası", "P", "R", "F1"],
    ["Soukupová: EAR eşik [9, 10]", "Intraface", "0,779", "0,779", "0,779"],
    ["Soukupová: EAR + SVM [9, 10]", "Intraface", "0,943", "0,962", ("0,952", PINK)],
    ["Bizim: EAR sabit eşik (0,16, N=1)", "MediaPipe", "0,893", "0,919", "0,906"],
    ["Bizim: EAR kalibre, varsayılan", "MediaPipe", "0,858", "0,931", "0,893"],
]
table(s, MX, 1.7, [4.9, 2.0, 1.35, 1.35, 1.35], rows, size=17, row_h=0.6, highlight=(2,))
bullets(
    s,
    MX,
    4.9,
    12.1,
    2.0,
    [
        "Protokol tezden: aralık IoU > 0,2, birebir eşleşme. Bizim ±0,2 s protokolde: 0,918 ve 0,905",
        "Soukupová eşiği (0,08) test verisinde en iyi F1'e göre seçilmiş; SVM 13 karelik EAR penceresiyle başka veride eğitilmiş",
        "Tez 394 kırpma sayıyor, biz 408: koşul birebir aynı değil; “makaleyi geçtik” demiyoruz",
    ],
    15,
    gap=8,
)

# EK 7 ------------------------------------------------------------------------
s = ek(
    7,
    "Hata analizi",
    "Yanlış alarmlar, ifade filtresi ve kaçırmalar",
    "Yanlış alarmlar nereden geliyor? İfade filtresi neden varsayılan kapalı? Kaçırmalar neden? (ana sunum slayt 14)",
    "58 yanlış alarmın 51'i (%88) gülümseme ve aşağı bakma. Filtre LOSO'da FP 58 → 20, F1 0,905 → 0,929, ama FN 23 → 37 ve K2'de F1 0,884 → 0,817; bu yüzden kapalı.",
)
label(s, MX, 1.6, "Yanlış alarm nedeni (58)")
rows = [
    ["Neden", "Sayı", "Pay"],
    ["Gülümseme", "27", "%47"],
    ["Aşağı bakma", "24", "%41"],
    ["Diğer", "7", "%12"],
    ["Toplam", "58", "%100"],
]
table(s, MX, 1.95, [2.6, 1.3, 1.3], rows, size=16, row_h=0.47, highlight=(1, 2))
label(s, 6.83, 1.6, "İfade filtresi · LOSO deneyi", w=5.9)
rows = [
    ["", "Filtre kapalı", "Filtre açık"],
    ["F1", "0,905", "0,929"],
    ["Yanlış alarm (FP)", "58", "20"],
    ["Kaçırma (FN)", "23", "37"],
    ["K2 kişisinin F1'i", "0,884", ("0,817", PINK)],
]
table(s, 6.83, 1.95, [2.5, 1.7, 1.7], rows, size=16, row_h=0.47)
bullets(
    s,
    MX,
    4.6,
    12.1,
    2.3,
    [
        "İki sütun aynı deneyden: dedektör sabit (0,70, N=2), filtre eşikleri 3 kişide seçildi, 4.'de test edildi",
        "0,892 ayrı deney: orada dedektörün oranı ve N'si de LOSO ile seçiliyor",
        "Filtre eşikleri tüm veride seçilseydi F1 0,946 (test verisinde seçildiği için iyimser)",
        "Kaçırmalar (23): 16'sında EAR eşiğe inmedi (çoğu yarım kırpma), 4 eşleştirme, 3 N'den kısa",
    ],
    15,
    gap=7,
)

# EK 8 ------------------------------------------------------------------------
s = ek(
    8,
    "Test",
    "Test kapsamı: 140 test, %95",
    "Kod test edildi mi, kapsam ne? (ana sunum slayt 8)",
    "140 otomatik test (pytest), src/blink satır kapsamı %95; arayüz Streamlit AppTest ile.",
)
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

# EK 9 ------------------------------------------------------------------------
s = ek(9, "Terimler", "Anahtar terimler: Türkçe – İngilizce", "Bu terimin İngilizcesi ne?", "Tablodaki karşılıklar.")
TERMS = [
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
TERMS2 = [
    ["Türkçe", "İngilizce"],
    ["Doğru / yanlış pozitif", "True / false positive (TP / FP)"],
    ["Yanlış negatif (kaçırma)", "False negative (FN)"],
    ["Kesinlik / duyarlılık", "Precision / recall"],
    ["Kişi dışarıda bırakma", "Leave-one-subject-out (LOSO)"],
    ["Veri sızıntısı", "Data leakage"],
    ["Aşırı uyum", "Overfitting"],
    ["Canlılık testi", "Liveness detection"],
    ["Karşılaştırma tabanı", "Baseline"],
]
table(s, MX, 1.7, [2.8, 3.1], TERMS, size=15, row_h=0.5, align=["l", "l"], bold_cols=(0,))
table(s, 6.83, 1.7, [2.8, 3.1], TERMS2, size=15, row_h=0.5, align=["l", "l"], bold_cols=(0,))

# EK 10 -----------------------------------------------------------------------
REFS = [
    "[1] FHWA, “PERCLOS: A valid psychophysiological measure of alertness as assessed by psychomotor vigilance,” Tech Brief FHWA-MCRT-98-006, 1998.",
    "[2] K. Grauman, M. Betke, J. Lombardi, J. Gips, G. R. Bradski, “Communication via eye blinks and eyebrow raises: video-based human-computer interfaces,” Univ. Access Inf. Soc., vol. 2, no. 4, pp. 359–373, 2003.",
    "[3] S. Patel vd., “Effect of visual display unit use on blink rate and tear stability,” Optom. Vis. Sci., vol. 68, no. 11, pp. 888–892, 1991.",
    "[4] G. Pan, L. Sun, Z. Wu, S. Lao, “Eyeblink-based anti-spoofing in face recognition from a generic webcamera,” in Proc. IEEE ICCV, 2007, pp. 1–8.",
    "[5] R. Daza vd., “ALEBk: Feasibility study of attention level estimation via blink detection applied to e-learning,” arXiv:2112.09165, 2021.",
    "[6] P. Viola, M. Jones, “Rapid object detection using a boosted cascade of simple features,” in Proc. IEEE CVPR, 2001.",
    "[7] T. Drutarovsky, A. Fogelton, “Eye blink detection using variance of motion vectors,” in ECCV 2014 Workshops, LNCS vol. 8927, pp. 436–448, 2014.",
    "[8] A. Fogelton, W. Benesova, “Eye blink detection based on motion vectors analysis,” CVIU, vol. 148, pp. 23–33, 2016.",
]
REFS2 = [
    "[9] T. Soukupová, J. Čech, “Real-time eye blink detection using facial landmarks,” in Proc. 21st CVWW, 2016.",
    "[10] T. Soukupová, “Eye blink detection using facial landmarks,” Research Report CTU-CMP-2016-05, CTU Prague, 2016.",
    "[11] Y. Kartynnik vd., “Real-time facial surface geometry from monocular video on mobile GPUs,” CVPR Workshops (CV4ARVR), 2019.",
    "[12] A. Ablavatski vd., “Real-time pupil tracking from monocular video for digital puppetry,” arXiv:2006.11341, 2020.",
    "[13] C. Lugaresi vd., “MediaPipe: A framework for building perception pipelines,” arXiv:1906.08172, 2019.",
    "[14] V. Kazemi, J. Sullivan, “One millisecond face alignment with an ensemble of regression trees,” in Proc. IEEE CVPR, 2014.",
    "[15] N. Dalal, B. Triggs, “Histograms of oriented gradients for human detection,” in Proc. IEEE CVPR, 2005.",
    "[16] A. Bhatt, “Blink-to-code: Real-time Morse code communication via eye blink detection and classification,” arXiv:2508.09344, 2025.",
]
s = ek(
    10,
    "Kaynaklar",
    "Kaynaklar (IEEE)",
    "Bu bilgi nereden? Yayın yılı ne?",
    "Doğrulanmış 16 kaynak; slaytlardaki [n] numaraları bu listeye karşılık gelir.",
)
for x, refs in ((MX, REFS), (6.85, REFS2)):
    tb = text(s, x, 1.55, 5.95, 5.4, refs, 13, DARK, line_spacing=1.0)
    for p in tb.text_frame.paragraphs:
        p.space_after = Pt(4)

# =============================================================================
# Kaydet + süre tahmini
# =============================================================================
d.save(HERE / "sunum.pptx")
e.save(HERE / "ek_slaytlar.pptx")
print(f"Kaydedildi: docs/sunum/sunum.pptx ({d.page} slayt), docs/sunum/ek_slaytlar.pptx ({e.page} slayt)")


def spoken_seconds(note: str, title: str) -> float:
    if title == "Canlı demo":
        return DEMO_S
    spoken = note.split("Soru gelirse:")[0]
    words = len(re.findall(r"\w+", spoken))
    return words / WPM * 60


tot = {H: 0.0, C: 0.0}
demo_by = None
for page, title, speaker, note in d.notes:
    sec = spoken_seconds(note, title)
    if title == "Canlı demo":
        demo_by = speaker
    tot[speaker] += sec
    print(f"{page:>2} {speaker:<6} {sec:5.0f} s  {title}")
for k in (H, C):
    extra = f" (demo {DEMO_S / 60:.1f} dk dahil)" if k == demo_by else ""
    print(f"{k}: {tot[k] / 60:.1f} dk{extra}")
total = tot[H] + tot[C]
print(f"Toplam: {total / 60:.1f} dk · demo hariç {(total - DEMO_S) / 60:.1f} dk")
