# Otomatik Göz Kırpma Tespiti

Görüntü İşleme dersi projesi — algılama çekirdeği, veri seti ile değerlendirme ve Streamlit arayüzü.

Bir video ya da webcam görüntüsünde göz kırpmalarını otomatik tespit eder; kırpma sayısını,
dakikadaki kırpma hızını, kırpma sürelerini ölçer ve uzun kapanmalar (>0.4 s) için uyarı verir.
Yöntem, etiketli açık bir veri setinde (Eyeblink8) ölçülmüş ve klasik bir Haar Cascade
yöntemiyle karşılaştırılmıştır.

---

## 1. Yöntem

### 1.1 İşlem hattı

```
kare ──▶ MediaPipe FaceLandmarker ──▶ 478 yüz noktası ──▶ 12 göz noktası ──▶ EAR (iki göz ort.)
                                                                              │
   kırpma listesi, kırpma/dk, süre, uyarı ◀── durum makinesi ◀── eşik ◀── kalibrasyon (ilk 3 s)
```

### 1.2 Eye Aspect Ratio (EAR)

Soukupová & Čech (2016) tarafından önerilen oran; göz başına 6 nokta kullanır:

$$
\mathrm{EAR} = \frac{\lVert p_2 - p_6\rVert + \lVert p_3 - p_5\rVert}{2\,\lVert p_1 - p_4\rVert}
$$

- **Pay:** gözün iki dikey açıklığı → göz kapanınca ~0'a iner.
- **Payda:** yatay göz genişliği → kırpmada değişmez. 2 ile çarpılır çünkü payda iki mesafe var.
- Oran olduğu için **ölçekten** (kameraya uzaklık) ve düzlem içi **dönmeden** bağımsızdır
  (testlerde doğrulandı). İki gözün ortalaması kullanılır: kişiler iki gözü birlikte kırpar,
  ortalama tek gözdeki nokta gürültüsünü azaltır.
- Mesafeler **piksel** uzayında hesaplanır. MediaPipe koordinatları x'te genişliğe, y'de yüksekliğe
  göre ayrı normalize olduğundan 640×480 görüntüde normalize koordinatla hesaplanan EAR bozulur.

**MediaPipe indeksleri** (p1…p6 sırasıyla):

| Göz | p1 | p2 | p3 | p4 | p5 | p6 |
|---|---|---|---|---|---|---|
| Sol (kişinin sol gözü) | 362 | 385 | 387 | 263 | 373 | 380 |
| Sağ (kişinin sağ gözü) | 33 | 160 | 158 | 133 | 153 | 144 |

İndeksler üç şekilde doğrulandı (`scripts/verify_eye_indices.py`): (1) MediaPipe'ın resmi
`FACE_LANDMARKS_LEFT/RIGHT_EYE` konturlarında yer alıyorlar, (2) geometrik sıra doğru
(p2,p3 üst kapakta; p2–p6 ve p3–p5 dikey karşılıklı; p1,p4 yatay uçlarda), (3) p1/p4 köşeleri
Eyeblink8'de **elle işaretlenmiş göz köşeleriyle** karşılaştırıldı. Sonuçlar: Bölüm 4.1.

![göz indeksleri](results/index_check/eye_indices.png)

### 1.3 Durum makinesi

```
            EAR < eşik                     EAR < eşik, sayaç >= N
    OPEN ──────────────▶ CLOSING ───────────────────────────────▶ CLOSED
     ▲                     │ EAR >= eşik (sayaç < N)                │
     │                     ▼ "gürültü, kırpma değil"                │ EAR >= eşik
     └──────────────────── OPEN ◀───────────────── 1 kırpma say ◀──┘
```

- EAR **en az N ardışık kare** eşiğin altında kalıp **tekrar açılırsa** 1 kırpma sayılır
  (varsayılan N = 2). Tek karelik landmark titremeleri böylece elenir; açılma görülmeden
  sayılmadığı için bir kırpma iki kez sayılmaz.
- **Kırpma süresi** = son kapalı kare − ilk kapalı kare + 1 kare süresi.
- **Uzun kapanma uyarısı:** göz ≥ 0.4 s kapalı kalırsa (mikro uyku / bilinçli kapama) uyarı
  verilir ve kırpma `long_closure=True` olarak işaretlenir.
- **Kırpma/dk:** son 60 s'lik kayan pencere (ilk dakikada geçen süreye bölünür).
- **Yüz bulunamayan kareler:** EAR = NaN. Bu kareler ne "açık" ne "kapalı" kanıtı sayılır, durum
  değişmez. Yüz 0.5 s'den uzun kaybolursa yarım kalan kırpma iptal edilir (kişi kadrajdan çıkıp
  döndüğünde sahte uzun kırpma oluşmasın). EAR'a 0 yazmak sahte kırpma üreteceği için yapılmaz.

### 1.4 Kalibrasyon

Açık göz EAR'ı kişiden kişiye 0.20–0.40 arasında değişir; sabit eşik küçük gözlü birinde sürekli
"kapalı" der. Bu yüzden ilk **3 saniyede** açık göz EAR'ı ölçülür ve **eşik = oran × açık göz EAR**
(varsayılan oran 0.65, ölçümle seçildi; bkz. Bölüm 4) alınır. Kalibrasyon sırasında kişi kırpabileceği için en düşük %20'lik
EAR değerleri atılıp kalanların ortalaması kullanılır (kırpılmış ortalama). Kalibrasyon süresince
EAR değerleri tamponlanır, eşik bulununca tampon yeniden işlenir; böylece ilk 3 saniyedeki
kırpmalar da kaybolmaz. Sabit eşik modu da seçilebilir (`--threshold-mode fixed`).

### 1.5 Baseline: Haar Cascade

OpenCV'nin Viola-Jones kaskadları ile: yüz (`haarcascade_frontalface_default`) bulunur, yüzün
üst %60'ında göz (`haarcascade_eye`) aranır. Göz kaskadı açık göz görünümüyle eğitildiği için
**"yüz var ama göz yok" = kapalı** kabul edilir. Bu ikili sinyal (0/0.5/1 = 0/1/2 göz) **aynı durum
makinesine** verilir; böylece iki yöntem arasındaki fark yalnızca "göz kapalı mı" sinyalinin
kalitesinden gelir.

---

## 2. Kurulum

Python 3.10+ gerekir.

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/download_model.py     # models/face_landmarker.task (~3.8 MB)
python scripts/download_dataset.py   # data/eyeblink8/ (~313 MB)
python scripts/convert_labels.py     # data/labels/*.csv
```

> **Linux sunucu notu:** MediaPipe `libEGL.so.1` ister. Masaüstü sistemlerde zaten vardır;
> minimal bir Linux'ta `sudo apt-get install libegl1 libgles2` gerekir.
> `opencv-python` yerine `opencv-contrib-python` kullanılır, çünkü MediaPipe bu paketi zaten
> kurar; iki ayrı cv2 paketi aynı klasöre yazıp birbirini bozar.

## 3. Kullanım

### 3.1 Arayüz (Streamlit)

```bash
streamlit run app.py          # tarayıcıda http://localhost:8501 açılır
```

| Sekme | İçerik |
|---|---|
| 📷 **Canlı Kamera** | Tarayıcı kamerası (WebRTC). Göz noktaları ve kontur (açık: yeşil, kapalı: kırmızı), toplam kırpma, kırpma/dk, son kırpma süresi, kalibrasyon durumu, son 10 sn'lik canlı EAR grafiği ve eşik çizgisi, uzun kapanmada **yorgunluk uyarısı** |
| 🎞️ **Video Analizi** | Video yükle (ya da Eyeblink8 örneği seç) → ilerleme çubuğu → kırpma tablosu, yakınlaştırılabilir EAR-zaman grafiği (tespitler ve etiketler işaretli), işaretli çıktı video, CSV/video indirme. Etiket CSV'si verilirse precision/recall/F1 |
| 📊 **Sonuçlar** | `results/` içindeki değerlendirme: EAR vs Haar, LOVO çapraz doğrulama, eşik taraması, kalibrasyon duyarlılığı, EAR-zaman grafikleri |
| 📐 **Yöntem** | EAR formülü, göz noktası şeması, gerçek görüntüde noktalar, durum makinesi diyagramı, Haar baseline (sunum için) |

**Kenar çubuğu:** yöntem (EAR / Haar), eşik modu (kalibrasyon / sabit), eşik oranı, kalibrasyon
süresi, sabit eşik, N, uzun kapanma süresi, kamera kaynağı, *Kalibrasyonu yeniden başlat*,
*Sayacı sıfırla*. Ayarlar hem canlı kamerada hem video analizinde geçerlidir.

**Notlar**
- Algılama mantığı arayüzde tekrar yazılmadı. Canlı kamera ve video analizi
  `blink.pipeline.BlinkPipeline` / `analyze_video` kullanır; komut satırı scriptleriyle aynı koddur.
- Tarayıcı kamerası yalnızca `localhost` ya da HTTPS üzerinden açılır (tarayıcı güvenlik kuralı).
  Uygulama başka bir makinede çalışıyorsa bağlantı için STUN sunucusu kullanılır (varsayılan:
  Google STUN; `BLINK_STUN=""` ile kapatılır, `BLINK_STUN="stun:..."` ile değiştirilir).
- WebRTC bağlanamazsa kenar çubuğundan **Sunucu kamerası (OpenCV)** seçilebilir. Bu yedek yol,
  uygulamanın çalıştığı bilgisayarın kamerasını OpenCV döngüsü + `st.image` ile gösterir.
- Kamera yoksa, izin verilmezse ya da yüz bulunamazsa uygulama çökmez; açıklayıcı mesaj gösterir.

#### Ekran görüntüleri

**Canlı Kamera** (sahte kamera olarak Eyeblink8 videosu verilerek alındı):

![Canlı kamera](docs/screenshots/1_canli_kamera.png)

Yorgunluk uyarısı anı. Burada kişi **gülümsüyor** ve gözleri kısılıyor; EAR eşiğin altına indiği
için uyarı tetikleniyor. Bu, Bölüm 5'teki "yüz ifadesi" kısıtının canlı bir örneğidir:

![Yorgunluk uyarısı](docs/screenshots/1b_yorgunluk_uyarisi.png)

**Video Analizi** (Eyeblink8 eb8_09, etiketlerle karşılaştırma: F1 0.976):

![Video analizi](docs/screenshots/2_video_analizi.png)

**Sonuçlar:**

![Sonuçlar](docs/screenshots/3_sonuclar.png)

**Yöntem:**

![Yöntem](docs/screenshots/4_yontem.png)

### 3.2 Komut satırı

```bash
# Webcam (q: çıkış, r: sıfırla). İlk 3 s kameraya normal bakın.
python scripts/run_webcam.py
python scripts/run_webcam.py --camera 1 --consec-frames 3 --threshold-ratio 0.7

# Video dosyası -> results/videos/<ad>/{blinks.csv, frame_ear.csv, summary.txt, annotated.mp4}
python scripts/run_video.py data/eyeblink8/1/26122013_223310_cam.avi --save-video
python scripts/run_video.py video.mp4 --method Haar          # baseline ile

# Tüm veri setinde değerlendirme -> results/
python scripts/evaluate.py --workers 4

# Göz indekslerini doğrulama -> results/index_check/
python scripts/verify_eye_indices.py

# Yöntem şeması görseli -> assets/eye_schema.png
python scripts/make_method_figures.py

# Testler
pytest -q
```

Tüm parametreler `src/blink/config.py` içindedir ve komut satırından değiştirilebilir
(`--threshold-mode {calibrated,fixed}`, `--fixed-threshold`, `--threshold-ratio`,
`--calib-seconds`, `--consec-frames`, `--long-closure-s`, `--max-missing-s`, …).
Tam liste: `python scripts/run_video.py -h`.

**Çıktı formatları**

- `blinks.csv`: `blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure`
- `frame_ear.csv`: `frame, time, face_found, ear_left, ear_right, ear, signal, state, threshold`
  (`signal`: seçilen yöntemin sinyali; EAR ya da Haar skoru)
- Etiket CSV'si (`data/labels/<video>.csv`): `blink_id, start_frame, end_frame, full_closure`

## 4. Veri seti ve sonuçlar

### Veri seti: Eyeblink8

- **Kaynak:** https://www.blinkingmatters.com/research (doğrudan zip:
  `https://www.blinkingmatters.com/files/upload/research/eyeblink8.zip`, ~313 MB)
- 4 kişi, 8 video, 640×480 @ 30 fps, toplam 71 356 kare (~40 dk), ev ortamı, kişiler
  kameraya bakıp doğal davranıyor (konuşma, gülümseme, aşağı bakma var). Bir videoda gözlük var.
- **Etiketler:** her kare için `kare:blink_id:...` (`.tag`). Kırpma süresince `blink_id` sabit,
  `C` gözün tam kapandığı kareleri gösterir. `scripts/convert_labels.py` bunu
  `blink_id, start_frame, end_frame, full_closure` CSV'sine çevirir.
- **408 etiketli kırpma**, bunların 20'si göz tam kapanmayan "yarım" kırpma. Bazı videolarda
  etiketleme kare 0'dan değil 59–89. kareden başlıyor; etiketsiz bölgedeki tespitler
  değerlendirmeye katılmıyor (`index.csv`: `annot_start`, `annot_end`).
- Veri git'e eklenmez (`.gitignore`). Kullanırken lütfen atıf yapın:

> T. Drutarovsky, A. Fogelton. *Eye Blink Detection Using Variance of Motion Vectors.*
> Computer Vision – ECCV 2014 Workshops, LNCS 8927, Springer, 2015.

### Değerlendirme protokolü

- Bir tahmin ile bir etiket, aralıkları **±0.2 s (6 kare)** toleransla çakışıyorsa eşleşir.
  Eşleştirme **birebirdir** (aynı kırpmayı iki kez sayan dedektör FP alır).
- TP/FP/FN 8 videonun tamamında toplanır (**mikro ortalama**), sonra P/R/F1 hesaplanır.
- **Ana sonuç tüm 408 etiketle** (yarım kırpmalar dahil) verilir. Yarım kırpmalar hariç tutulunca
  sonuçlar `results/results.md` dosyasında.
- **Neden çapraz doğrulama:** "En iyi ayar" aynı veride seçilirse sonuç iyimser olur. Bu yüzden
  **video-dışarıda-bırak (LOVO)** de yapıldı: ayar 7 videoda seçilir, 8. videoda ölçülür.
  Bu, yeni bir videoda beklenecek başarının dürüst tahminidir.
- Landmark çıkarımı bir kez yapılır (`results/cache/`), eşik ve N taraması bu önbellekle hızlı çalışır.

### 4.1 Göz indekslerinin doğrulanması

| Kontrol | Sonuç |
|---|---|
| İndeksler resmi MediaPipe göz konturlarında | ✔ (sol ve sağ) |
| Geometrik sıra (p2,p3 üstte, p2–p6 / p3–p5 karşılıklı, p1,p4 yatay uçlarda) | 1420 / 1420 kare ✔ |
| p1/p4 ile Eyeblink8'de **elle işaretlenmiş** göz köşeleri arası mesafe | ort. **1.78 px** (göz genişliği ≈ 26 px, %6.8) |

### 4.2 Ana sonuç: EAR ve Haar karşılaştırması (408 kırpma)

| Yöntem | Ayar | TP | FP | FN | Precision | Recall | **F1** |
|---|---|---|---|---|---|---|---|
| **EAR, kalibre eşik (varsayılan)** | oran 0.65, N=2, 3 s kalibrasyon | 371 | 42 | 37 | 0.898 | 0.909 | **0.904** |
| EAR, kalibre eşik (en iyi) | oran 0.65, N=1 | 381 | 47 | 27 | 0.890 | 0.934 | 0.911 |
| EAR, sabit eşik (en iyi) | eşik 0.16, N=2 | 378 | 33 | 30 | 0.920 | 0.926 | 0.923 |
| Haar Cascade (en iyi) | N=3 | 220 | 730 | 188 | 0.232 | 0.539 | 0.324 |

**Video-dışarıda-bırak çapraz doğrulama** (ayar görülmemiş videoda ölçülür):

| Yöntem | Precision | Recall | **F1** |
|---|---|---|---|
| EAR, kalibre eşik (3 s) | 0.854 | 0.904 | **0.879** |
| EAR, kalibre eşik (10 s) | 0.883 | 0.924 | **0.903** |
| EAR, sabit eşik | 0.911 | 0.926 | **0.919** |
| Haar Cascade | 0.210 | 0.468 | **0.290** |

**Haar, N'ye göre** (aynı durum makinesi): N=1 → F1 0.205 (2428 FP), N=2 → 0.299, N=3 → 0.324, N=4 → 0.316.

![F1 ısı haritası](results/figures/f1_heatmap.png)
![video bazında](results/figures/ear_vs_haar_per_video.png)

### 4.3 EAR–zaman grafiği

Turuncu bantlar etiketli kırpmalar, yeşil çubuklar tespitler, kırmızı kesikli çizgi kalibre eşik.
Alt panel: aynı aralıkta Haar'ın gördüğü göz sayısı.

![EAR-zaman](results/figures/ear_time_eb8_01.png)

Tüm videolar için: `results/figures/ear_time_eb8_*.png`.

![EAR dağılımı](results/figures/ear_distribution.png)

Açık göz kareleri ile her kırpmadaki en düşük EAR, kişinin açık göz değerine bölününce net ayrışıyor:
kırpmalar ~0.2'de, açık göz ~1.0'da toplanıyor. Çakışma 0.6–0.85 arasında (yarım kırpmalar). Bu,
eşik oranının neden 0.55–0.70 arasında en iyi sonucu verdiğini açıklıyor.

### 4.4 Yorum

1. **EAR, Haar'dan çok daha iyi (LOVO F1 ≈ 0.88–0.92'ye karşı 0.29).** Haar'ın göz kaskadı açık
   gözü de sık sık kaçırıyor (EAR-zaman grafiğinin alt paneli: göz açıkken bile uzun "0 göz"
   bölümleri var). Bu yüzden "göz yok = kapalı" kuralı yüzlerce FP üretiyor. N'yi artırmak FP'yi
   azaltıyor ama gerçek kırpmaları da kaçırıyor. EAR ise sürekli bir geometrik ölçü olduğu için
   kırpmada keskin ve tutarlı bir düşüş veriyor.
2. **Kalibrasyon penceresi kritik.** Bu veri setinde sabit eşik kalibreden biraz daha iyi çıktı.
   Kök neden ölçüldü: eb8_04'te ilk 3 s'de kişi henüz kameraya düzgün bakmıyor; kalibrasyon açık göz
   EAR'ını %37 düşük ölçüyor, eşik çok aşağıda kalıyor ve kırpmalar kaçıyor (recall 0.77).
   Kalibrasyonu 10 s'ye uzatınca LOVO F1 0.879 → 0.903 oluyor (`results/calib_sensitivity.csv`).
   Eyeblink8'deki 4 kişinin açık göz EAR'ı birbirine yakın (0.22–0.31) olduğu için sabit eşik burada
   iyi çalışıyor. Kalibrasyonun asıl yararı farklı göz yapılarında: testlerdeki
   `test_calibration_adapts_to_small_eyes` örneğinde açık göz EAR'ı 0.18 olan bir kişide sabit
   eşik hiç kırpma bulamıyor, kalibre eşik buluyor. Canlı kullanımda kullanıcıya kalibrasyon
   sırasında kameraya bakması söylendiği için bu sorun büyük ölçüde ortadan kalkar.
3. **Varsayılanlar ölçüme göre seçildi:** oran 0.75 → 0.65 (F1 0.884 → 0.904; 0.55–0.70 arasında
   F1 ≈ 0.90 olan geniş bir plato var). N=2 korundu: N=1 bu veride biraz daha iyi, ama canlı
   webcam'deki tek karelik titremelere karşı N=2 daha güvenli.
4. **Hata analizi:** FP'lerin çoğu **aşağı bakma** (üst kapak iner, EAR düşer; eb8_01 kare
   7290–7400) ve **gülümserken gözlerin kısılması**ndan geliyor. FN'lerin çoğu ise yarım kırpmalar
   (en düşük EAR ≈ 0.18–0.25) ve eşiği düşük kalan videolar.

Tüm sayılar: `results/results.md`, `results/eval_grid.csv`, `results/lovo_cv.csv`,
`results/per_video_best.csv`, `results/calib_sensitivity.csv`.

## 5. Bilinen kısıtlar

- **Bakış yönü:** aşağı bakmak EAR'ı kırpmaya benzer şekilde düşürür (en büyük FP kaynağı).
  Baş pozu (pitch) ya da iris konumu ile düzeltilebilir.
- **Yüz ifadesi:** gülümseme ve göz kısma EAR'ı düşürür.
- **Yarım kırpmalar:** göz tam kapanmazsa EAR eşiğin altına inmeyebilir.
- **Kalibrasyon varsayımı:** ilk saniyelerde kişinin gözü açık olmalı ve kameraya bakmalı.
- **Kare hızı:** 30 fps'de bir kırpmanın kapalı kısmı 2–4 karedir; 15 fps'lik bir webcam'de N=2
  kırpmaları kaçırabilir (`--consec-frames 1` deneyin).
- **Veri seti küçük:** 4 kişi, ev ortamı, çoğunlukla gözlüksüz. Farklı ışık, gözlük ve
  etnik köken için genelleme ölçülmedi.
- **Gerçek kamera ile test:** geliştirme ortamında fiziksel kamera yoktu. Arayüzün canlı sekmesi
  Chromium'un sahte kamerasına Eyeblink8 videosu verilerek uçtan uca test edildi (WebRTC, ~31 fps).
  `scripts/run_webcam.py` (OpenCV penceresi) gerçek kamerayla denenmedi.
- **Canlı panel gecikmesi:** metrikler ~4 kez/sn güncellenir; video karesi ile yan panel arasında
  birkaç karelik fark olabilir.
- Etiketler bir kırpmayı kapanmanın başından açılmanın sonuna kadar işaretliyor (~7–9 kare);
  dedektör yalnızca eşik altı kareleri veriyor. Bu yüzden eşleştirme aralık çakışması + tolerans
  ile yapılıyor, süre karşılaştırması yapılmıyor.


## Proje yapısı

```
src/blink/
  config.py         tüm parametreler + argparse yardımcıları
  ear.py            EAR formülü
  landmarks.py      MediaPipe FaceLandmarker (Tasks API, VIDEO modu)
  calibration.py    kişiye özel eşik
  detector.py       OPEN/CLOSING/CLOSED durum makinesi + metrikler
  baseline_haar.py  Haar Cascade karşılaştırma yöntemi
  metrics.py        toleranslı birebir eşleştirme, P/R/F1
  video.py          kare işleme, H.264 video yazımı, ekran çizimi
  pipeline.py       BlinkPipeline (canlı) + analyze_video (dosya); arayüz ve scriptler ortak kullanır
app.py              Streamlit arayüzü (4 sekme)
scripts/
  download_model.py, download_dataset.py, convert_labels.py,
  run_webcam.py, run_video.py, evaluate.py, verify_eye_indices.py, make_method_figures.py
assets/             yöntem şeması görseli
docs/screenshots/   arayüz ekran görüntüleri
tests/              pytest (EAR, durum makinesi, kalibrasyon, eşleştirme)
data/               veri seti (git'e eklenmez)
results/            değerlendirme tabloları ve grafikler
```

## Kaynaklar

- T. Soukupová, J. Čech. *Real-Time Eye Blink Detection using Facial Landmarks.*
  21st Computer Vision Winter Workshop (CVWW), 2016.
- T. Drutarovsky, A. Fogelton. *Eye Blink Detection Using Variance of Motion Vectors.*
  ECCV Workshops (CVVR), 2014. — **Eyeblink8 veri seti**
- A. Fogelton, W. Benesova. *Eye blink detection based on motion vectors analysis.*
  Computer Vision and Image Understanding, 148:23–33, 2016.
- MediaPipe Face Landmarker: https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker
- P. Viola, M. Jones. *Rapid Object Detection using a Boosted Cascade of Simple Features.* CVPR 2001.
