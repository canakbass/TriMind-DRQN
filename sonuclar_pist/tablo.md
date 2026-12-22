| Politika | Başarı (ort.) | Tohumlar arası std | Çarpışma | Tamamlanan pist | σQ kritik | σQ güvenli |
|---|---|---|---|---|---|---|
| Kural tabanlı | 0.582 | 0.000 | 0.406 | 0.76 | 0.297 | 0.324 |
| DRQN agresif | 0.064 | 0.003 | 0.936 | 0.32 | 0.283 | 0.301 |
| DRQN dengeli | 0.447 | 0.123 | 0.553 | 0.67 | 0.269 | 0.272 |
| DRQN temkinli | 0.677 | 0.023 | 0.317 | 0.82 | 0.247 | 0.240 |
| Ens. ortalama | 0.627 | 0.046 | 0.371 | 0.80 | 0.273 | 0.301 |
| Ens. ortalama (norm.) | 0.640 | 0.023 | 0.356 | 0.80 | 0.268 | 0.295 |
| Ens. en yakın ikili | 0.656 | 0.078 | 0.342 | 0.82 | 0.258 | 0.265 |
| Ens. en yakın ikili (norm.) | 0.556 | 0.031 | 0.443 | 0.75 | 0.260 | 0.266 |
| Ens. dinamik güvenlik | 0.763 | 0.016 | 0.231 | 0.87 | 0.267 | 0.287 |
| Ens. dinamik güvenlik (norm.) | 0.720 | 0.020 | 0.271 | 0.85 | 0.266 | 0.287 |

En iyi tekil DRQN'e karşı (eşleştirilmiş, aynı test bölümleri):

| Politika | Başarı farkı | t | p (t-testi) | p (McNemar) |
|---|---|---|---|---|
| Kural tabanlı | -0.095 | -6.01 | 2.38e-09 | 3.12e-09 |
| Ens. ortalama | -0.050 | -3.22 | 0.0013 | 0.0015 |
| Ens. ortalama (norm.) | -0.037 | -2.30 | 0.0215 | 0.024 |
| Ens. en yakın ikili | -0.021 | -1.36 | 0.174 | 0.188 |
| Ens. en yakın ikili (norm.) | -0.121 | -7.71 | 2.33e-14 | 3.39e-14 |
| Ens. dinamik güvenlik | +0.087 | 5.96 | 3.06e-09 | 3.96e-09 |
| Ens. dinamik güvenlik (norm.) | +0.043 | 2.91 | 0.00372 | 0.00428 |

Çarpışmaların öğelere dağılımı (3 tohum toplamı):

| Politika | dik_engel | engebe | hizlanma | koniler | kutular | rampa_cikis | rampa_inis | yan_egim | yok |
|---|---|---|---|---|---|---|---|---|---|
| Kural tabanlı | 0 | 0 | 0 | 300 | 252 | 0 | 0 | 33 | 24 |
| DRQN agresif | 1 | 128 | 73 | 276 | 210 | 41 | 28 | 100 | 547 |
| DRQN dengeli | 0 | 0 | 4 | 300 | 193 | 3 | 1 | 47 | 281 |
| DRQN temkinli | 0 | 0 | 0 | 313 | 135 | 0 | 0 | 0 | 28 |
| Ens. ortalama | 0 | 3 | 0 | 197 | 211 | 1 | 0 | 35 | 109 |
| Ens. ortalama (norm.) | 0 | 4 | 3 | 176 | 183 | 0 | 0 | 28 | 140 |
| Ens. en yakın ikili | 0 | 1 | 0 | 245 | 168 | 1 | 0 | 1 | 97 |
| Ens. en yakın ikili (norm.) | 0 | 1 | 5 | 311 | 205 | 3 | 0 | 34 | 106 |
| Ens. dinamik güvenlik | 0 | 0 | 0 | 140 | 169 | 0 | 0 | 7 | 30 |
| Ens. dinamik güvenlik (norm.) | 0 | 0 | 0 | 174 | 200 | 0 | 0 | 6 | 27 |

Tek yönlü ANOVA (tüm politikalar, bölüm başarısı): F=285.73, p=0
