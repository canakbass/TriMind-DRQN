| Politika | Başarı (ort.) | Tohumlar arası std | Çarpışma | σQ kritik | σQ güvenli |
|---|---|---|---|---|---|
| Kural tabanlı | 0.694 | 0.000 | 0.304 | 0.280 | 0.272 |
| DRQN agresif | 0.311 | 0.029 | 0.688 | 0.316 | 0.307 |
| DRQN dengeli | 0.687 | 0.035 | 0.313 | 0.279 | 0.278 |
| DRQN temkinli | 0.895 | 0.015 | 0.103 | 0.245 | 0.249 |
| Ens. ortalama | 0.747 | 0.046 | 0.253 | 0.307 | 0.301 |
| Ens. ortalama (norm.) | 0.728 | 0.040 | 0.271 | 0.305 | 0.295 |
| Ens. en yakın ikili | 0.787 | 0.015 | 0.213 | 0.265 | 0.268 |
| Ens. en yakın ikili (norm.) | 0.721 | 0.013 | 0.279 | 0.268 | 0.265 |
| Ens. dinamik güvenlik | 0.853 | 0.008 | 0.145 | 0.271 | 0.275 |
| Ens. dinamik güvenlik (norm.) | 0.840 | 0.007 | 0.159 | 0.269 | 0.272 |

En iyi tekil DRQN'e karşı (eşleştirilmiş, aynı test bölümleri):

| Politika | Başarı farkı | t | p (t-testi) | p (McNemar) |
|---|---|---|---|---|
| Kural tabanlı | -0.201 | -15.11 | 4.07e-48 | 1.65e-48 |
| Ens. ortalama | -0.147 | -11.48 | 2.72e-29 | 1.99e-29 |
| Ens. ortalama (norm.) | -0.167 | -12.62 | 9.25e-35 | 6.67e-35 |
| Ens. en yakın ikili | -0.108 | -9.05 | 4.48e-19 | 4.04e-19 |
| Ens. en yakın ikili (norm.) | -0.174 | -13.91 | 1.74e-41 | 3.7e-42 |
| Ens. dinamik güvenlik | -0.041 | -3.97 | 7.45e-05 | 9.3e-05 |
| Ens. dinamik güvenlik (norm.) | -0.055 | -5.13 | 3.31e-07 | 4.11e-07 |

Tek yönlü ANOVA (tüm politikalar, bölüm başarısı): F=224.72, p=0
