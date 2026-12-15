# Olası sorular ve kısa cevaplar

Sunumda hocanın sorabileceği sorular. Cevaplar sesli söylenecek kadar kısa. Bütün sayılar
`results/` altındaki CSV'lerden ve README'den alındı. Köşeli parantezdeki numaralar sunumun
ayrı EK dosyasının (ek_slaytlar) EK 10 slaytındaki kaynakçayı gösterir. Her sorunun ayrıntılı tablosu EK dosyasının ilk sayfasındaki listede.

---

## 1. "Neden?" soruları

**1. Neden göz kırpma?**
Kırpma istemsiz bir davranış. Kameradan, kişiye bir şey takmadan ölçülebiliyor. Yorgunluk
(PERCLOS [1]), engelli iletişimi [2], ekran kullanımı [3] ve canlılık testi [4] gibi alanlarda
kullanılıyor.

**2. Neden EAR?**
Tek bir sayı ve eğitim gerektirmiyor. Oran olduğu için kameraya uzaklıktan etkilenmiyor: bütün
uzaklıklar aynı katsayıyla büyüyor, oran aynı kalıyor. Soukupová ve Čech [9] bu ölçüyü bu iş için
önerdi.

**3. Neden MediaPipe, dlib değil?**
MediaPipe tek pip paketiyle kuruluyor ve normal işlemcide gerçek zamanlı çalışıyor. dlib'in
Windows'ta kurulumu derleme istiyor ve göz başına yine 6 nokta veriyor. MediaPipe ayrıca ifade
(blendshape) skorlarını da veriyor; ifade filtresi bunları kullanıyor.

**4. Neden HOG + SVM ile yüz bulmadınız?**
HOG [15] yalnızca yüz kutusunu bulur. Bize göz kapağının konumu lazım, yani yüz noktaları
gerekiyor. HOG'dan sonra yine ayrı bir nokta modeli gerekirdi (dlib bunu böyle yapar [14]).

**5. Neden Haar kaskadını ana yöntem yapmadınız?**
Haar göz kutusu verir; kapalı gözü çoğunlukla bulamaz. Biz "göz yok = kapalı" kuralıyla
denedik. En iyi ayarında F1 0,324 çıktı; EAR'da bu değer 0,905. N=1'de 2428 yanlış alarm verdi.

**6. Neden göz başına 6 nokta?**
EAR'ın tanımı bunu istiyor: 2 köşe, üst kapaktan 2, alt kapaktan 2 nokta [9]. Daha fazla nokta
formülü değiştirir ve makaleyle kıyaslamayı bozar.

**7. Neden kalibrasyon? Sabit eşik yetmez mi?**
Açık göz EAR'ı kişiden kişiye değişiyor; bizim veride 0,22 ile 0,31 arası. Küçük gözlü bir
testte açık göz EAR'ı 0,18 idi: sabit 0,21 eşik 0 kırpma saydı, kalibre eşik saydı.

**8. Neden 3 saniye kalibrasyon?**
10 saniye tüm veride F1'i 0,905'ten 0,916'ya çıkarıyor. Ama kişi dışarıda bırakıldığında (LOSO)
artırmıyor: 0,892'den 0,888'e iniyor. Üstelik ilk sonucu geciktiriyor.

**9. Neden oran 0,70?**
Ortalamaya değil en kötü kişiye bakarak seçtik. 0,70'te en kötü kişinin F1'i 0,881 ve bu en yüksek
değer; 0,55'te 0,795. Genel F1 0,65'te biraz daha yüksek (0,914), 0,70'te 0,905.

**10. Neden en düşük %20 atılıyor (kırpılmış ortalama)?**
Kişi kalibrasyon sırasında da kırpabilir ve bu kareler ortalamayı aşağı çeker. Kırpma kareleri
toplam karelerin yaklaşık %5'i (3714 / 71 072). %20 atmak bu kareleri güvenle dışarıda bırakıyor.

**11. Neden durum makinesi?**
Kare kare eşik bakarsak bir kırpma birden çok kez sayılabilir, tek karelik gürültü de kırpma
sanılır. Durum makinesi kapanma ve açılma döngüsünü bir kez sayıyor.

**12. Neden N=2?**
Tek karelik düşüşü gürültü olarak atıyor. Etiketlerde en kısa kırpma 4 kare, ortanca 8 kare
(267 ms). Bu yüzden 2 kare şartı gerçek kırpmaları kaçırmıyor. N=1 ile N=2 genel F1'de neredeyse
aynı (0,904 ve 0,905).

**13. Neden Eyeblink8?**
Herkese açık, her kare etiketli ve normal webcam koşulunda çekilmiş. Soukupová da aynı veriyi
kullanmış, bu yüzden sonuçlar kıyaslanabiliyor.

**14. Neden LOSO?**
Aynı kişinin başka bir videosu ayar seçiminde kullanılırsa sistem o kişiyi bir bakıma "tanır";
buna sızıntı denir. Yeni kullanıcıyı ölçmek için kişiyi tümden dışarıda bırakmak gerekiyor.

**15. Neden Streamlit?**
Arayüzü algılama koduyla aynı dilde, Python'da yazabildik. Ayrı HTML ve JavaScript gerekmedi;
zamanı görüntü işleme kısmına ayırdık.

**16. Neden ifade filtresi?**
Yanlış alarmların %88'i gülümseme (27) ve aşağı bakmadan (24) geliyor. MediaPipe bu ifadeleri
zaten skor olarak veriyor, ek bir model gerekmiyor.

**17. Filtre bu kadar iyiyse neden varsayılan olarak kapalı?**
Filtrenin LOSO deneyinde (dedektör varsayılan ayarda sabit, filtre eşikleri 3 kişide seçilip
4. kişide test edildi) F1 0,905'ten 0,929'a çıkıyor, ama kaçırma 23'ten 37'ye çıkıyor. Bir kişide (K2) de F1
0,884'ten 0,817'ye düşüyor. Herkese iyi gelmediği için isteğe bağlı bıraktık.

---

## 2. "Nasıl?" soruları

**18. EAR'ı elle nasıl hesaplarsınız?**
Göz köşeleri arası 30 piksel, iki dikey uzaklık 10'ar piksel olsun. EAR = (10 + 10) / (2 × 30)
= 0,33. Göz kapanınca dikeyler 1,5 piksel: EAR = 3 / 60 = 0,05.

**19. Eşik nasıl bulunuyor?**
Yüz ilk göründüğünde 3 saniye EAR toplanıyor. En düşük %20 atılıyor, kalanın ortalaması açık göz
değeri oluyor. Eşik bunun 0,70 katı. Örneğin eb8_09'da açık göz 0,2185, eşik 0,153.

**20. Kırpma nasıl doğru sayılıyor?**
Tespit, bir etiketle ±0,2 saniye (6 kare) toleransla çakışıyorsa doğru sayılıyor. Eşleştirme
birebir: aynı kırpmayı iki kez sayan dedektör bir FP alır.

**21. MediaPipe'ın noktalarının doğru olduğunu nasıl bildiniz?**
Göz köşelerini elle işaretleyip karşılaştırdık. Ortalama uzaklık 1,78 piksel; göz yaklaşık 26
piksel geniş, yani hata %7'nin altında (`scripts/verify_eye_indices.py`).

**22. Yüz kaybolursa ne oluyor?**
O kare ne "açık" ne "kapalı" sayılıyor, durum değişmiyor. Yüz 0,5 saniyeden uzun kaybolursa yarım
kalan kırpma iptal ediliyor. Uygulama ekranda "Yüzünüzü kameraya getirin" yazıyor.

**23. Kalibrasyon sırasında yapılan kırpmalar kayboluyor mu?**
Hayır. Kalibrasyon karelerini tamponda tutuyoruz. Eşik bulununca bu kareler durum makinesinden
yeniden geçiriliyor, o kırpmalar da sayılıyor.

**24. Uzun kapanma uyarısı nasıl çalışıyor?**
Göz 0,4 saniyeden uzun kapalı kalırsa ekranda "UYANIK KALIN!" yazıyor. Bu süre kenar çubuğundan
değiştirilebiliyor.

**25. Haar'la kıyas nasıl adil oldu?**
Haar'ın "göz var / yok" sinyalini aynı durum makinesine verdik. Böylece iki yöntem arasındaki fark
yalnızca "göz kapalı mı" sinyalinin kalitesinden geliyor.

---

## 3. "Ne kullandınız?" soruları

**26. Hangi kütüphaneler?**
- OpenCV: video okuma, çizim ve Haar.
- MediaPipe: yüz noktaları.
- NumPy: hesaplar.
- Streamlit ve streamlit-webrtc: arayüz ve tarayıcı kamerası.
- pandas, matplotlib ve altair: tablolar ve grafikler.
- pytest ve ruff: test ve kod stili.

**27. MediaPipe'ın içinde ne var?**
Evrişimli sinir ağı tabanlı bir yüz ağı modeli. 468 yüz noktası [11] ve 10 iris noktası [12]
veriyor, toplam 478. Biz Face Landmarker'ı Tasks API ile, VIDEO modunda kullanıyoruz.

**28. Kaç test var, kapsam ne?**
140 otomatik test var ve satır kapsamı %95. Testler EAR, durum makinesi, kalibrasyon,
eşleştirme, ifade filtresi, uç durumlar ve arayüzü (Streamlit AppTest) kapsıyor.

**29. Hangi kare hızında çalışıyor?**
Veri 30 fps. Geliştirme makinesinde canlı motor kare başına ortalama yaklaşık 16 ms harcıyor
(p95 28,7 ms).

---

## 4. Ders bağlantısı

**30. Neden Otsu ile eşik bulmadınız?**
Otsu iki tepeli bir histogram ister. Kalibrasyonun 3 saniyesinde karelerin çoğu açık göz, kırpma
karelerin ancak yaklaşık %5'i; histogram iki tepeli olmuyor. Ayrıca eşiğe ilk 3 saniyede hemen
ihtiyacımız var.

**31. Kalibrasyon hangi görüntü işleme kavramına denk geliyor?**
Uyarlanır eşiklemeye. Uzaysal uyarlanır eşiklemede eşik yerel bölgeye göre değişir;
bizde eşik kişiye göre değişiyor.

**32. Morfoloji nerede?**
"N ardışık kare" kuralı tek boyutlu morfolojik açma. İkili "eşiğin altında" dizisinden
N'den kısa parçalar siliniyor.

**33. Öklid uzaklığı nerede?**
EAR'daki bütün uzaklıklar Öklid uzaklığı. Döndürme ve ötelemede değişmez, bu yüzden baş
hafifçe eğilince EAR bozulmuyor.

**34. Neden uçtan uca derin öğrenme kullanmadınız?**
Elimizde 4 kişi ve 408 kırpma var; bu, bir ağı eğitmeye yetmez. Ağ kişileri ezberler, test
için de veri kalmaz. Zor kısmı, yani yüz bulmayı, hazır öğrenmeli modele bıraktık. Kararı
açıklanabilir klasik yöntemle veriyoruz.

**35. Neden accuracy kullanmadınız?**
Olay tespitinde doğru negatif tanımsız: "kırpma olmayan olay" sayılamaz. Kare bazında bakarsak
karelerin yalnız %5,2'si kırpma. "Hiç kırpma yok" diyen bir sistem bile %94,8 doğru olurdu.
Bu yüzden kesinlik, duyarlılık ve F1 kullanıyoruz.

**36. TN neden yok?**
Kırpma bir olay. Olmayan bir olayı saymanın tanımı yok: kaç tane "kırpmama" var sorusunun cevabı
yok.

**37. FPS düşerse ne olur?**
Eşiğin altında kalan kısım 30 fps'de 2–4 kare; 15 fps'de bu 1–2 kareye iner. N=2 bu durumda hızlı
kırpmaları kaçırabilir, N=1 önerilir. 15 fps'yi gerçek kamerayla değil, sentetik EAR dizisiyle
test ettik.

**38. Karanlıkta ne olur?**
Yüz bulunamayabilir. Uygulama bunu "Ortam çok karanlık" diye söylüyor ama algılamayı
iyileştirmiyor. Histogram eşitleme, örneğin CLAHE, denenebilir; bunu ölçmedik. Karanlık eşiği
(ortalama parlaklık < 40/255) ölçümle değil sezgiyle seçildi.

---

## 5. Gerçek hayat

**39. Bu sistem araçta kullanılabilir mi?**
Bu haliyle hayır. Tek kişiyle, gündüz ışığında ve webcam'le çalışıyor. Araç için kızılötesi kamera,
gece testi ve PERCLOS gibi yerleşik bir ölçü gerekir.

**40. Gözlüklü biri kullanırsa?**
Veride yalnız bir video gözlüklü (eb8_11). O kişinin F1'i yüksek (K4, 0,922), ama tek videoyla
genelleme yapamayız.

**41. Kadrajda iki kişi varsa?**
MediaPipe `num_faces=1` ile çalışıyor, yalnız bir yüz izleniyor. Hangisinin izleneceği modele
bağlı.

**42. Windows'ta çalışıyor mu?**
Kodda Windows için yol düzeltmeleri ve `run.bat` var. Ama gerçek bir Windows makinesinde ve fiziksel
kamerayla test edemedik. Canlı kısmı Chromium'un sahte kamerasına Eyeblink8 videosu vererek uçtan
uca test ettik.

---

## 6. Sınırlamalar

**43. Makaleyi geçtiniz mi?**
Hayır. Aynı protokolde (IoU > 0,2) onların eşik yöntemi F1 0,779, bizim sabit eşiğimiz 0,906.
Ama SVM yöntemleri 0,952 ile bizden iyi. Ayrıca tez 394 kırpma sayıyor, biz 408; koşullar birebir
aynı değil.

**44. En büyük zayıflık ne?**
Gülümseme ve aşağı bakma yanlış alarmları (58 yanlış alarmın 51'i). Kaçırmaların 16 / 23'ünde ise
EAR eşiğe hiç inmedi; bunların çoğu yarım kırpma.

**45. Veri seti küçük değil mi?**
Evet: 4 kişi, 8 video. LOSO yalnızca 4 kat; en kötü kişi F1'i tek bir kişiye bağlı. Varsayılan
oran da bu 4 kişiyle seçildi. Bunu kısıt olarak raporluyoruz.

**46. Kişileri videolarla nasıl eşlediniz?**
Veri setinde kişi bilgisi yok. Kıyafet, oda ve dosya adındaki kayıt saatine bakarak eşledik; her
kişinin 2 videosu var. Resmî bir kaynakla doğrulanmadı.

---

## 7. "Bu sayıyı nasıl hesapladınız?"

**47. F1 0,905 nereden geliyor?**
408 kırpmanın 385'i bulundu (TP); 58 yanlış alarm (FP), 23 kaçırma (FN) var.
- P = 385 / 443 = 0,869
- R = 385 / 408 = 0,944
- F1 = 2PR / (P + R) = 0,905

Kaynak: `results/eval_grid.csv`.

**48. LOSO 0,892 nasıl?**
Her katta bir kişinin iki videosu test oluyor, ayar kalan 3 kişide seçiliyor. Dört katın
TP/FP/FN değerleri toplanıyor: 369 / 50 / 39, F1 0,892 (`results/cv_results.csv`). Katlar K1 0,868,
K2 0,795, K3 0,959, K4 0,949.

**49. "%88" nereden?**
58 yanlış alarmın 27'si gülümseme, 24'ü aşağı bakma: 51 / 58 = %88. Her yanlış alarmı tek tek
inceledik (`scripts/analyze_errors.py`).

**50. "%94,8" nereden?**
Etiketli 71 072 karenin 3714'ü kırpma içinde, yani %5,2. "Hiç kırpma yok" diyen sistem kalan
%94,8'de doğru olurdu.

**51. 267 ms nereden?**
408 etiketli kırpmanın ortanca süresi 8 kare; 30 fps'de 8 / 30 = 0,267 s.

**52. 0,2185 ve 0,153 nereden?**
eb8_09'un ilk 3 saniyesindeki EAR'lardan, projenin `Calibrator` sınıfı ile hesaplandı: kırpılmış
ortalama 0,2185, eşik 0,70 × 0,2185 = 0,153.

---

## 8. Hazan'a gelebilecek 15 soru (problem ve yöntem)

1. **PERCLOS nedir?** Gözün en az %80 kapalı kaldığı sürenin oranı. FHWA'nın 1998 raporunda
   uyanıklıkla ilişkisi gösterildi [1]. Biz PERCLOS hesaplamıyoruz, kırpma sayıyoruz.
2. **ALS hastaları için kaynak var mı?** Grauman ve arkadaşlarının çalışması [2] ağır engelli
   kullanıcıların kırpmayla iletişimini anlatıyor. ALS için gösterdiğimiz kaynak [16] (A. Bhatt) 2025
   tarihli bir arXiv ön çalışması (kırpmayla Mors kodu). Hakemli, büyük bir klinik çalışma bulamadık; bu
   yüzden slaytta "ön çalışmalar var" diyoruz.
3. **Ekran kullanımı kırpmayı ne kadar etkiliyor?** Patel ve arkadaşları [3] ekran başında kırpma
   hızında ortalama 5 kat düşüş ölçtü.
4. **Canlılık testinde kırpma ne işe yarar?** Kameraya tutulan bir fotoğraf kırpamaz; Pan ve
   arkadaşları [4] bunu yüz tanımada sahteciliğe karşı kullandı.
5. **EAR'ın paydasında neden 2 var?** Payda iki dikey uzaklık toplanıyor. 2 ile bölmek, bu iki
   ölçümün ortalamasını tek yatay uzaklıkla oranlamak demek.
6. **EAR kafa dönünce bozulmaz mı?** Düzlemde dönmede bozulmaz, çünkü Öklid uzaklığı değişmez. Kafa
   yana döndüğünde (perspektif) yatay uzaklık kısalır ve EAR değişir.
7. **Kapalı göz EAR'ı neden sıfır değil?** Kapak tam kapansa bile noktalar arasında birkaç piksel
   kalıyor. Örnekte 0,05.
8. **Hangi landmark indekslerini kullandınız?** Sol göz 362, 385, 387, 263, 373, 380. Sağ göz 33,
   160, 158, 133, 153, 144.
9. **Durum makinesinde KAPANIYOR durumu neden var?** N kareye ulaşmamış bir düşüşü ayırmak için.
   Göz bu durumdan açılırsa düşüş gürültü sayılıyor, kırpma sayılmıyor.
10. **Bir kırpma 4 kareden kısa olsa?** Etiketlerde 4'ten kısa kırpma yok (en kısa 4, en uzun 33
    kare). N=2 olduğu için 2 kare eşik altında kalan kırpma yine sayılır.
11. **Haar neden 2428 yanlış alarm verdi?** N=1'de, göz kutusunun bir an bile kaybolması "kapalı"
    sayılıyor. Kutu bakışta, ışıkta ve gözlükte de sık kayboluyor.
12. **Soukupová'dan farkınız ne?** Onlar eşiği test verisinde en iyi noktaya göre seçti. Biz eşiği
    kişiye kalibre ediyoruz ve LOSO ile ölçüyoruz. Yüz noktası modeli de farklı (Intraface yerine
    MediaPipe).
13. **Eyeblink8'i kim yayınladı?** Drutarovsky ve Fogelton [7]. Fogelton ve Benesova [8] aynı veriyle
    hareket vektörü tabanlı bir yöntem yayınladı.
14. **Kalibrasyon neden yüz görülünce başlıyor?** Kamera açıldıktan sonra kişi birkaç saniye
    kadrajda yoksa, süre baştan başlasaydı kalibrasyon çok az örnekle biterdi. Bu düzeltmeden önce
    LOSO F1 0,875 idi, sonra 0,892 oldu.
15. **Sabit eşik 0,16 neden kalibreden biraz daha iyi?** Tüm veride (0,923 ve 0,920) ve LOSO'da
    (0,895 ve 0,892) fark çok küçük. Ama sabit eşik LOSO'da en kötü kişide 0,720'ye düşüyor,
    kalibre 0,795'te kalıyor. Sabit eşik, küçük gözlü bir kişide hiç çalışmayabilir.

## 9. Çağan'a gelebilecek 15 soru (uygulama ve değerlendirme)

1. **Neden NaN döndürüyorsunuz, 0 değil?** 0 dönseydi o kare "kapalı göz" sayılırdı. NaN dönünce
   durum makinesi o kareyi yok sayıyor.
2. **Canlı kamera ile video analizi aynı kodu mu kullanıyor?** Evet, ikisi de aynı `BlinkDetector`
   sınıfını kullanıyor. Ölçtüğümüz kodla çalışan kod birebir aynı.
3. **N değişince sayaç neden sıfırlanmıyor?** Ayar değişince eşik ve sayaç korunuyor, yalnızca durum
   makinesinin parametresi değişiyor. Sayaç yalnızca yöntem değişince sıfırlanıyor.
4. **Tarayıcı kamerası nasıl Python'a geliyor?** streamlit-webrtc WebRTC ile kareleri sunucuya
   gönderiyor. Her kare Python tarafında işlenip geri gönderiliyor.
5. **Video analizinde F1'i nasıl hesaplıyorsunuz?** Etiket CSV'si yüklenirse aynı ±0,2 s toleranslı
   birebir eşleştirmeyle P, R ve F1 hesaplanıyor. eb8_09'da 40 TP, 1 FP, 1 FN; F1 0,976.
6. **LOVO neden LOSO'dan yüksek?** LOVO'da test kişisinin öbür videosu ayar seçiminde kalıyor, bu da
   sızıntı demek. LOVO 0,901, LOSO 0,892.
7. **En kötü video hangisi?** LOVO'da eb8_01, F1 0,722. Bu videoda 22 yanlış alarm var; kişi kayıt
   sırasında içecek içiyor (README, veri seti bölümü).
8. **K2 neden zor?** K2'de kaçırma fazla: LOSO katında 30 FN. Göz tam kapanmadığı için EAR eşiğe
   inmiyor. eb8_04'te açık göz EAR'ı, kalibrasyon düzeltmesinden sonra bile %24 düşük ölçülüyor.
9. **Tüm veride en iyi ayar 0,920 iken neden 0,905'i gösteriyorsunuz?** 0,920 test verisinde
   seçilmiş bir ayar; bu iyimser. Dürüst sayı LOSO'daki 0,892. Varsayılan ayarı en kötü kişiye göre
   seçtik.
10. **IoU protokolü ile sizin protokol farkı?** Makale aralıkların kesişimi / birleşimi > 0,2 ister.
    Biz ±0,2 s tolerans kullanıyoruz. Aynı ayarlar bizim protokolde F1 0,918 ve 0,905, makalenin
    protokolünde 0,906 ve 0,893 veriyor.
11. **SVM'i neden siz de denemediniz?** Zaman ve veri sınırı nedeniyle. Denenecekse eğitim de LOSO
    içinde yapılmalı; yoksa sonuç yine iyimser olur. Bunu gelecek iş olarak yazdık.
12. **İfade filtresinin eşikleri nasıl seçildi?** LOSO içinde: her katta 3 kişide seçilip 4. kişide
    test edildi. Tüm veride seçilen eşiklerle F1 0,946 çıkıyor, ama bu iyimser.
    Bu deneyde dedektör sabit (0,70, N=2) olduğu için "filtre kapalı" sütunu 0,905; 0,892 ise
    dedektörün oranını ve N'sini de LOSO ile seçtiğimiz ayrı deney. İki sütun aynı deneyden.
13. **Filtre gülümsemeyi nasıl anlıyor?** MediaPipe'ın mouthSmile skoru 0,5'in üstündeyse ve göz tam
    kapanmadıysa olay gülümseme sayılıyor. "Tam kapanmadı" demek, normalize EAR'ın 0,35'in üstünde
    kalması.
14. **Kodun kalitesini nasıl kontrol ettiniz?** 140 test ve %95 kapsam var. ruff ile stil kontrolü
    yaptık. Gerçek modelle uçtan uca testler de var.
15. **Demoda kamera çalışmazsa?** Video Analizi sekmesinde eb8_09 videosunu ve etiketlerini
    açıyoruz. 44 kırpma, eşik 0,153 ve F1 0,976 görünüyor.
