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

## Video-dışarıda-bırak çapraz doğrulama (dürüst genelleme tahmini)

| policy | family | TP | FP | FN | precision | recall | F1 | chosen_settings |
|---|---|---|---|---|---|---|---|---|
| all | EAR kalibre | 369 | 63 | 39 | 0.854 | 0.904 | 0.879 | 0.50/N=1, 0.55/N=1, 0.55/N=2, 0.65/N=1, 0.70/N=1 |
| all | EAR sabit | 378 | 37 | 30 | 0.911 | 0.926 | 0.919 | 0.14/N=1, 0.16/N=2 |
| all | Haar | 191 | 719 | 217 | 0.210 | 0.468 | 0.290 | 0.25/N=3, 0.25/N=4 |
| full_only | EAR kalibre | 363 | 53 | 25 | 0.873 | 0.936 | 0.903 | 0.50/N=1, 0.55/N=1, 0.55/N=2, 0.65/N=1 |
| full_only | EAR sabit | 373 | 36 | 15 | 0.912 | 0.961 | 0.936 | 0.14/N=1, 0.16/N=2 |
| full_only | Haar | 179 | 719 | 209 | 0.199 | 0.461 | 0.278 | 0.25/N=3, 0.25/N=4 |

## Varsayılan ayar (config.py: kalibre, oran 0.65, N=2, kalibrasyon 3 s), policy=all

| param | N | TP | FP | FN | precision | recall | F1 |
|---|---|---|---|---|---|---|---|
| 0.650 | 2 | 371 | 42 | 37 | 0.898 | 0.909 | 0.904 |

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

## Kalibrasyon süresi duyarlılığı (policy=all; default = oran 0.65, N=2)

| calib_seconds | default_F1 | best_param | best_N | best_F1 | LOVO_precision | LOVO_recall | LOVO_F1 |
|---|---|---|---|---|---|---|---|
| 3.000 | 0.904 | 0.650 | 1.000 | 0.911 | 0.854 | 0.904 | 0.879 |
| 5.000 | 0.912 | 0.550 | 1.000 | 0.919 | 0.865 | 0.909 | 0.886 |
| 10.000 | 0.923 | 0.650 | 2.000 | 0.923 | 0.883 | 0.924 | 0.903 |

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
