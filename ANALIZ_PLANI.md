# Analiz planı

Bu dosya, son test koşusundan **önce** depoya konur. Test pistlerine (tohum 5.000.000+) plan donmadan bakılmaz.
Plan 23 Aralık 2026'da, son eğitimden önce donduruldu; sonraki her değişiklik "Sapmalar" bölümüne yazılır.

## Soru

Farklı karakterde üç DRQN'i mesafeye göre ağırlıklandırmak (dinamik güvenlik), önceden seçilmiş tek bir güçlü
modele göre engel kaçınma başarısını artırıyor mu?

**Ana karşılaştırma (tek):** `dinamik − konservatif`, pist ortamında başarı oranı (çarpmadan ve süre dolmadan pistin
sonuna varma). Konservatif model, ilk deneyde (v0.1) en iyi tekil çıktığı için rakip olarak baştan sabitlendi; test
sonucuna bakılarak rakip seçilmez.

## Tasarım

| | |
|---|---|
| Eğitim tohumu | 10 (0–9), her profil için ayrı model; tohum *i*'nin topluluğu tohum *i*'nin üç modelinden kurulur |
| Eğitim uzunluğu | profil başına 5 milyon adım; son model kullanılır, ara modeller arasından seçim yapılmaz |
| Test | tohum başına aynı 1000 pist (5.000.000–5.000.999); bütün politikalar aynı pist, aynı araç parametresi, aynı gürültü |
| Ortamlar | pist (ana), koridor (ikincil, aynı simülatör ve ağ ayarı) |
| Araç | 11 cm çaplı yuvarlak gövde (`yuvarlak11`). Eğitim ve ana test bu gövdeyle; gerçek aracın gövdesiyle aynı test ikincil olarak tekrarlanır (bkz. Sapmalar) |
| Öğrenme hızı, hedef ağ aralığı | 1e-3 ve 250; yalnız doğrulama pistlerinde seçildi, üç profil için ortak ([tarama](sonuclar/ayar_taramasi/tablo.md)) |

Tohum aralıkları: eğitim 0–999, doğrulama 2.000.000+, sanal robot 3.000.000+, test 5.000.000+.

Ayar taraması adayları: öğrenme hızı {5e-4, 1e-3, 2e-3} × hedef ağ aralığı {250, 1000}; yuvarlak 11 cm araç, pist, 5 milyon adım,
model başına 300 doğrulama pisti. Kural: üç profil × 2 tohumun ortalama doğrulama başarısı en yüksek ayar seçilir. Fark 2 puandan azsa
v0.1 ayarında kalınır (lr 2e-3, hedef ağ 250). Taramada kullanılan eğitim tohumları (100, 101) son koşuda kullanılmaz.

## İstatistik

- Bağımsız tekrar birimi **eğitim tohumudur** (n = 10). Pistler tohumlar arasında ortaktır, bağımsız örnek sayılmaz.
- Ana test: tohum başına başarı farkında iki yönlü eşli t-testi, α = 0,05, %95 güven aralığı.
- Başvuruda söz verilen ANOVA: üç tekil + üç topluluk yöntemi, tohumlar tekrarlı ölçüm, Greenhouse-Geisser düzeltmeli.
- Yanında her zaman verilenler: Wilcoxon işaretli sıra testi, tohum ve pistin birlikte yeniden örneklendiği önyükleme aralığı.
- İkincil karşılaştırmalar (`analiz.py` içindeki `IKINCIL` listesi, 8 adet) Holm düzeltmesiyle verilir.
- Anlamlı çıkmayan ya da ters çıkan sonuç da aynı tabloda yayımlanır.

## Ek deneyler (betimleyici; ana sonucu değiştirmez)

| Deney | Yanıtladığı soru |
|---|---|
| `uc_konservatif`: üç konservatif modelin ortalaması | Kazanç farklı karakterlerden mi, yalnız üç model kullanmaktan mı geliyor? (Tohumlar model paylaştığı için test yapılmaz.) |
| Konservatif, 15 milyon adım, 5 tohum | Aynı toplam eğitim bütçesi tek modele verilse ne olurdu? |
| `kapi_ikili`: yalnız agresif + konservatif | Dengeli model gerekli mi? |
| `dinamik_suzgec`: kapı son 3 okumanın en küçüğüne bakar | Yankı kaybında kapının agresife kayması ne kadar zarar veriyor? |
| IMU'suz eğitim (yalnız ultrasonik), 3 profil × 10 tohum | IMU'nun katkısı var mı? |

## Test koşusu

Bütün eğitimler ve doğrulama bitti (25 Aralık 2026); test pistleri aşağıdaki listeyle bir kez açılır. Koşu yalnız teknik nedenle (çökme) ve
aynı komutla yinelenebilir. 1000 pist, 200'lük beş parça hâlinde koşulur ve birleştirilir (sonucu değiştirmez).

| Çıktı | Modeller | Ortam, araç | Politikalar |
|---|---|---|---|
| `pist` (ana) | pist, tohum 0–9 | pist, `yuvarlak11` | hepsi |
| `dortteker` | pist, tohum 0–9 | pist, `dortteker11` | kural, konservatif, dinamik |
| `imusuz` | IMU'suz, tohum 0–9 | pist, IMU kapalı | üç tekil, ortalama, en yakın ikili, dinamik |
| `koridor` | koridor, tohum 0–9 | koridor | hepsi |
| `uzun` | 15 milyon adım, tohum 0–4 | pist | konservatif |

Testten önce doğrulama pistlerinde görülenler ([tablolar](sonuclar/dogrulama/)); ana hipotez bunlara göre değiştirilmedi:
dinamik − konservatif pistte +4,7 puan (p = 0,003), koridorda −1,6 puan. Üç konservatif modelin ortalaması (%75,7) ve 15 milyon adımlık tek
konservatif (%74.5, 5 tohum) pistte dinamiğe (%73,9) denk ya da biraz üstünde: kazancın farklı karakterlerden değil, daha çok eğitim ve model
kullanmaktan gelmesi olası. Testte bu iki karşılaştırma da raporlanacak.

## Gerçek robot

- Üç politika: dinamik, konservatif, kural. Robota konan modeller doğrulama pistlerinde seçilir (`disa_aktar.py`).
- En az 3 sabit pist düzeni; politika başına en az 30 deneme. Her düzende politikaların sırası karıştırılır.
- Başarı tanımı simülasyondakiyle aynı. Deneme, pil ya da bağlantı hatası dışında iptal edilmez; iptaller sayısıyla yazılır.
- Oranlar Wilson %95 aralığıyla verilir. Politika başına 30 deneme yalnız büyük farkları (~40 puan, %80 güçle) ayırabilir;
  küçük farklar için iddia kurulmaz.

## Sapmalar

1. **23 Aralık 2026, test pistleri açılmadan:** gerçek araç dört tekerlekli ve köşeli (~11 × 10 cm) olacak. Plan bu durumda eğitimin
   tekrarını istiyordu. Yuvarlak gövdeyle eğitilmiş modeller (tohum 100, 101) köşeli gövdeyle 300 doğrulama pistinde ölçüldü; başarı farkı
   konservatifte +0,5 ± 4,1, dinamikte +1,2 ± 3,6 puan (pistler arası %95 aralık). Anlamlı bir düşüş görülmediği için eğitim tekrarlanmıyor.
   Gövde çizilince (24 Aralık 2026, `dortteker11`) aynı pistlerde yinelendi: konservatif %74,5 (yuvarlak %72,8), dinamik %80,0 (yuvarlak %76,2).
   Ana test eğitimdeki gövdeyle, ikincil test gerçek gövdeyle yapılacak. Kesin ölçüler bundan belirgin farklı çıkarsa
   aynı ölçüm yinelenir; doğrulama başarısı 5 puandan fazla düşerse eğitim yeni ölçülerle tekrarlanır.
