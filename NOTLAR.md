# Engel kaçınma (2209-A) — çalışma notları

## Yapı
- `src/engel/sim.py`      : vektörlü 2B simülatör (koridor + kutular, 10 cm araç, 2 ultrasonik + 6 eksen IMU, alan rastgeleleştirme)
- `src/engel/drqn.py`     : DRQN (LSTM), dizi tekrar belleği, Double DQN kaybı
- `src/engel/train.py`    : tek ajan eğitimi (`--profile agresif|dengeli|konservatif --seed N`)
- `src/engel/ensemble.py` : tekil modeller + 3 birleştirme yöntemi, eşleştirilmiş test, sigmaQ
- `src/engel/render.py`   : kuşbakışı video (mp4/gif) + son kare png
- `tools/kaggle_job.py`   : src/'yi tek betiğe gömüp Kaggle'da CPU çekirdeğinde çalıştırır, çıktıyı `kaggle/jobs/<ad>/cikti/`'ya indirir
- `tests/`                : hızlı yerel kontroller (yalnız numpy)

## Kararlar (7 Aralık 2026)
- Unity ML-Agents yerine kendi Python simülatörümüz: ~200 bin adım/sn, Kaggle'ın hazır torch'u yeter.
  Sonuç raporunda gerekçe: eğitim hızı ve tekrarlanabilirlik; rapordaki sensör modeli ve rastgeleleştirme korunarak.
- Sensör montajı ±30°: kural ajanıyla ±45°'ten belirgin iyi (dar koni: %64 vs %54, 3000 bölüm) — `tests/sensor_acisi.py`.
- HC-SR04 koni yarı açısı belirsiz → her bölümde 7,5°–15° arası rastgele.
- Kural tabanlı referans ajan (eşik 0,2 m): gürültülü ortamda ~%50 başarı — `tests/kural_ajan.py`.

## Kaggle
Kaggle Python 3.13, torch 2.11 CPU, ffmpeg var; 4 çekirdek. Eğitim ~4.300 adım/sn (tek iş, 4 çekirdek).

## İlk tam deney (7 Aralık 2026) — sonuclar/v0.1/koridor/tablo.md, sonuclar/basari_grafik.png
3 profil × 3 tohum, 3M adım, lr 0,002, γ 0,97; 500 eşleştirilmiş test bölümü/tohum (test tohumları 1.000.000+).
- En iyi tekil: temkinli DRQN %89,5. Dinamik güvenlik topluluğu %85,3 (en iyi topluluk), en iyi tekilden anlamlı düşük (McNemar p≈1e-4).
- Topluluklar kural ajanını (%69,4), dengeliyi (%68,7) ve üyelerin ortalamasını geçiyor; tohumlar arası std daha düşük (0,008 vs 0,015; yalnız 3 tohum).
- σQ kritik/güvenli neredeyse aynı → kritik durumda uyuşmazlık artmıyor.
- Kural ajanının std'si 0: test bölümleri tohumlar arasında aynı, kural ajanı tohuma bağlı değil.

## Virajlı pist (7 Aralık 2026) — src/engel/pist.py, varsayılan ortam artık `--env pist`
Başvurudaki Unity parkurunun ~1/10 ölçekli karşılığı (İKA ~1 m, araç 11 cm). Rapordaki ön çalışma cümlesi:
"Dik Engel (10 cm), Yan eğim, Hızlanma, Trafik Konileri, Engebeli Arazi ve Dik eğim (çıkış ve iniş)".
- 3-4 şerit × 2,4-2,8 m, genişlik 50-70 cm, U dönüşler (başvuru görselindeki kıvrımlı yapı)
- Altı öğe her pistte bir kez, rastgele sırayla: 1 cm basamak (düz+ileri değilse takılır), yan eğim 8-15° (aşağı kayma),
  hızlanma (engelsiz düzlük; eylem kümesinde gaz yok), koni slalomu, engebe (IMU titreşimi, hız ×0,7), rampa 10-20° (çıkışta yavaşlar)
- Basamak/rampa/engebe ultrasonik sensörün altında: yalnız IMU ile hissedilir
- Eğitim: pistte rastgele noktadan başlangıç, 400 adım; test: pistin başından, 1500 adım
- Süre dolması kesme sayılır (önyükleme sürer), yalnız çarpışma/başarı gerçek son
- Kâhin sürücü (orta çizgi takibi, sensörsüz) virajlarda/arazide çarpmıyor; çarpışmaları kutu/koni kaynaklı (tests/pist_kontrol.py, pist_yok.py)
- Eski düz koridor: `--env koridor` (ilk deney sonuçları onunla)

### Pilot ve düzeltmeler (7 Aralık 2026)
- Pilot (1M adım, 100 bölüm): tekil %2-13, ensemble %14-23 tam pist; çarpışmaların çoğu konilerde, kural ajanı da öyle.
- Slalom dizilişi geçilemezdi (koniler ±0,2W, 27 cm arayla → ±4,5 cm kanal). Yeni: ±0,1W, 45 cm ara, koni r=3,5 cm (gerçekte karton bardak).
- Pistte sensör açısı (kural ajanı, 400 bölüm): ±10 %53, ±15 %58, ±20 %48, ±25 %36, ±30 %25 → pist varsayılanı ±15°.
  Koridorda ±15 ile ±30 yakındı; ±45 kötüydü. Fiziksel montaj: ±15°.
- Tam eğitim: 3 profil × 3 tohum × 5M adım, Kaggle çekirdekleri engel-pist-s0/1/2.

## Pist deneyi sonucu (7 Aralık 2026) — sonuclar/v0.1/pist/
3 profil × 3 tohum × 5M adım, sensör ±15°, 500 eşleştirilmiş test bölümü/tohum (pistin başından).
- Dinamik güvenlik topluluğu %76,3 (std 0,016) > en iyi tekil temkinli %67,7 (std 0,023): +8,7 puan, McNemar p≈4e-9.
  6 topluluk varyantı denendi; Bonferroni (×6) sonrası da anlamlı. Dinamik yöntem raporda önceden tanımlıydı.
- Kural ajanı %58,2; dengeli %44,7 (std 0,123); agresif %6,4.
- Çarpışmalar çoğunlukla koni ve kutularda; iyi modeller basamak/rampa/engebede neredeyse hiç çarpmıyor.
- Rapordaki %80 simülasyon ölçütü pistte karşılanmadı (en iyi %76,3); koridorda karşılandı.

## Sim2real hazırlığı (7 Aralık 2026) — rehber: SIM2REAL.md
Karar laptopta: ESP32 sensör okur/motor sürer, UDP 10 Hz; laptop NumPy topluluğuyla karar verir (torch gerekmez).
- src/engel/politika.py: torch'suz DRQN + birleştirme; simülasyon değerlendirmesi, video ve robot aynı kodu kullanır.
- Kaggle engel-disa-aktar (src/engel/disa_aktar.py): 9 model npz'ye çevrildi.
  - NumPy-PyTorch Q farkı en çok 3e-4, eylem uyumu %100.
  - NumPy topluluğu önceki 100 test bölümünü 3 tohumda da birebir tekrarladı.
- Robota konan tohum AYRI doğrulama bölümleriyle (300, tohum 2.000.000+) seçildi: s0 %75,7, s1 %76,3, s2 %78,0 → s2.
  modeller/robot_modeli/ (+ meta.json). Test bölümlerine bakılarak seçilmedi.
- gy işareti: simülasyonda burun kalkarken gy>0, sağ-el gövde ekseninde gy<0 → normalize_raw çeviriyor.
- canli/: kontrol.py (gerçek zamanlı + CSV kayıt + 50 deneme takibi), kalibrasyon.py (eksen/donus/ileri/izle/motor),
  sanal_robot.py (ESP32 protokolüyle simülasyon), robot_ayar.json.
- firmware/engel_robot: TB6612 ve DRV8833 seçenekleri, arduino-cli esp32 3.3.11 ile derlendi (%72 flash).
- Sanal denemeler (tests/uctan_uca.py, IMU çipi -Y,-Z,+X montajlı, jiro sapmalı):
  - Kalibrasyon montajı doğru buldu.
  - 30 bölümde UDP yolu %83,3, doğrudan simülasyon %80; 29/30 bölümde aynı sonuç; karar ~1 ms.
  - %5 paket kaybıyla %76,7.
- Video: sonuclar/v0.1/pist/videolar/dinamik_guvenlik.mp4, gif/dinamik_guvenlik_3x.gif.
- Laptop ortamı: .venv (numpy, scipy, matplotlib); çalıştırma `.venv/bin/python ...`
- IMU (21 Aralık 2026): MPU6050 yeterli. Gürültüsü simülasyonun varsayımının (ivme 0,05 m/s^2, jiro 0,02 rad/s) altında;
  ama fabrika ivme sapması ±0,5 m/s^2 (≈3° eğim kadar). `kalibrasyon.py imu` eklendi: iki hareketsiz poz, arada 180°
  çevirme → zemin eğimi sapmadan ayrılır. Sanal robotta (çip sapması 0,45/−0,6/0,35) doğru bulundu; uçtan uca 30 bölüm
  %86,7 UDP / %80 doğrudan, 28/30 aynı sonuç.
- Enkoder gerekmiyor (21 Aralık 2026): gözlemde yok, kalibrasyon jiro + ultrasonikle yapılıyor.
- Malzeme listesi (21 Aralık 2026): MALZEME_LISTESI.md. 4 tekerlekten çekişli N20 150 rpm + 43 mm tekerlek, TB6612, ESP32,
  2×HC-SR04, MPU6050, 2S 18650 + MP1584. Yaklaşık 5.250 TL çekirdek, ölçü aletleriyle 6.350 TL. Yazılıma pil gerilimi telafisi
  (motora sabit 6 V) ve 6,4 V kesme eklendi. Açık: teçhizat/sarf kalemi sorusu, 3D yazıcı erişimi, gerçek araç boyu.
- GitHub (22 Aralık 2026): https://github.com/canakbass/TriMind-DRQN (public). Şasi: Pololu Zumo + 2×N20 300 rpm; sensör tutucu dil çubuğu + silikon, şablon montaj/sensor_sablonu_A4.pdf.

## Baştan yapım (22 Aralık 2026)
- v0.1 etiketi: eski kod + eski sonuçlar (sonuclar/v0.1). Eski pist.py/envs.py/ensemble.py kaldırıldı.
- sim.py: tek ortam (ParkurEnv); koridor = tek şerit, yalnız kutu. AracConfig: daire ya da dikdörtgen gövde, sensör konumu/açısı/yüksekliği.
- Ultrasonik: zemin/rampa yankısı ve yanlış kısa okuma (bölüm başına rastgele olasılık); aralıklar tahmin, gerçek sensörle ölçülüp daraltılacak.
- v_donus 0,06 -> 0,077 (iç teker durunca v = w * iz / 2).
- drqn.py: ısınma maskesi yalnız bölüm ortasından başlayan dizilerde.
- Test kipi: her bölümün pisti, aracı ve bütün gürültüsü kendi tohumundan; politikalar birebir aynı koşulda karşılaştırılıyor.
- Tohum aralıkları ve istatistik: ANALIZ_PLANI.md.
- Ayar taraması (22 Aralık 2026, 15:40): Kaggle engel-ayar-{5e-4,1e-3,2e-3}-{250,1000}, her biri 3 profil × tohum 100-101, 5M adım.
  Sonuç: `python3 tools/kaggle_job.py ayar-<lr>-<hedef> --wait` ile iner; karar kuralı ANALIZ_PLANI.md'de.
- Tarama bitti (23 Aralık 2026): 1e-3 / 250 seçildi (%47,4; v0.1 ayarı %40,5). Tablo: sonuclar/ayar_taramasi/tablo.md. Son koşu tohumları 0-9.
- Son eğitim (23 Aralık 2026, 21:28): Kaggle engel-son-{0..4}; iş k tohum 2k ve 2k+1'i eğitir (pist, IMU'suz pist, koridor × 3 profil, 5M adım).
  Sıradaki: 15M adımlık konservatif (tohum 0-4), sonra doğrulama; test pistleri (5.000.000+) şasi kesinleşince.
- Mekanik uyarı: iki tekerlekli yuvarlak gövde dik kenarlı 1 cm çıtayı çıkamaz (43 mm tekerde gereken sürtünme katsayısı ~1,6; h/r'den hesap).
  Çözüm adayları: çıtanın kenarlarını eğimli yapmak, çıtayı ~5 mm'ye indirmek ya da dört tekerden çekiş.
- Karar (23 Aralık 2026): araç DÖRT tekerlekli olacak (öncelik 3D baskı, olmazsa hazır 4WD şasi). Durağan denge hesabı, dik 1 cm basamakta
  gereken sürtünme (ön / arka teker): 43 mm teker + 48 mm aks arası 0,37 / çıkamıyor; aynı araç 5 mm basamakta 0,28 / 0,60; 65 mm teker + 115 mm aks arası
  1 cm'de 0,35 / 0,57. Küçük dört tekerde darboğaz arka teker. Dış ölçü ~9 × 9 cm, köşeler 11 cm'lik dairenin dışında (yarıçap ~64 mm):
  son eğitim dikdörtgen gövdeyle tekrarlanacak; engel-son-0..4 (yuvarlak gövde) yalnız doğrulama pistlerinde prova sayılır.
- Başvuruyla karşılaştırma: ANOVA sözü var (tohum düzeyinde tekrarlı ölçüm ANOVA eklenecek). Başvurudaki "topluluğun σQ'su tekilden düşük" hipotezi
  yazıldığı hâliyle sınanamaz: σQ modeller arası ölçü, tek modelde tanımsız.
- Düzeltme (23 Aralık 2026): köşeli gövde için yeniden eğitim gerekmiyor (ölçüldü, ANALIZ_PLANI.md Sapmalar 1); engel-son-0..4 prova değil, asıl eğitim.
  Basamak simülasyonda değişmiyor; gerçek pistte çıtanın iki yanına küçük eğim konacak.
- 24 Aralık 2026: son eğitim bitti, 90 model indi (kaggle/jobs/son-*). Tekil doğrulama ortalamaları (10 tohum): pist konservatif %69,2, dengeli %48,4,
  agresif %8,1; IMU'suz konservatif %54,3; koridor konservatif %76,9. 15M konservatif: engel-uzun-{0,1}.
- Dört teker gövde çizildi (montaj/govde/govde.py): 106 × 98 × 82 mm, yerden 13,5 mm; parça ölçüleri varsayım, gelince deneme_parcasi.stl ile denenecek.
- 25 Aralık 2026: doğrulama sonuçları sonuclar/dogrulama/ altında. Test koşusu: Kaggle engel-test-{0..4} (parça k: pist 5.000.000 + 200k), liste ANALIZ_PLANI.md'de.
