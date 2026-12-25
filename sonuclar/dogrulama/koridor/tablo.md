10 eğitim tohumu × 300 pist (tohum 2000000+). ± : tohumlar arası standart sapma.

| Politika | Başarı | Çarpışma | Süre doldu | Ort. ilerleme | Süre (sn, başarılı) |
|---|---|---|---|---|---|
| Kural tabanlı | 0.430 | 0.570 | 0.000 | 0.65 | 18.9 |
| DRQN agresif | 0.290 ± 0.089 | 0.710 | 0.000 | 0.58 | 14.9 |
| DRQN dengeli | 0.567 ± 0.068 | 0.432 | 0.001 | 0.73 | 15.1 |
| DRQN konservatif | 0.769 ± 0.014 | 0.206 | 0.025 | 0.83 | 16.3 |
| Topluluk: ortalama | 0.687 ± 0.037 | 0.313 | 0.000 | 0.79 | 15.2 |
| Topluluk: ortalama (norm.) | 0.681 ± 0.048 | 0.318 | 0.001 | 0.79 | 15.3 |
| Topluluk: en yakın ikili | 0.623 ± 0.030 | 0.376 | 0.001 | 0.76 | 15.3 |
| Topluluk: en yakın ikili (norm.) | 0.653 ± 0.038 | 0.347 | 0.000 | 0.78 | 15.3 |
| Topluluk: dinamik güvenlik | 0.754 ± 0.013 | 0.240 | 0.006 | 0.83 | 15.6 |
| Topluluk: dinamik güvenlik (norm.) | 0.748 ± 0.014 | 0.243 | 0.009 | 0.83 | 15.8 |
| Topluluk: dinamik, süzgeçli kapı | 0.761 ± 0.010 | 0.234 | 0.005 | 0.83 | 15.6 |
| Topluluk: agresif + konservatif kapı | 0.751 ± 0.029 | 0.232 | 0.017 | 0.83 | 16.1 |
| 3 × konservatif (ortalama) | 0.794 ± 0.029 | 0.189 | 0.017 | 0.84 | 15.8 |

**Ana karşılaştırma (dinamik - konservatif):** fark -0.016, %95 GA [-0.029, -0.002], t(9) = -2.65, p = 0.027; Wilcoxon p = 0.016; tohum+pist önyüklemesi [-0.045, 0.014].

İkincil karşılaştırmalar (Holm düzeltmeli):

| Karşılaştırma | Fark | %95 GA | p | p (Holm) |
|---|---|---|---|---|
| dinamik - kural | +0.324 | [0.314, 0.333] | 6.0e-14 | 4.8e-13 |
| dinamik - ortalama | +0.067 | [0.044, 0.090] | 9.8e-05 | 3.9e-04 |
| dinamik - en_yakin_ikili | +0.131 | [0.106, 0.155] | 7.3e-07 | 4.4e-06 |
| dinamik - kapi_ikili | +0.003 | [-0.019, 0.024] | 0.784 | 0.784 |
| dinamik - dinamik_norm | +0.005 | [-0.004, 0.014] | 0.216 | 0.589 |
| dinamik - dinamik_suzgec | -0.007 | [-0.019, 0.005] | 0.196 | 0.589 |
| ortalama - konservatif | -0.083 | [-0.108, -0.057] | 4.4e-05 | 2.2e-04 |
| en_yakin_ikili - konservatif | -0.146 | [-0.169, -0.124] | 1.5e-07 | 1.0e-06 |

Çarpışma yerleri (bütün tohumların toplamı):

| Politika | kutular | yok |
|---|---|---|
| Kural tabanlı | 1620 | 90 |
| DRQN agresif | 1995 | 134 |
| DRQN dengeli | 1283 | 14 |
| DRQN konservatif | 612 | 6 |
| Topluluk: ortalama | 932 | 8 |
| Topluluk: ortalama (norm.) | 941 | 13 |
| Topluluk: en yakın ikili | 1106 | 22 |
| Topluluk: en yakın ikili (norm.) | 1035 | 6 |
| Topluluk: dinamik güvenlik | 716 | 5 |
| Topluluk: dinamik güvenlik (norm.) | 722 | 7 |
| Topluluk: dinamik, süzgeçli kapı | 688 | 14 |
| Topluluk: agresif + konservatif kapı | 686 | 9 |
| 3 × konservatif (ortalama) | 563 | 3 |
