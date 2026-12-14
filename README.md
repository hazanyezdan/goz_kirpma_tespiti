# Otomatik Göz Kırpma Tespiti

Görüntü İşleme dersi projesi — algılama çekirdeği, veri seti ile değerlendirme ve Streamlit arayüzü.

Bir video ya da webcam görüntüsünde göz kırpmalarını otomatik tespit eder; kırpma sayısını,
dakikadaki kırpma hızını, kırpma sürelerini ölçer ve uzun kapanmalar (>0.4 s) için uyarı verir.
Yöntem, etiketli açık bir veri setinde (Eyeblink8) ölçülmüş ve klasik bir Haar Cascade
yöntemiyle karşılaştırılmıştır.

## Hızlı başlangıç (Windows)

1. **Python 3.12** kurun: https://www.python.org/downloads/ → kurulumda **"Add python.exe to PATH"**
   kutusunu işaretleyin.
2. GitHub'da *Code → Download ZIP* ile projeyi indirip zip'i açın (ya da `git clone`).
3. Klasördeki **`run.bat`** dosyasına çift tıklayın. İlk açılışta sanal ortam kurulur, paketler ve
   MediaPipe modeli indirilir (birkaç dakika, internet gerekir). Sonraki açılışlar birkaç saniye sürer.
4. Tarayıcıda **http://localhost:8501** açılır. **📷 Canlı Kamera** → **▶ Kamerayı başlat** →
   tarayıcının kamera iznine **İzin ver**. İlk 3 saniye kameraya normal bakın (kalibrasyon).
5. Kapatmak için siyah komut penceresini kapatın.

Kamera açılmazsa uygulamadaki **📷 Kamera açılmıyor mu?** bölümüne bakın. macOS / Linux ve
adım adım kurulum: Bölüm 2.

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
(varsayılan oran 0.70, kişi bazında ölçümle seçildi; bkz. Bölüm 4.4) alınır. Kalibrasyon sırasında kişi kırpabileceği için en düşük %20'lik
EAR değerleri atılıp kalanların ortalaması kullanılır (kırpılmış ortalama). Kalibrasyon süresince
EAR değerleri tamponlanır, eşik bulununca tampon yeniden işlenir; böylece ilk 3 saniyedeki
kırpmalar da kaybolmaz. Kalibrasyon süresi **yüzün ilk görüldüğü anda** başlar: kişi kadraja
geç girerse eşik yine tam 3 saniyelik veriyle hesaplanır. Sabit eşik modu da seçilebilir
(`--threshold-mode fixed`).

### 1.5 Baseline: Haar Cascade

OpenCV'nin Viola-Jones kaskadları ile: yüz (`haarcascade_frontalface_default`) bulunur, yüzün
üst %60'ında göz (`haarcascade_eye`) aranır. Göz kaskadı açık göz görünümüyle eğitildiği için
**"yüz var ama göz yok" = kapalı** kabul edilir. Bu ikili sinyal (0/0.5/1 = 0/1/2 göz) **aynı durum
makinesine** verilir; böylece iki yöntem arasındaki fark yalnızca "göz kapalı mı" sinyalinin
kalitesinden gelir.

---

## 2. Kendi bilgisayarında çalıştırma

Gerekenler: **Python 3.10–3.13** (3.12 önerilir), bir webcam. MediaPipe Windows, macOS
(Intel ve Apple Silicon) ve Linux için hazır paket sunar; derleme gerekmez. **Intel Mac'te Python
3.10–3.12 gerekir** (MediaPipe'ın Intel Mac paketi Python 3.13'ü desteklemiyor). Veri seti yalnızca
değerlendirme ve Video Analizi sekmesindeki örnekler için gerekir; **webcam ile denemek için sadece
model yeter.**

### 2.0 Tek komutla açma (önerilen)

Projeyi indirin (`git clone https://github.com/hazanyezdan/goz_kirpma_tespiti.git` ya da GitHub'da
*Code → Download ZIP* → zip'i açın), sonra proje klasöründe:

| Sistem | Komut |
|---|---|
| **Windows** | `run.bat` dosyasına çift tıklayın (ya da PowerShell'de `.\run.bat`) |
| **macOS / Linux** | Terminal'de `./run.sh` (ya da `bash run.sh`) |

Script sırayla: uygun Python'u bulur (3.12 öncelikli) → `.venv` sanal ortamını kurar → paketleri
yükler → MediaPipe modelini indirir → uygulamayı başlatır ve tarayıcıda **http://localhost:8501**
adresini açar. İlk çalıştırma birkaç dakika sürer; sonrakiler birkaç saniyede açılır. Kapatmak için
terminal penceresinde `Ctrl+C` (Windows'ta pencereyi kapatmak da yeter).

- Python yoksa: https://www.python.org/downloads/ → Python 3.12. Windows'ta kurulumda
  **"Add python.exe to PATH"** kutusunu işaretleyin.
- Paketleri baştan kurmak için `.venv` klasörünü silip script'i yeniden çalıştırın.
- Tarayıcı kendiliğinden açılmazsa adresi elle yazın: http://localhost:8501

Aşağıdaki 2.1–2.3 aynı işlemin adım adım hâlidir (komut satırı araçları ve veri seti için).

### 2.1 Windows (PowerShell)

```powershell
git clone https://github.com/hazanyezdan/goz_kirpma_tespiti.git
cd goz_kirpma_tespiti

py -3.12 -m venv .venv                 # "py" yoksa: python -m venv .venv
.venv\Scripts\Activate.ps1             # cmd.exe kullanıyorsanız: .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

python scripts\download_model.py       # models\face_landmarker.task
python scripts\download_dataset.py     # data\eyeblink8\  (isteğe bağlı, ~313 MB)
python scripts\convert_labels.py       # data\labels\*.csv (veri seti indirildiyse)
```

- `Activate.ps1` *"running scripts is disabled"* hatası verirse bir kez şunu çalıştırın:
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
- Kamera açılmazsa: *Ayarlar → Gizlilik ve güvenlik → Kamera* altında "Masaüstü uygulamalarının
  kameraya erişmesine izin ver" açık olmalı. Kamerayı aynı anda kullanan başka bir uygulama
  (Teams, Zoom) varsa kapatın.

### 2.2 macOS (Terminal)

```bash
git clone https://github.com/hazanyezdan/goz_kirpma_tespiti.git
cd goz_kirpma_tespiti

python3 -m venv .venv                  # Python yoksa: brew install python@3.12
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

python scripts/download_model.py       # models/face_landmarker.task
python scripts/download_dataset.py     # data/eyeblink8/  (isteğe bağlı, ~313 MB)
python scripts/convert_labels.py       # data/labels/*.csv (veri seti indirildiyse)
```

- İlk webcam denemesinde macOS kamera izni sorar. Soru çıkmaz ya da kamera siyah kalırsa:
  *Sistem Ayarları → Gizlilik ve Güvenlik → Kamera* altında **Terminal**'i (ya da VS Code /
  iTerm) etkinleştirin ve terminali kapatıp yeniden açın.
- `download_*.py` SSL sertifika hatası verirse (python.org kurulumlarında olur):
  `/Applications/Python\ 3.12/Install\ Certificates.command` dosyasını bir kez çalıştırın.

### 2.3 Çalıştırma (iki sistemde de aynı; venv etkin olmalı)

```bash
# 1) Webcam, OpenCV penceresi. İlk ~3 s kameraya normal bakın (kalibrasyon).
#    Tuşlar: q = çıkış, r = sayacı ve kalibrasyonu sıfırla
python scripts/run_webcam.py
python scripts/run_webcam.py --camera 1         # harici kamera / ikinci kamera
python scripts/run_webcam.py --consec-frames 1  # webcam 15 fps ise

# 2) Arayüz: tarayıcıda http://localhost:8501 açılır
streamlit run app.py
```

- Streamlit'te **Canlı Kamera** sekmesinde *Kamerayı başlat*'a basın ve tarayıcının kamera
  iznine **İzin ver** deyin. Tarayıcı kamerası yalnızca `localhost` ya da HTTPS üzerinden çalışır.
- Tarayıcı kamerası bağlanmazsa kenar çubuğundan **Kamera kaynağı → Bilgisayar kamerası (yedek)**
  seçin. Bu yol `run_webcam.py` ile aynı şekilde bilgisayarın kamerasını doğrudan okur.
- Bilgisayar internete bağlı değilse STUN sunucusunu kapatın:
  macOS `BLINK_STUN="" streamlit run app.py`, Windows PowerShell
  `$env:BLINK_STUN=""; streamlit run app.py`.
- Değerlendirmeyi yeniden üretmek için (veri seti gerekir):
  `python scripts/evaluate.py --workers 4` ve `python scripts/analyze_errors.py`.
  İlk çalıştırma landmark'ları çıkarır (~10–15 dk), sonrakiler önbellekten saniyeler sürer.
- Geliştirme araçları (test, kapsama, lint): `pip install -r requirements-dev.txt`, sonra
  `pytest -q`, `pytest --cov=src/blink`, `ruff check .` ve `ruff format .`.

> **Linux notu:** MediaPipe `libEGL.so.1` ister. Masaüstü sistemlerde zaten vardır; minimal bir
> Linux'ta `sudo apt-get install libegl1 libgles2` gerekir. Windows ve macOS'ta gerekmez.
> `opencv-python` yerine `opencv-contrib-python` kullanılır, çünkü MediaPipe bu paketi zaten
> kurar; iki ayrı cv2 paketi aynı klasöre yazıp birbirini bozar. Başka bir projeden
> `opencv-python` kurulu kaldıysa `pip uninstall opencv-python` sonra
> `pip install --force-reinstall opencv-contrib-python` yapın.

## 3. Kullanım

### 3.1 Arayüz (Streamlit)

```bash
streamlit run app.py          # tarayıcıda http://localhost:8501 açılır
```

| Sekme | İçerik |
|---|---|
| 📷 **Canlı Kamera** | Tarayıcı kamerası (WebRTC). Göz konturu (açık: pembe, kapalı: koyu fuşya) ve görüntü üstünde küçük bir **EAR / Durum** kutusu, sağ panelde **büyük kırpma sayacı**, kırpma anında kenarlarda pembe parıltı, kalibrasyon sırasında görüntü üstünde **"Kameraya bakın, 3 sn"** geri sayımı, kırpma/dk, son kırpma süresi, son 10 sn'lik canlı EAR grafiği ve eşik çizgisi, uzun kapanmada **yorgunluk uyarısı**, isteğe bağlı **ifade filtresi**, kamera açılmazsa Türkçe yardım |
| 🎞️ **Video Analizi** | Video yükle (ya da Eyeblink8 örneği seç) → ilerleme çubuğu → kırpma tablosu, yakınlaştırılabilir EAR-zaman grafiği (tespitler ve etiketler işaretli), işaretli çıktı video, CSV/video indirme. Etiket CSV'si verilirse precision/recall/F1 |

Değerlendirme sonuçları bu README'nin 4. bölümünde ve `results/` klasöründedir; arayüz sade
tutulmak için yalnızca bu iki sekmeyi içerir.

**Kenar çubuğu** üç gruptadır. Her ayarın yanındaki (?) kısa bir açıklama gösterir.
- **Yöntem:** EAR / Haar, ifade filtresi.
- **Eşik ayarları:** eşik modu (kalibrasyon / sabit), eşik oranı, kalibrasyon süresi, sabit
  eşik, N, uzun kapanma uyarısı (varsayılan 0.40 s).
- **Kamera:** kamera kaynağı, aynalama, *Kalibrasyonu yeniden başlat* (eşik yeniden ölçülür,
  sayaç sıfırlanır), *Sayacı sıfırla*.

Ayarlar hem canlı kamerada hem video analizinde geçerlidir. Canlı kamerada kırpma sayısı tek bir
yerde, sağ paneldedir. Canlı kamera açıkken bir ayar değişince **sayaç korunur** ve yeni ayar hemen
uygulanır. Yalnızca **yöntem** (EAR / Haar) değişince sayaç sıfırlanır. Eşik modu *Kalibrasyon*'a
alınırsa kalibrasyon yeniden yapılır, sayaç yine korunur. Hangisinin olduğu sağ altta kısa bir
bildirimle söylenir.

Canlı kamerada yüz bulunamazsa görüntü üstünde ve panelde **"Yüzünüzü kameraya getirin"**, görüntü
çok karanlıksa **"Ortam çok karanlık"** yazar. Kameradan 3 saniye kare gelmezse (kablo çıktı, başka
uygulama kamerayı aldı) panelde **"Kameradan görüntü gelmiyor"** uyarısı çıkar. MediaPipe modeli
oturum başına bir kez yüklenir; sıfırlama, yeniden kalibrasyon ve ayar değişimi modeli yeniden
yüklemez.

**Görünüm.** Açık, pastel pembe bir tema kullanılır (`.streamlit/config.toml` + `app.py`'deki
`THEME_CSS`). Yazı rengi koyu mürdüm; zemine kontrastı ~12:1, açıklama yazılarında ~7:1, yani
projeksiyonda da okunur. Yazı tipi Nunito, Google Fonts'tan yüklenir; internet yoksa varsayılan
yazı tipine düşer. Uzun kapanma uyarısı mercan, "Sayılmadı" şeridi şeftali renklidir.

**Ardışık kapalı kare (N).** Göz en az N kare art arda kapalı görünüp açılırsa kırpma sayılır;
daha kısa kapanma titreme sayılıp atılır. 30 fps'de normal bir kırpmada göz 4–8 kare kapalı kaldığı
için N'yi 1–3 arasında değiştirmek sonucu az etkiler; 5 ve üstü hızlı kırpmaları kaçırmaya başlar.
Canlı panelde son kırpmanın kaç kare sürdüğü ve N yüzünden sayılmayan kapanmalar
(*N'den kısa, sayılmadı*) görünür; böyle bir kapanmada görüntüde şeftali renkli "Sayılmadı" şeridi çıkar.

**İfade filtresi (yalnızca canlı kamera, varsayılan kapalı).** Kenar çubuğundaki *İfade
filtresi* açılınca MediaPipe'ın ifade skorları kullanılır. Göz kapalı göründüğünde:

- **Gülümseme:** göz kapanmadan hemen önce ya da kapanırken `mouthSmile ≥ 0.5` ve göz tam
  kapanmadıysa (sadece kısıldıysa: normalize EAR ≥ 0.35) → kırpma sayılmaz.
- **Aşağı bakma:** göz yarı açık kaldıysa (normalize EAR ≥ 0.45) ve ya öncesinde aşağı bakış
  varsa (`eyeLookDown ≥ 0.3`) ya da bakış ≥ 0.4 s aşağıda tutulduysa → kırpma sayılmaz.
- Bu durumlar **yorgunluk uyarısı da vermez**. Göz gerçekten tam kapanırsa kırpma ve uyarı aynen
  çalışır. Görüntüde şeftali renkli "Sayılmadı" şeridi çıkar.

Kurallar `src/blink/expression.py` içinde.

**Filtrenin ölçümü (Eyeblink8, varsayılan dedektör, 408 kırpma, tolerans 0.2 s).** Filtrenin
eşikleri aynı 8 videoya bakılarak seçildiği için tüm veride ölçülen iyileşme iyimserdir. Dürüst
tahmin için eşikler **kişi-dışarıda-bırak (LOSO)** içinde yeniden seçildi: 5 eşiğin 960
kombinasyonu 3 kişide denenip en yüksek F1'i veren seçildi, dışarıda kalan 4. kişide ölçüldü
(`python scripts/evaluate_expression_filter.py`, çıktılar `results/expression_filter_*.csv`).

| Değerlendirme | Filtre | TP | FP | FN | Precision | Recall | **F1** |
|---|---|---:|---:|---:|---:|---:|---:|
| Tüm veri | kapalı | 385 | 58 | 23 | 0.869 | 0.944 | **0.905** |
| Tüm veri | açık, varsayılan eşikler (bu veride seçildi) | 380 | 18 | 28 | 0.955 | 0.931 | **0.943** |
| Tüm veri | açık, bu veride en iyi eşikler (iyimser üst sınır) | 384 | 20 | 24 | 0.950 | 0.941 | **0.946** |
| LOSO (4 kat) | kapalı | 385 | 58 | 23 | 0.869 | 0.944 | **0.905** |
| LOSO (4 kat) | açık, eşikler 3 kişide seçildi | 371 | 20 | 37 | 0.949 | 0.909 | **0.929** |

| Test kişisi | F1 filtre kapalı | F1 filtre açık (LOSO) | FP kapalı → açık | FN kapalı → açık |
|---|---:|---:|---:|---:|
| K1 | 0.881 | 0.942 | 29 → 10 | 4 → 5 |
| K2 | 0.884 | **0.817** | 5 → 1 | 16 → **29** |
| K3 | 0.946 | 0.966 | 7 → 4 | 1 → 1 |
| K4 | 0.922 | 0.970 | 17 → 5 | 2 → 2 |

**Sonuç:** LOSO'da F1 **0.905 → 0.929** (+0.024; tüm veride görünen +0.038'den küçük). Yanlış
alarm 58 → 20'ye iniyor, ama kaçırılan kırpma 23 → 37'ye çıkıyor (recall 0.944 → 0.909).
İyileşme kişiye göre değişiyor: 4 kişiden 3'ünde F1 artıyor, **K2'de düşüyor** (0.884 → 0.817).
Bu kişide yanlış alarm zaten azdı; başka kişilerde seçilen eşikler onun 13 gerçek kırpmasını daha
"ifade" sanıp siliyor. Katlarda seçilen eşikler de birbirinden farklı;
yani eşikler kişiden kişiye iyi taşınmıyor. Bu yüzden filtre **varsayılan olarak kapalı**
kalıyor. Bölüm 4'teki bütün sonuçlar filtre kapalıyken ölçüldü.

**Notlar**
- Algılama mantığı arayüzde tekrar yazılmadı. Canlı kamera ve video analizi
  `blink.pipeline.BlinkPipeline` / `analyze_video` kullanır; komut satırı scriptleriyle aynı koddur.
- Tarayıcı kamerası yalnızca `localhost` ya da HTTPS üzerinden açılır (tarayıcı güvenlik kuralı).
  Uygulama başka bir makinede çalışıyorsa bağlantı için STUN sunucusu kullanılır (varsayılan:
  Google STUN; `BLINK_STUN=""` ile kapatılır, `BLINK_STUN="stun:..."` ile değiştirilir).
- WebRTC bağlanamazsa kenar çubuğundan **Bilgisayar kamerası (yedek)** seçilebilir. Bu yedek yol,
  uygulamanın çalıştığı bilgisayarın kamerasını OpenCV döngüsü + `st.image` ile gösterir.
- Kamera yoksa, izin verilmezse, yüz bulunamazsa, video bozuksa ya da etiket CSV'si hatalıysa
  uygulama çökmez; Türkçe açıklayıcı mesaj gösterir. Etiket CSV'sinde virgül ya da noktalı virgül
  (Türkçe Excel) kabul edilir; hatalı satır numarasıyla bildirilir (`src/blink/labels.py`).

#### Ekran görüntüleri

**Canlı Kamera** (sahte kamera olarak Eyeblink8 videosu verilerek alındı; kırpma anı: kenarlarda pembe parıltı, sayaç kartı fuşyaya döner):

![Canlı kamera](docs/screenshots/1_canli_kamera.png)

Yorgunluk uyarısı anı. Burada kişi **gülümsüyor** ve gözleri kısılıyor; EAR eşiğin altına indiği
için uyarı tetikleniyor. Bu, Bölüm 5'teki "yüz ifadesi" kısıtının canlı bir örneğidir:

![Yorgunluk uyarısı](docs/screenshots/1b_yorgunluk_uyarisi.png)

**Video Analizi** (Eyeblink8 eb8_09, varsayılan ayar, etiketlerle karşılaştırma: TP 40, FP 1, FN 1,
F1 0.976; `scripts/run_video.py` ile aynı sonuç):

![Video analizi](docs/screenshots/2_video_analizi.png)

### 3.2 Komut satırı

```bash
# Webcam (q: çıkış, r: sıfırla). İlk 3 s kameraya normal bakın.
python scripts/run_webcam.py
python scripts/run_webcam.py --camera 1 --consec-frames 3 --threshold-ratio 0.75

# Video dosyası -> results/videos/<ad>/{blinks.csv, frame_ear.csv, summary.txt, annotated.mp4}
python scripts/run_video.py data/eyeblink8/1/26122013_223310_cam.avi --save-video
python scripts/run_video.py video.mp4 --method Haar          # baseline ile

# Tüm veri setinde değerlendirme -> results/
python scripts/evaluate.py --workers 4

# Yanlış alarm / kaçırma analizi -> results/error_analysis/
python scripts/analyze_errors.py

# İfade filtresi: tüm veri + LOSO ölçümü -> results/expression_filter_*.csv
python scripts/evaluate_expression_filter.py

# Göz indekslerini doğrulama -> results/index_check/
python scripts/verify_eye_indices.py

# Yöntem şeması görseli -> assets/eye_schema.png
python scripts/make_method_figures.py

# Testler, kapsama ve lint (önce: pip install -r requirements-dev.txt)
pytest -q
pytest --cov=src/blink --cov-report=term-missing
ruff check . && ruff format --check .
```

Tüm parametreler `src/blink/config.py` içindedir ve komut satırından değiştirilebilir
(`--threshold-mode {calibrated,fixed}`, `--fixed-threshold`, `--threshold-ratio`,
`--calib-seconds`, `--consec-frames`, `--long-closure-s`, `--max-missing-s`, …).
Tam liste: `python scripts/run_video.py -h`.

**Çıktı formatları**

- `blinks.csv`: `blink_id, start_frame, end_frame, start_time, end_time, duration, long_closure`
- `frame_ear.csv`: `frame, time, face_found, ear_left, ear_right, ear, signal, state, threshold`
  (`signal`: seçilen yöntemin sinyali; EAR ya da Haar skoru)
- Etiket CSV'si (`data/labels/<video>.csv`): `blink_id, start_frame, end_frame, full_closure`.
  Arayüze yüklenen etiket dosyasında `start_frame` ve `end_frame` zorunludur (0'dan başlayan kare
  numarası, `end_frame` dahil).

## 4. Veri seti ve sonuçlar

### Veri seti: Eyeblink8

- **Kaynak:** https://www.blinkingmatters.com/research (doğrudan zip:
  `https://www.blinkingmatters.com/files/upload/research/eyeblink8.zip`, ~313 MB)
- 4 kişi, 8 video, 640×480 @ 30 fps, toplam 71 356 kare (~40 dk), ev ortamı, kişiler
  kameraya bakıp doğal davranıyor (konuşma, gülümseme, aşağı bakma var). Bir videoda gözlük var.
- **Video–kişi eşlemesi.** Veri setinde kişi bilgisi dosya olarak verilmiyor. Eşleme videolara
  bakılarak yapıldı: aynı kişi, aynı kıyafet, aynı oda ve dosya adındaki aynı kayıt oturumu
  (tarih/saat). Her kişinin **2 videosu** var:

  | Kişi | Videolar (klasör) | Kayıt oturumu | Not |
  |---|---|---|---|
  | K1 | eb8_01 (1), eb8_02 (2) | 26.12.2013 22:33 / 22:45 | kırmızı koltuk, içecek içiyor |
  | K2 | eb8_03 (3), eb8_04 (4) | 26.12.2013 23:01 / 23:06 | erkek, turuncu arka plan |
  | K3 | eb8_08 (8), eb8_09 (9) | 27.12.2013 15:16 / 15:24 | açık renk duvar |
  | K4 | eb8_10 (10), eb8_11 (11) | 27.12.2013 15:39 / 15:45 | eb8_11'de gözlük |

  Eşleme `scripts/convert_labels.py` içinde (`SUBJECTS`) ve `data/labels/index.csv`'nin
  `subject` sütununda. Makalenin tez sürümü de veri setini "4 kişiye ait 8 video" olarak tanımlar.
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
- **Neden çapraz doğrulama:** "En iyi ayar" aynı veride seçilirse sonuç iyimser olur. İki tür
  yapıldı:
  - **Video-dışarıda-bırak (LOVO, 8 kat):** ayar 7 videoda seçilir, 8. videoda ölçülür. Ancak
    test videosunun sahibinin **diğer videosu eğitimde kalır**; kişiye özgü göz yapısı ayar
    seçimine sızar.
  - **Kişi-dışarıda-bırak (LOSO, 4 kat):** ayar 3 kişinin 6 videosunda seçilir, 4. kişinin iki
    videosunda ölçülür. Bu sızıntı yoktur; **hiç görülmemiş bir kullanıcıdaki başarının en dürüst
    tahmini budur** ve ana genelleme sonucu olarak bunu kullanıyoruz.
  - Her iki türde de seçim yalnızca eğitim katlarında F1'e göre yapılır (eşitlikte küçük N).
- Landmark çıkarımı bir kez yapılır (`results/cache/`), eşik ve N taraması bu önbellekle hızlı çalışır.

### 4.1 Göz indekslerinin doğrulanması

| Kontrol | Sonuç |
|---|---|
| İndeksler resmi MediaPipe göz konturlarında | ✔ (sol ve sağ) |
| Geometrik sıra (p2,p3 üstte, p2–p6 / p3–p5 karşılıklı, p1,p4 yatay uçlarda) | 1420 / 1420 kare ✔ |
| p1/p4 ile Eyeblink8'de **elle işaretlenmiş** göz köşeleri arası mesafe | ort. **1.78 px** (göz genişliği ≈ 26 px, %6.8) |

### 4.2 Ana sonuç: EAR ve Haar karşılaştırması (408 kırpma, tüm veri)

| Yöntem | Ayar | TP | FP | FN | Precision | Recall | **F1** |
|---|---|---|---|---|---|---|---|
| **EAR, kalibre eşik (varsayılan)** | oran 0.70, N=2, 3 s kalibrasyon | 385 | 58 | 23 | 0.869 | 0.944 | **0.905** |
| EAR, kalibre eşik (en iyi) | oran 0.55, N=1 | 375 | 32 | 33 | 0.921 | 0.919 | 0.920 |
| EAR, sabit eşik (en iyi) | eşik 0.16, N=2 | 378 | 33 | 30 | 0.920 | 0.926 | 0.923 |
| Haar Cascade (en iyi) | N=3 | 220 | 730 | 188 | 0.232 | 0.539 | 0.324 |

"En iyi" satırlar ayarın aynı veride seçildiği iyimser sonuçlardır; genelleme için 4.3'e bakın.

**Haar, N'ye göre** (aynı durum makinesi): N=1 → F1 0.205 (2428 FP), N=2 → 0.299, N=3 → 0.324, N=4 → 0.316.

![F1 ısı haritası](results/figures/f1_heatmap.png)
![video bazında](results/figures/ear_vs_haar_per_video.png)

### 4.3 Çapraz doğrulama: LOVO ve LOSO

Her katta ayar (oran ya da eşik, ve N) yalnızca eğitim katlarında seçilir, test katında ölçülür.
TP/FP/FN katlar boyunca toplanır. "En kötü kat" tek bir test videosu (LOVO) ya da tek bir test
kişisinin iki videosudur (LOSO).

**Video-dışarıda-bırak (LOVO, 8 kat)**

| Yöntem | TP | FP | FN | Precision | Recall | **F1** | En kötü video F1 |
|---|---|---|---|---|---|---|---|
| EAR, kalibre eşik | 377 | 52 | 31 | 0.879 | 0.924 | **0.901** | 0.722 (eb8_01) |
| EAR, sabit eşik | 378 | 37 | 30 | 0.911 | 0.926 | **0.919** | 0.815 (eb8_01) |
| Haar Cascade | 191 | 719 | 217 | 0.210 | 0.468 | **0.290** | 0.109 |

**Kişi-dışarıda-bırak (LOSO, 4 kat)**

| Yöntem | TP | FP | FN | Precision | Recall | **F1** | En kötü kişi F1 |
|---|---|---|---|---|---|---|---|
| EAR, kalibre eşik | 369 | 50 | 39 | 0.881 | 0.904 | **0.892** | **0.795** (K2) |
| EAR, sabit eşik | 357 | 33 | 51 | 0.915 | 0.875 | **0.895** | 0.720 (K2) |
| Haar Cascade | 184 | 661 | 224 | 0.218 | 0.451 | **0.294** | 0.237 |

Yarım kırpmalar hariç (388 kırpma): LOSO F1 kalibre 0.913, sabit 0.914, Haar 0.283.
Katlarda seçilen ayarlar ve kat bazında sonuçlar: `results/cv_results.csv`, `results/cv_folds.csv`.

**Gözlemler**
- Sabit eşiğin F1'i LOVO'dan LOSO'ya **0.919 → 0.895** düşüyor. LOVO'da test kişisinin öbür
  videosu eğitimde olduğu için sabit eşik o kişinin göz açıklığına göre seçilebiliyordu; LOSO bunu
  engelliyor. Kalibre eşik daha az düşüyor (0.901 → 0.892), çünkü kişiye uyumu ayar seçimi yerine
  kalibrasyon sağlıyor. LOSO'da ikisi birbirine yakın (0.892 / 0.895).
- **En kötü kişide** kalibre eşik sabit eşikten iyi (0.795'e karşı 0.720). Sabit eşik ortalamada
  biraz önde, ama göz açıklığı diğerlerinden farklı olan kişide daha çok düşüyor.
- Haar her iki protokolde de ~0.29. Sorun ayar seçimi değil, sinyalin kendisi.

### 4.4 Varsayılan ayar ve neden seçildi

Varsayılan: **kalibre eşik, oran 0.70, N=2, 3 s kalibrasyon.** Gerekçe:

1. **Kalibre mod.** Uygulama Eyeblink8'deki 4 kişi için değil, **yeni kullanıcılar** için.
   LOSO'da kalibre mod en kötü kişide daha sağlam (0.795'e karşı 0.720), LOVO→LOSO geçişinde
   daha az kaybediyor. Eyeblink8'deki 4 kişinin açık göz EAR'ı birbirine yakın
   (0.22–0.31); göz yapısı daha farklı bir kullanıcıda sabit eşiğin dezavantajı büyür. Sabit eşik
   kişinin açık göz EAR'ına yakın ya da üstündeyse göz hep "kapalı" görünür ve hiç kırpma sayılmaz
   (`tests/test_detector.py::test_calibration_adapts_to_small_eyes`: açık göz EAR'ı 0.18, sabit
   eşik 0.21 → 0 kırpma; kalibre eşik → 1 kırpma).
2. **Oran 0.70.** Kural: N=2 sabitken **en kötü kişinin F1'ini en yükseğe çıkaran oran**
   (`results/subject_robustness.csv`). Ortalamayı değil en kötü kişiyi korumak, yeni kullanıcıda
   kötü sürprizi azaltır.

   | Oran (N=2) | Genel F1 | K1 | K2 | K3 | K4 | En kötü kişi |
   |---|---|---|---|---|---|---|
   | 0.55 | 0.912 | 0.934 | 0.795 | 0.951 | 0.948 | 0.795 |
   | 0.60 | 0.911 | 0.895 | 0.849 | 0.972 | 0.937 | 0.849 |
   | 0.65 (eski varsayılan) | 0.914 | 0.882 | 0.856 | 0.972 | 0.957 | 0.856 |
   | **0.70** | **0.905** | 0.881 | 0.884 | 0.946 | 0.922 | **0.881** |
   | 0.75 | 0.890 | 0.843 | 0.909 | 0.934 | 0.904 | 0.843 |
   | 0.80 | 0.846 | 0.768 | 0.912 | 0.940 | 0.836 | 0.768 |

   Genel F1 0.55–0.70 arasında birbirine yakın (0.905–0.914), ama kişiler zıt yönde çekiyor: K2'nin
   kırpmaları sığ (düşük oranda kaçıyor), K1'de aşağı bakma ve gülümseme çok (yüksek oranda yanlış
   alarm artıyor). 0.70 ikisinin dengelendiği nokta.

3. **N=2.** N=1 bu veride neredeyse aynı genel F1'i veriyor (0.70/N=1: 0.904), ama canlı webcam'de tek
   karelik landmark titremesi kırpma sayılmasın diye 2 ardışık kare istenir.
4. **3 s kalibrasyon.** Kullanım kolaylığı için. Daha uzun kalibrasyon tüm veride F1'i biraz
   artırıyor (0.905 → 0.916), ama LOSO'da belirgin bir fark yok (tablo aşağıda); kullanıcıyı 10 s
   bekletmeye değmiyor.

| Kalibrasyon | Varsayılan ayar F1 (tüm veri) | LOVO F1 | LOSO F1 | LOSO en kötü kişi |
|---|---|---|---|---|
| 3 s | 0.905 | 0.901 | 0.892 | 0.795 |
| 5 s | 0.907 | 0.889 | 0.893 | 0.828 |
| 10 s | 0.916 | 0.904 | 0.888 | 0.790 |

> **Dürüstlük notu:** 0.70 oranı tüm 8 video kullanılarak seçildi; bu yüzden 0.905'lik genel F1
> iyimserdir. Seçim sürecinin görülmemiş bir kişideki dürüst tahmini **LOSO F1 = 0.892**'dir.

### 4.5 Soukupová & Čech (2016) ile karşılaştırma

EAR yöntemini öneren çalışmanın Eyeblink8 sonuçlarıyla karşılaştırma:

| Yöntem | Landmark | Precision | Recall | F1 | Not |
|---|---|---|---|---|---|
| Soukupová, EAR eşikleme | Intraface | 0.779 | 0.779 | 0.779 | eşik 0.08, test verisinde en iyi F1 noktası |
| Soukupová, EAR SVM | Intraface | 0.943 | 0.962 | **0.952** | ±6 karelik EAR penceresi, başka veri setlerinde (ZJU + Silesian) eğitilmiş |
| **Bizim**, EAR sabit eşik, N=1 | MediaPipe | 0.893 | 0.919 | **0.906** | eşik 0.16, test verisinde en iyi F1 noktası (makaledeki eşiklemenin karşılığı) |
| **Bizim**, varsayılan (kalibre 0.70, N=2) | MediaPipe | 0.858 | 0.931 | 0.893 | ayar bu protokole göre seçilmedi |

Bizim satırlarımız **makalenin protokolüyle** yeniden hesaplandı (`policy=paper`,
`blink.metrics.match_blinks_iou`): IoU'su 0.2'nin üzerindeki (tespit, etiket) çiftleri IoU'ya göre
birebir eşleştirilir. Aynı ayarlar bizim ±0.2 s toleranslı protokolümüzde F1 0.918 ve 0.905 veriyor.

**Sayıların kaynağı ve doğrulama**
- Makale sayıları **Soukupová'nın tezi / teknik raporu** CTU-CMP-2016-05, **Tablo 5.1**, Eyeblink8
  sütunlarından alındı (thr.: P 77.9, R 77.9, eşik 0.08; SVM: P 94.3, R 96.2, eşik 0.2). F1 bu
  P/R'den hesaplandı. Tez bu deneylerde yalnızca Intraface landmark'larını kullandığını belirtir
  (Bölüm 5.2). Tablodaki HMM sonucu (P 92.1, R 85.5) tezin kendi yeni yöntemi olduğu için
  tabloya alınmadı.
- CVWW 2016 makalesi Eyeblink8 sonuçlarını **yalnızca grafik** (Şekil 8b, precision-recall
  eğrisi) olarak verir. Grafikten değer okumak güvenilir olmadığı için o şekilden **sayı
  alınmadı**.
- Protokol de tezden: Bölüm 5.2'de IoU > %20, IoU'ya göre birebir eşleştirme (Fogelton &
  Benesova'yı izleyerek). CVWW makalesinde tarif edilen protokol farklıdır (kesişim + uzun tespit
  cezası). Tablo 5.1'in sayıları tezin protokolüyle hesaplandığı için kıyasta o kullanıldı.

**Neden yalnızca açıklayıcı** (tezin kendi ifadesiyle de: *"the comparison … is only illustrative"*):
- **Etiket sayısı farklı:** tez Eyeblink8'de 394 kırpma sayar (Tablo 5.2), biz 408 kırpma
  çıkardık (yarım kırpmalar dahil; tez de yarım kırpmaları tam kırpma sayar).
- **Landmark farklı:** Intraface ve MediaPipe'ın EAR ölçekleri farklı (onların en iyi eşiği 0.08,
  bizimki 0.16), bu yüzden eşik değerleri karşılaştırılamaz.
- **Eşik test verisinde seçildi:** hem makalenin eşikleme satırı hem bizim N=1 satırımız iyimserdir.
  Bizim dürüst tahminimiz LOSO F1 = 0.892'dir (Bölüm 4.3).
- **Etiketsiz bölgeler:** biz etiketlemenin başlamadığı ilk 59–89 kareyi değerlendirme dışı
  bıraktık; tezin bunu nasıl yaptığı belli değil.

**Yorum:** Aynı protokolde basit EAR eşiklemesi, makaledeki eşiklemeden belirgin biçimde iyi
(0.906'ya karşı 0.779). Farkın en olası nedeni MediaPipe'ın daha kararlı göz noktaları ve 3D yüz
ağıdır; ancak bunu tek değişkenle kanıtlayan bir deney yapmadık. Makalenin **SVM'i hâlâ daha iyi**
(0.952). SVM, tek kare yerine 13 karelik EAR örüntüsüne bakıyor; aşağı bakma ve gülümseme gibi
yavaş EAR düşüşlerini hızlı kırpmadan ayırabiliyor. Bizim FP'lerimizin %88'i tam olarak bu iki
durumdan geliyor (Bölüm 4.6); bu, bir sonraki adım için en net iyileştirme yönü.

### 4.6 Yanlış alarm ve kaçırma analizi

`python scripts/analyze_errors.py` varsayılan ayarın (kalibre 0.70, N=2) bütün hatalarını tek tek
sınıflandırır ve örnek kareleri `results/error_analysis/` altına kaydeder. Neden ataması MediaPipe
FaceLandmarker'ın **blendshape** skorlarıyla otomatik yapılır (aynı model, `output_face_blendshapes`).

**Kurallar** (sırayla, ilk uyan):

| Tür | Neden | Kural (skorlar alarm penceresindeki en yüksek değer; normalize EAR = EAR / kişinin açık göz EAR'ı) |
|---|---|---|
| FP | Gülümseme | `mouthSmile ≥ 0.5` |
| FP | Aşağı bakma | `eyeLookDown ≥ 0.3` ve normalize EAR ≥ 0.35 (göz gerçekten kapanmamış) |
| FP | Uzun kapanma | göz gerçekten kapandı (normalize EAR < 0.35), ≥ 0.4 s, etiket yok (bu veride 0) |
| FP | Etiket kayması | göz gerçekten kapandı, 0.5 s içinde bir etiket var (bu veride 0) |
| FP | Diğer | hiçbiri |
| FN | EAR eşiğe inmedi | kırpma boyunca en düşük EAR eşiğin üstünde (yarım/sığ kırpma) |
| FN | N kareden kısa | eşiğin altına indi ama N=2 kareden az |
| FN | Yüz bulunamadı | kırpma boyunca yüz yok (bu veride 0) |
| FN | Diğer (eşleştirme) | EAR N kare eşik altında kaldı ama tespit bu etiketle eşleşmedi (ör. yakın iki kırpma tek tespit oldu) |

**Sonuç** (408 etiket, 443 tespit):

| Tür | Neden | Adet | Oran |
|---|---|---|---|
| FP (58) | **Gülümseme** | 27 | 46.6 % |
| FP | **Aşağı bakma** | 24 | 41.4 % |
| FP | Diğer | 7 | 12.1 % |
| FN (23) | EAR eşiğe inmedi | 16 | 69.6 % |
| FN | Diğer (eşleştirme) | 4 | 17.4 % |
| FN | N kareden kısa | 3 | 13.0 % |

Video bazında FP/FN: eb8_01 22/2 · eb8_02 7/2 · eb8_03 5/11 · eb8_04 0/5 · eb8_08 6/0 ·
eb8_09 1/1 · eb8_10 11/1 · eb8_11 6/1. FP'lerin %38'i tek videoda (eb8_01: içecek içme, aşağı
bakma), FN'lerin %70'i tek kişide (K2: sığ kırpmalar).

**Gülümseme** — her örnekte sol kare 1.5 s önceki normal hâl, sağ kare alarm anı. Yanaklar
yükselip alt göz kapağını yukarı itiyor; göz kısılıyor ve EAR eşiğin altına iniyor (mouthSmile ≈ 0.95):

![Gülümseme yanlış alarmları](results/error_analysis/fp_gulumseme.png)

**Aşağı bakma** — üst kapak iner, göz açık olduğu hâlde EAR düşer (eyeLookDown 0.5–0.8). Bu
grupta içecek içerken ve eli gözün yanına götürürken oluşan alarmlar da var; bunlarda da bakış
aşağı iniyor ve yüzün bir kısmı kapanıyor:

![Aşağı bakma yanlış alarmları](results/error_analysis/fp_asagi_bakma.png)

Kalan FP'ler (diğer): çoğu kısa süreli göz kısma ya da hafif başı eğme:

![Diğer yanlış alarmlar](results/error_analysis/fp_diger.png)

**Kaçırılan kırpmalar** (en kapalı kare): sığ kırpmalarda göz yarı kapalı kalıyor ve EAR eşiğe
inmiyor; bazılarında el gözü kapatıyor:

![Kaçırılan kırpmalar](results/error_analysis/fn_ornekler.png)

Tüm liste: `results/error_analysis/fp_list.csv`, `fn_list.csv` (video, kare aralığı, en düşük
EAR, normalize EAR, mouthSmile, eyeLookDown, en yakın etiket, kategori) ve `summary.csv`.

**Ne yapılabilir:** (1) `mouthSmile` yüksekken eşiği düşürmek ya da alarmı bastırmak;
(2) `eyeLookDown` yüksek ve EAR yavaş düşüyorsa alarmı bastırmak; (3) makaledeki gibi
EAR'ın zaman örüntüsüne bakan bir sınıflandırıcı (kırpma ~100–400 ms'de hızlı iner ve kalkar;
aşağı bakma ve gülümseme daha yavaş ve uzun). Bunlar değerlendirme verisiyle ayar seçmeyi
gerektirdiği için LOSO içinde yapılmalı; bu projede uygulanmadı.

### 4.7 EAR–zaman grafiği

Turuncu bantlar etiketli kırpmalar, yeşil çubuklar tespitler, kırmızı kesikli çizgi kalibre eşik.
Alt panel: aynı aralıkta Haar'ın gördüğü göz sayısı.

![EAR-zaman](results/figures/ear_time_eb8_01.png)

Tüm videolar için: `results/figures/ear_time_eb8_*.png`.

![EAR dağılımı](results/figures/ear_distribution.png)

Açık göz kareleri ile her kırpmadaki en düşük EAR, kişinin açık göz değerine bölününce net ayrışıyor:
kırpmalar ~0.2'de, açık göz ~1.0'da toplanıyor. Çakışma 0.6–0.85 arasında (yarım kırpmalar). Bu,
eşik oranının neden 0.55–0.70 arasında en iyi sonucu verdiğini açıklıyor.

### 4.8 Yorum

1. **EAR, Haar'dan çok daha iyi (LOVO F1 ≈ 0.90–0.92'ye karşı 0.29).** Haar'ın göz kaskadı açık
   gözü de sık sık kaçırıyor (EAR-zaman grafiğinin alt paneli: göz açıkken bile uzun "0 göz"
   bölümleri var). Bu yüzden "göz yok = kapalı" kuralı yüzlerce FP üretiyor. N'yi artırmak FP'yi
   azaltıyor ama gerçek kırpmaları da kaçırıyor. EAR ise sürekli bir geometrik ölçü olduğu için
   kırpmada keskin ve tutarlı bir düşüş veriyor.
2. **Kalibrasyon penceresi kritik.** İki videoda (eb8_02, eb8_04) ilk 43–59 karede yüz
   görünmüyor. Kalibrasyon süresi eskiden videonun başında başlıyordu; bu videolarda eşik yalnızca
   ~10 kareyle hesaplanıyordu (eb8_04'te açık göz EAR'ı tüm videoya göre %37 düşük). Süre artık
   yüzün ilk görüldüğü anda başlıyor. Bu düzeltmeyle varsayılan ayarın F1'i değişmedi (0.905;
   TP/FP/FN 383/55/25 → 385/58/23), LOSO F1 0.875 → 0.892, LOVO 0.879 → 0.901 oldu. eb8_04'te
   ilk 3 s'de kişi hâlâ kameraya tam bakmıyor ve ölçüm %24 düşük. Canlı kullanımda kullanıcıya
   kalibrasyon sırasında kameraya bakması söylenir ve *Kalibrasyonu yeniden başlat* düğmesi vardır.
3. **LOVO iyimser, LOSO dürüst.** Aynı kişinin iki videosu olduğundan LOVO'da kişiye özgü bilgi
   ayar seçimine sızıyor; sabit eşik bundan en çok yararlanan yöntem (LOVO 0.919 → LOSO 0.895).
   Kalibre eşik kişiye uyumu kalibrasyonla sağladığı için daha az düşüyor (0.901 → 0.892) ve en
   kötü kişide daha sağlam. Varsayılan bu yüzden kalibre (Bölüm 4.4).
4. **Hataların çoğu ifade ve bakış kaynaklı:** FP'lerin %88'i gülümseme ve aşağı bakma;
   FN'lerin %70'i EAR'ın eşiğe hiç inmediği sığ kırpmalar (Bölüm 4.6).

Tüm sayılar: `results/results.md`, `results/eval_grid.csv`, `results/cv_results.csv`,
`results/cv_folds.csv`, `results/subject_robustness.csv`, `results/paper_comparison.csv`,
`results/per_video_best.csv`, `results/calib_sensitivity.csv`, `results/error_analysis/`.

## 5. Bilinen kısıtlar

- **Bakış yönü:** aşağı bakmak EAR'ı kırpmaya benzer şekilde düşürür (FP'lerin %41'i). Baş pozu
  (pitch) bu veride neredeyse değişmiyor; `eyeLookDown` blendshape'i daha iyi bir ipucu (4.6).
- **Yüz ifadesi:** gülümseme ve göz kısma EAR'ı düşürür (FP'lerin %47'si). İfade filtresi bunu
  azaltır ama kaçırılan kırpmayı artırır ve bir kişide kötüleştirir (Bölüm 3.1); varsayılan kapalı.
- **Yarım kırpmalar:** göz tam kapanmazsa EAR eşiğin altına inmeyebilir.
- **Kalibrasyon varsayımı:** ilk saniyelerde kişinin gözü açık olmalı ve kameraya bakmalı.
- **Kare hızı:** 30 fps'de bir kırpmanın kapalı kısmı 2–4 karedir; 15 fps'lik bir webcam'de bu
  1–2 kareye iner ve N=2 hızlı kırpmaları kaçırabilir (N=1 deneyin). 15 fps yalnızca sentetik
  EAR dizisiyle test edildi, gerçek 15 fps kamerayla ölçülmedi.
- **Tek yüz:** MediaPipe `num_faces=1` ile çalışır; kadrajda iki kişi varsa yalnızca birinin
  gözleri izlenir (hangisi olacağı modele bağlı). Video analizi de tek kişi varsayar.
- **Karanlık ortam:** loş ışıkta yüz bulunamayabilir; uygulama bunu "Ortam çok karanlık" diye
  söyler ama algılamayı iyileştirmez. Karanlık eşiği (ortalama parlaklık < 40/255) ölçümle değil
  sezgiyle seçildi.
- **Veri seti küçük:** 4 kişi (her kişiden 2 video), ev ortamı, çoğunlukla gözlüksüz. LOSO yalnızca
  4 kat; en kötü kişi F1'i tek kişiye bağlı ve gürültülü. Varsayılan oran da bu 4 kişiyle seçildi.
  Farklı ışık, gözlük ve etnik köken için genelleme ölçülmedi.
- **Video–kişi eşlemesi** görsel olarak yapıldı (veri setinde kişi bilgisi yok). Kıyafet, oda ve
  kayıt oturumu net olduğu için hata olasılığı düşük, ama resmî bir kaynakla doğrulanmadı.
- **Gerçek kamera ve Windows ile test:** geliştirme ortamında (Linux) fiziksel kamera ve Windows
  yoktu. Arayüzün canlı sekmesi Chromium'un sahte kamerasına Eyeblink8 videosu verilerek uçtan uca
  test edildi. `scripts/run_webcam.py` (OpenCV penceresi), `run.bat` ve Türkçe karakterli Windows
  klasör yolları gerçek bir Windows makinede denenmedi; Türkçe karakterli yollar yalnızca Linux'ta
  test edildi (Windows için kısa yol yedeği kodda var).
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
  metrics.py        toleranslı birebir eşleştirme, P/R/F1; makale (IoU > 0.2) protokolü
  video.py          kare işleme, H.264 video yazımı, ekran çizimi
  pipeline.py       BlinkPipeline (canlı) + analyze_video (dosya); arayüz ve scriptler ortak kullanır
  expression.py     ifade filtresi (gülümseme / aşağı bakma), yalnızca canlı kamerada
  labels.py         yüklenen etiket CSV'sinin okunması ve doğrulanması
app.py              Streamlit arayüzü (2 sekme: Canlı Kamera, Video Analizi)
.streamlit/         tema (pembe palet, yazı tipi)
run.bat, run.sh     tek komutla kurulum + başlatma (Windows / macOS-Linux)
requirements.txt    çalışma paketleri (alt/üst sürüm sınırlı); requirements-dev.txt: pytest, ruff
pyproject.toml      pytest ve ruff ayarları
scripts/
  download_model.py, download_dataset.py, convert_labels.py,
  run_webcam.py, run_video.py, evaluate.py (grid, LOVO, LOSO, makale kıyası),
  analyze_errors.py (yanlış alarm / kaçırma analizi), evaluate_expression_filter.py
  (ifade filtresi, LOSO), verify_eye_indices.py, make_method_figures.py
assets/             yöntem şeması görseli
docs/screenshots/   arayüz ekran görüntüleri
tests/              pytest: EAR, durum makinesi, kalibrasyon, eşleştirme, ifade filtresi, etiket
                    CSV'si, kenar durumlar, video okuma/yazma, gerçek modelle uçtan uca (model ve
                    veri yoksa atlanır), canlı sayaç senkronu, arayüz (Streamlit AppTest)
data/               veri seti (git'e eklenmez)
results/            değerlendirme tabloları ve grafikler
  results.md, eval_grid.csv, best_settings.csv, cv_results.csv, cv_folds.csv,
  subject_robustness.csv, paper_comparison.csv, calib_sensitivity.csv, per_video_best.csv,
  figures/, index_check/, error_analysis/
```

## Kaynaklar

- T. Soukupová, J. Čech. *Real-Time Eye Blink Detection using Facial Landmarks.*
  21st Computer Vision Winter Workshop (CVWW), 2016.
  https://vision.fe.uni-lj.si/cvww2016/proceedings/papers/05.pdf
- T. Soukupová. *Eye Blink Detection Using Facial Landmarks.* Diploma thesis / Research Report
  CTU-CMP-2016-05, Czech Technical University in Prague, 2016. — **karşılaştırma sayıları (Tablo 5.1)**
  https://cmp.felk.cvut.cz/ftp/articles/cech/Soukupova-TR-2016-05.pdf
- T. Drutarovsky, A. Fogelton. *Eye Blink Detection Using Variance of Motion Vectors.*
  ECCV Workshops (CVVR), 2014. — **Eyeblink8 veri seti**
- A. Fogelton, W. Benesova. *Eye blink detection based on motion vectors analysis.*
  Computer Vision and Image Understanding, 148:23–33, 2016.
- MediaPipe Face Landmarker: https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker
- P. Viola, M. Jones. *Rapid Object Detection using a Boosted Cascade of Simple Features.* CVPR 2001.
