10 eğitim tohumu × 300 pist (tohum 2000000+). ± : tohumlar arası standart sapma.

| Politika | Başarı | Çarpışma | Süre doldu | Ort. ilerleme | Süre (sn, başarılı) |
|---|---|---|---|---|---|
| Kural tabanlı | 0.490 | 0.470 | 0.040 | 0.69 | 73.0 |
| DRQN agresif | 0.084 ± 0.081 | 0.915 | 0.001 | 0.35 | 62.2 |
| DRQN dengeli | 0.394 ± 0.120 | 0.599 | 0.007 | 0.67 | 63.9 |
| DRQN konservatif | 0.543 ± 0.136 | 0.399 | 0.058 | 0.77 | 72.0 |
| Topluluk: ortalama | 0.614 ± 0.051 | 0.372 | 0.014 | 0.78 | 64.5 |
| Topluluk: ortalama (norm.) | 0.580 ± 0.053 | 0.403 | 0.017 | 0.77 | 64.7 |
| Topluluk: en yakın ikili | 0.527 ± 0.079 | 0.460 | 0.013 | 0.75 | 64.3 |
| Topluluk: en yakın ikili (norm.) | 0.555 ± 0.064 | 0.425 | 0.019 | 0.77 | 64.5 |
| Topluluk: dinamik güvenlik | 0.633 ± 0.094 | 0.331 | 0.036 | 0.80 | 65.2 |
| Topluluk: dinamik güvenlik (norm.) | 0.539 ± 0.166 | 0.389 | 0.072 | 0.77 | 68.0 |
| Topluluk: dinamik, süzgeçli kapı | 0.625 ± 0.103 | 0.342 | 0.033 | 0.80 | 66.0 |
| Topluluk: agresif + konservatif kapı | 0.506 ± 0.169 | 0.402 | 0.092 | 0.77 | 69.2 |
| 3 × konservatif (ortalama) | 0.574 ± 0.056 | 0.368 | 0.058 | 0.80 | 73.4 |

**Ana karşılaştırma (dinamik - konservatif):** fark +0.091, %95 GA [0.009, 0.172], t(9) = 2.52, p = 0.033; Wilcoxon p = 0.018; tohum+pist önyüklemesi [0.023, 0.169].

İkincil karşılaştırmalar (Holm düzeltmeli):

| Karşılaştırma | Fark | %95 GA | p | p (Holm) |
|---|---|---|---|---|
| dinamik - kural | +0.143 | [0.076, 0.210] | 9.1e-04 | 0.007 |
| dinamik - ortalama | +0.020 | [-0.064, 0.103] | 0.608 | 1.000 |
| dinamik - en_yakin_ikili | +0.106 | [0.017, 0.196] | 0.025 | 0.124 |
| dinamik - kapi_ikili | +0.127 | [0.051, 0.204] | 0.004 | 0.031 |
| dinamik - dinamik_norm | +0.094 | [0.029, 0.160] | 0.010 | 0.060 |
| dinamik - dinamik_suzgec | +0.008 | [-0.008, 0.024] | 0.293 | 0.880 |
| ortalama - konservatif | +0.071 | [-0.035, 0.177] | 0.164 | 0.658 |
| en_yakin_ikili - konservatif | -0.016 | [-0.140, 0.108] | 0.782 | 1.000 |

Çarpışma yerleri (bütün tohumların toplamı):

| Politika | dik_engel | engebe | hizlanma | koniler | kutular | rampa_cikis | rampa_inis | yan_egim | yok |
|---|---|---|---|---|---|---|---|---|---|
| Kural tabanlı | 0 | 0 | 0 | 720 | 470 | 0 | 0 | 10 | 210 |
| DRQN agresif | 3 | 98 | 175 | 662 | 503 | 74 | 84 | 297 | 848 |
| DRQN dengeli | 1 | 3 | 3 | 1005 | 542 | 5 | 2 | 53 | 184 |
| DRQN konservatif | 0 | 0 | 1 | 729 | 400 | 1 | 0 | 2 | 64 |
| Topluluk: ortalama | 0 | 1 | 3 | 473 | 395 | 1 | 2 | 138 | 104 |
| Topluluk: ortalama (norm.) | 0 | 0 | 0 | 555 | 460 | 0 | 0 | 105 | 89 |
| Topluluk: en yakın ikili | 0 | 4 | 8 | 756 | 450 | 1 | 2 | 30 | 128 |
| Topluluk: en yakın ikili (norm.) | 0 | 0 | 5 | 669 | 465 | 1 | 2 | 42 | 92 |
| Topluluk: dinamik güvenlik | 0 | 0 | 0 | 490 | 378 | 0 | 0 | 24 | 100 |
| Topluluk: dinamik güvenlik (norm.) | 0 | 0 | 9 | 594 | 378 | 0 | 2 | 36 | 149 |
| Topluluk: dinamik, süzgeçli kapı | 0 | 0 | 0 | 582 | 353 | 0 | 0 | 11 | 80 |
| Topluluk: agresif + konservatif kapı | 0 | 0 | 3 | 659 | 362 | 2 | 1 | 49 | 129 |
| 3 × konservatif (ortalama) | 0 | 0 | 0 | 696 | 364 | 0 | 0 | 1 | 44 |
