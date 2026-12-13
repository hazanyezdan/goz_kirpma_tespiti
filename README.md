# Otomatik Göz Kırpma Tespiti

Görüntü İşleme dersi projesi — **1. adım: algılama çekirdeği + veri seti + değerlendirme.**
(Streamlit arayüzü bir sonraki adımda eklenecek.)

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
Eyeblink8'de **elle işaretlenmiş göz köşeleriyle** karşılaştırıldı. Sonuçlar: bkz. [Bölüm 4.1](#41-göz-indekslerinin-doğrulanması).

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
(varsayılan oran 0.75) alınır. Kalibrasyon sırasında kişi kırpabileceği için en düşük %20'lik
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

```bash
# Webcam (q: çıkış, r: sıfırla). İlk 3 s kameraya normal bakın.
python scripts/run_webcam.py
python scripts/run_webcam.py --camera 1 --consec-frames 3 --threshold-ratio 0.7

# Video dosyası -> results/videos/<ad>/{blinks.csv, frame_ear.csv, summary.txt, annotated.mp4}
python scripts/run_video.py data/eyeblink8/1/26122013_223310_cam.avi --save-video

# Tüm veri setinde değerlendirme -> results/
python scripts/evaluate.py --workers 4

# Göz indekslerini doğrulama -> results/index_check/
python scripts/verify_eye_indices.py

# Testler
pytest -q
```

Tüm parametreler `src/blink/config.py` içindedir ve komut satırından değiştirilebilir
(`--threshold-mode {calibrated,fixed}`, `--fixed-threshold`, `--threshold-ratio`,
`--calib-seconds`, `--consec-frames`, `--long-closure-s`, `--max-missing-s`, …).
Tam liste: `python scripts/run_video.py -h`.

**Çıktı formatları**

- `blinks.csv`: `blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure`
- `frame_ear.csv`: `frame, time, face_found, ear_left, ear_right, ear, threshold, state`
- Etiket CSV'si (`data/labels/<video>.csv`): `blink_id, start_frame, end_frame, full_closure`

<!-- SONUCLAR -->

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
  video.py          ortak işleme hattı ve ekran çizimi
scripts/
  download_model.py, download_dataset.py, convert_labels.py,
  run_webcam.py, run_video.py, evaluate.py, verify_eye_indices.py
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
