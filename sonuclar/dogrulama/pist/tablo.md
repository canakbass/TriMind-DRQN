10 eğitim tohumu × 300 pist (tohum 2000000+). ± : tohumlar arası standart sapma.

| Politika | Başarı | Çarpışma | Süre doldu | Ort. ilerleme | Süre (sn, başarılı) |
|---|---|---|---|---|---|
| Kural tabanlı | 0.490 | 0.470 | 0.040 | 0.69 | 73.0 |
| DRQN agresif | 0.081 ± 0.051 | 0.918 | 0.000 | 0.35 | 59.3 |
| DRQN dengeli | 0.484 ± 0.051 | 0.515 | 0.002 | 0.70 | 62.1 |
| DRQN konservatif | 0.692 ± 0.057 | 0.303 | 0.006 | 0.83 | 63.6 |
| Topluluk: ortalama | 0.652 ± 0.059 | 0.346 | 0.002 | 0.80 | 62.5 |
| Topluluk: ortalama (norm.) | 0.617 ± 0.055 | 0.382 | 0.001 | 0.79 | 62.9 |
| Topluluk: en yakın ikili | 0.619 ± 0.057 | 0.381 | 0.001 | 0.79 | 62.7 |
| Topluluk: en yakın ikili (norm.) | 0.614 ± 0.049 | 0.385 | 0.001 | 0.78 | 62.1 |
| Topluluk: dinamik güvenlik | 0.739 ± 0.026 | 0.260 | 0.001 | 0.85 | 62.6 |
| Topluluk: dinamik güvenlik (norm.) | 0.739 ± 0.039 | 0.259 | 0.002 | 0.85 | 63.2 |
| Topluluk: dinamik, süzgeçli kapı | 0.738 ± 0.033 | 0.260 | 0.002 | 0.85 | 62.9 |
| Topluluk: agresif + konservatif kapı | 0.710 ± 0.045 | 0.288 | 0.002 | 0.83 | 62.6 |
| 3 × konservatif (ortalama) | 0.757 ± 0.053 | 0.239 | 0.004 | 0.87 | 63.5 |

**Ana karşılaştırma (dinamik - konservatif):** fark +0.047, %95 GA [0.020, 0.074], t(9) = 3.96, p = 0.003; Wilcoxon p = 0.002; tohum+pist önyüklemesi [0.011, 0.085].

İkincil karşılaştırmalar (Holm düzeltmeli):

| Karşılaştırma | Fark | %95 GA | p | p (Holm) |
|---|---|---|---|---|
| dinamik - kural | +0.249 | [0.230, 0.268] | 2.3e-10 | 1.9e-09 |
| dinamik - ortalama | +0.087 | [0.038, 0.136] | 0.003 | 0.014 |
| dinamik - en_yakin_ikili | +0.120 | [0.090, 0.151] | 9.6e-06 | 6.7e-05 |
| dinamik - kapi_ikili | +0.029 | [0.009, 0.050] | 0.010 | 0.041 |
| dinamik - dinamik_norm | -0.000 | [-0.025, 0.025] | 1.000 | 1.000 |
| dinamik - dinamik_suzgec | +0.001 | [-0.014, 0.016] | 0.846 | 1.000 |
| ortalama - konservatif | -0.040 | [-0.111, 0.031] | 0.238 | 0.714 |
| en_yakin_ikili - konservatif | -0.073 | [-0.103, -0.043] | 3.8e-04 | 0.002 |

Çarpışma yerleri (bütün tohumların toplamı):

| Politika | engebe | hizlanma | koniler | kutular | rampa_cikis | rampa_inis | yan_egim | yok |
|---|---|---|---|---|---|---|---|---|
| Kural tabanlı | 0 | 0 | 720 | 470 | 0 | 0 | 10 | 210 |
| DRQN agresif | 161 | 113 | 637 | 504 | 98 | 75 | 204 | 963 |
| DRQN dengeli | 3 | 5 | 621 | 390 | 1 | 1 | 22 | 501 |
| DRQN konservatif | 2 | 0 | 539 | 342 | 0 | 0 | 3 | 22 |
| Topluluk: ortalama | 7 | 2 | 468 | 415 | 0 | 2 | 46 | 99 |
| Topluluk: ortalama (norm.) | 10 | 4 | 474 | 386 | 1 | 1 | 51 | 218 |
| Topluluk: en yakın ikili | 2 | 0 | 671 | 395 | 0 | 0 | 9 | 65 |
| Topluluk: en yakın ikili (norm.) | 1 | 7 | 584 | 351 | 0 | 0 | 17 | 196 |
| Topluluk: dinamik güvenlik | 0 | 0 | 405 | 292 | 0 | 0 | 12 | 70 |
| Topluluk: dinamik güvenlik (norm.) | 1 | 2 | 434 | 265 | 1 | 0 | 10 | 64 |
| Topluluk: dinamik, süzgeçli kapı | 0 | 0 | 444 | 293 | 0 | 0 | 7 | 37 |
| Topluluk: agresif + konservatif kapı | 2 | 0 | 457 | 253 | 0 | 0 | 8 | 145 |
| 3 × konservatif (ortalama) | 0 | 0 | 430 | 278 | 0 | 0 | 0 | 9 |
