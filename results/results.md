# Değerlendirme sonuçları (Eyeblink8)

Video: 8, etiketli kırpma: 408 (yarım: 20), tolerans: 0.2 s, mikro ortalama.

## En iyi ayarlar — tüm etiketler (policy=all)

| family | param | N | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|---|
| EAR kalibre | 0.650 | 1 | 381 | 47 | 27 | 0.890 | 0.934 | 0.911 |
| EAR sabit | 0.160 | 2 | 378 | 33 | 30 | 0.920 | 0.926 | 0.923 |
| Haar | 0.250 | 3 | 220 | 730 | 188 | 0.232 | 0.539 | 0.324 |

## En iyi ayarlar — yarım kırpmalar hariç (policy=full_only)

| family | param | N | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|---|
| EAR kalibre | 0.550 | 1 | 368 | 34 | 20 | 0.915 | 0.948 | 0.932 |
| EAR sabit | 0.140 | 1 | 373 | 30 | 15 | 0.926 | 0.961 | 0.943 |
| Haar | 0.250 | 3 | 208 | 730 | 180 | 0.222 | 0.536 | 0.314 |

## Çapraz doğrulama: video-dışarıda-bırak (LOVO, 8 kat) ve kişi-dışarıda-bırak (LOSO, 4 kat)

| cv | policy | family | TP | FP | FN | precision | recall | F1 | worst_fold_F1 | chosen_settings |
|---|---|---|---|---|---|---|---|---|---|---|
| LOVO | all | EAR kalibre | 369 | 63 | 39 | 0.854 | 0.904 | 0.879 | 0.722 | 0.50/N=1, 0.55/N=1, 0.55/N=2, 0.65/N=1, 0.70/N=1 |
| LOSO | all | EAR kalibre | 368 | 65 | 40 | 0.850 | 0.902 | 0.875 | 0.773 | 0.55/N=1, 0.55/N=2, 0.65/N=1, 0.70/N=1 |
| LOVO | all | EAR sabit | 378 | 37 | 30 | 0.911 | 0.926 | 0.919 | 0.815 | 0.14/N=1, 0.16/N=2 |
| LOSO | all | EAR sabit | 357 | 33 | 51 | 0.915 | 0.875 | 0.895 | 0.720 | 0.10/N=1, 0.14/N=1, 0.16/N=2 |
| LOVO | all | Haar | 191 | 719 | 217 | 0.210 | 0.468 | 0.290 | 0.109 | 0.25/N=3, 0.25/N=4 |
| LOSO | all | Haar | 184 | 661 | 224 | 0.218 | 0.451 | 0.294 | 0.237 | 0.25/N=3, 0.25/N=4 |
| LOVO | full_only | EAR kalibre | 363 | 53 | 25 | 0.873 | 0.936 | 0.903 | 0.723 | 0.50/N=1, 0.55/N=1, 0.55/N=2, 0.65/N=1 |
| LOSO | full_only | EAR kalibre | 362 | 53 | 26 | 0.872 | 0.933 | 0.902 | 0.846 | 0.50/N=1, 0.55/N=1, 0.55/N=2, 0.65/N=1 |
| LOVO | full_only | EAR sabit | 373 | 36 | 15 | 0.912 | 0.961 | 0.936 | 0.816 | 0.14/N=1, 0.16/N=2 |
| LOSO | full_only | EAR sabit | 354 | 33 | 34 | 0.915 | 0.912 | 0.914 | 0.794 | 0.10/N=1, 0.14/N=1, 0.16/N=2 |
| LOVO | full_only | Haar | 179 | 719 | 209 | 0.199 | 0.461 | 0.278 | 0.113 | 0.25/N=3, 0.25/N=4 |
| LOSO | full_only | Haar | 173 | 661 | 215 | 0.207 | 0.446 | 0.283 | 0.236 | 0.25/N=3, 0.25/N=4 |

## LOSO katları (policy=all)

| family | group | chosen_param | chosen_N | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|---|---|
| EAR kalibre | K1 | 0.650 | 1 | 122 | 35 | 4 | 0.777 | 0.968 | 0.862 |
| EAR kalibre | K2 | 0.550 | 2 | 63 | 4 | 33 | 0.940 | 0.656 | 0.773 |
| EAR kalibre | K3 | 0.550 | 1 | 70 | 5 | 1 | 0.933 | 0.986 | 0.959 |
| EAR kalibre | K4 | 0.700 | 1 | 113 | 21 | 2 | 0.843 | 0.983 | 0.908 |
| EAR sabit | K1 | 0.140 | 1 | 119 | 12 | 7 | 0.908 | 0.944 | 0.926 |
| EAR sabit | K2 | 0.100 | 1 | 54 | 0 | 42 | 1.000 | 0.562 | 0.720 |
| EAR sabit | K3 | 0.140 | 1 | 71 | 5 | 0 | 0.934 | 1.000 | 0.966 |
| EAR sabit | K4 | 0.160 | 2 | 113 | 16 | 2 | 0.876 | 0.983 | 0.926 |
| Haar | K1 | 0.250 | 4 | 37 | 138 | 89 | 0.211 | 0.294 | 0.246 |
| Haar | K2 | 0.250 | 3 | 51 | 160 | 45 | 0.242 | 0.531 | 0.332 |
| Haar | K3 | 0.250 | 3 | 53 | 323 | 18 | 0.141 | 0.746 | 0.237 |
| Haar | K4 | 0.250 | 4 | 43 | 40 | 72 | 0.518 | 0.374 | 0.434 |

## Kişi bazında sağlamlık (EAR kalibre, policy=all; ilk 10, en kötü kişi F1'ine göre)

| method | mode | param | N | precision | recall | F1 | subject_mean_F1 | subject_min_F1 | F1_K1 | F1_K2 | F1_K3 | F1_K4 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| EAR | calibrated | 0.700 | 1 | 0.866 | 0.949 | 0.905 | 0.909 | 0.886 | 0.886 | 0.896 | 0.947 | 0.908 |
| EAR | calibrated | 0.700 | 2 | 0.874 | 0.939 | 0.905 | 0.908 | 0.878 | 0.886 | 0.878 | 0.946 | 0.922 |
| EAR | calibrated | 0.650 | 1 | 0.890 | 0.934 | 0.911 | 0.918 | 0.862 | 0.862 | 0.869 | 0.979 | 0.961 |
| EAR | calibrated | 0.750 | 3 | 0.852 | 0.934 | 0.891 | 0.896 | 0.855 | 0.855 | 0.875 | 0.940 | 0.914 |
| EAR | calibrated | 0.600 | 1 | 0.891 | 0.919 | 0.905 | 0.909 | 0.849 | 0.877 | 0.849 | 0.972 | 0.937 |
| EAR | calibrated | 0.700 | 3 | 0.888 | 0.914 | 0.901 | 0.902 | 0.844 | 0.896 | 0.844 | 0.952 | 0.917 |
| EAR | calibrated | 0.750 | 4 | 0.858 | 0.902 | 0.879 | 0.883 | 0.835 | 0.856 | 0.835 | 0.940 | 0.900 |
| EAR | calibrated | 0.750 | 2 | 0.824 | 0.953 | 0.884 | 0.893 | 0.830 | 0.830 | 0.902 | 0.934 | 0.904 |
| EAR | calibrated | 0.650 | 2 | 0.898 | 0.909 | 0.904 | 0.907 | 0.828 | 0.870 | 0.828 | 0.972 | 0.957 |
| EAR | calibrated | 0.600 | 2 | 0.904 | 0.904 | 0.904 | 0.905 | 0.821 | 0.891 | 0.821 | 0.972 | 0.937 |

## Soukupová & Čech (2016) ile karşılaştırma (tez protokolü: IoU > 0.2, birebir; makale sayıları CTU-CMP-2016-05 Tablo 5.1, Intraface)

| kaynak | landmark | precision | recall | F1 | F1_bizim_protokol | not |
|---|---|---|---|---|---|---|
| Soukupová (2016), EAR eşikleme | Intraface | 0.779 | 0.779 | 0.779 | nan | eşik 0.08, test verisinde en iyi F1 noktası |
| Soukupová (2016), EAR SVM | Intraface | 0.943 | 0.962 | 0.952 | nan | 13 karelik (±6) EAR penceresi, ZJU+Silesian ile eğitim (çapraz veri seti) |
| Bizim, EAR sabit eşik (N=1) | MediaPipe | 0.893 | 0.919 | 0.906 | 0.918 | eşik 0.16; makaledeki eşiklemenin karşılığı, test verisinde en iyi eşik |
| Bizim, EAR kalibre (varsayılan) | MediaPipe | 0.863 | 0.926 | 0.894 | 0.905 | oran 0.70, N=2; ayar bu protokole göre seçilmedi |

## Varsayılan ayar (config.py: kalibre, oran 0.7, N=2, kalibrasyon 3 s), policy=all

| param | N | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|
| 0.700 | 2 | 383 | 55 | 25 | 0.874 | 0.939 | 0.905 |

## Video bazında (en iyi EAR kalibre vs en iyi Haar), policy=all

| label | video_id | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|
| EAR kalibre (0.65, N=1) | eb8_01 | 35 | 24 | 3 | 0.593 | 0.921 | 0.722 |
| EAR kalibre (0.65, N=1) | eb8_02 | 87 | 11 | 1 | 0.888 | 0.989 | 0.935 |
| EAR kalibre (0.65, N=1) | eb8_03 | 52 | 3 | 13 | 0.945 | 0.800 | 0.867 |
| EAR kalibre (0.65, N=1) | eb8_04 | 24 | 0 | 7 | 1.000 | 0.774 | 0.873 |
| EAR kalibre (0.65, N=1) | eb8_08 | 30 | 2 | 0 | 0.938 | 1.000 | 0.968 |
| EAR kalibre (0.65, N=1) | eb8_09 | 41 | 1 | 0 | 0.976 | 1.000 | 0.988 |
| EAR kalibre (0.65, N=1) | eb8_10 | 71 | 4 | 1 | 0.947 | 0.986 | 0.966 |
| EAR kalibre (0.65, N=1) | eb8_11 | 41 | 2 | 2 | 0.953 | 0.953 | 0.953 |
| Haar (0.25, N=3) | eb8_01 | 26 | 168 | 12 | 0.134 | 0.684 | 0.224 |
| Haar (0.25, N=3) | eb8_02 | 25 | 14 | 63 | 0.641 | 0.284 | 0.394 |
| Haar (0.25, N=3) | eb8_03 | 48 | 139 | 17 | 0.257 | 0.738 | 0.381 |
| Haar (0.25, N=3) | eb8_04 | 3 | 21 | 28 | 0.125 | 0.097 | 0.109 |
| Haar (0.25, N=3) | eb8_08 | 27 | 291 | 3 | 0.085 | 0.900 | 0.155 |
| Haar (0.25, N=3) | eb8_09 | 26 | 32 | 15 | 0.448 | 0.634 | 0.525 |
| Haar (0.25, N=3) | eb8_10 | 29 | 14 | 43 | 0.674 | 0.403 | 0.504 |
| Haar (0.25, N=3) | eb8_11 | 36 | 51 | 7 | 0.414 | 0.837 | 0.554 |

## Kalibrasyon süresi duyarlılığı (policy=all; default = oran 0.7, N=2)

| calib_seconds | default_F1 | best_param | best_N | best_F1 | LOVO_F1 | LOSO_F1 | LOSO_worst_subject_F1 |
|---|---|---|---|---|---|---|---|
| 3.000 | 0.905 | 0.650 | 1.000 | 0.911 | 0.879 | 0.875 | 0.773 |
| 5.000 | 0.908 | 0.550 | 1.000 | 0.919 | 0.886 | 0.874 | 0.750 |
| 10.000 | 0.913 | 0.650 | 2.000 | 0.923 | 0.903 | 0.893 | 0.790 |

## Yüz bulunma oranı (%)

| video_id | mediapipe_face_% | haar_face_% |
|---|---|---|
| eb8_01 | 100.000 | 99.610 |
| eb8_02 | 99.470 | 99.380 |
| eb8_03 | 99.990 | 99.950 |
| eb8_04 | 99.170 | 98.350 |
| eb8_08 | 100.000 | 100.000 |
| eb8_09 | 99.710 | 99.220 |
| eb8_10 | 99.470 | 99.260 |
| eb8_11 | 100.000 | 99.180 |
