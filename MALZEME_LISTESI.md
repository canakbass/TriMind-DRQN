# Malzeme listesi (Aralık 2026)

Bütçe: 7.800 TL (TYBS'de tamamı Makine/Teçhizat). Fiyatlar Aralık 2026'da Türk mağazalarında yapılan aramadan,
KDV dahil, yaklaşık. Bazı ilanlar eski olabilir; siparişte güncel fiyata ve stoka bakılmalı.
Multimetre ve havya bütçeden alınmıyor, ödünç alınacak.

## Tasarım kararları

| Karar | Seçim | Neden |
|---|---|---|
| Gövde | **3D baskı, dört tekerlekli (~11 × 10 cm)**, çizim `montaj/govde/` | Simülasyondaki araca denk boy; motor, pil ve sensör yerleri parçalara göre. Yazıcı bulunamazsa son çare hazır 4WD şasi (~26 × 19 cm; pist de büyür) |
| Motor | 4 × N20 6 V **200 rpm** (12 mm mikro metal redüktörlü) + 43 mm tekerlek | 0,2 m/s için ~90 rpm, dönüşte dış yanda ~105 rpm gerekiyor; 200 rpm yük altında pay bırakır. 150 rpm de olur |
| Sürücü | TB6612FNG (her yanın iki motoru bir kanala paralel) | Yazılım hazır; DRV8833 de destekleniyor. Kanal başına sürekli sınır 1,2 A: alınacak motorun **zorlanma (stall) akımı 0,6 A'i geçmemeli**, geçerse iki TB6612 |
| Beyin | ESP32 DevKit (WROOM-32), karar laptopta | Yazılım hazır ve derlendi. Model ESP32'ye yüklenmez, UDP üzerinden laptop karar verir |
| Mesafe | 2 × HC-SR04, önde ±15° | Simülasyonda en iyi sonucu veren açı. Tutucu: dil çubuğu + sıcak silikon, şablon `montaj/sensor_sablonu_A4.pdf` |
| IMU | MPU6050 (GY-521) | Gürültüsü simülasyonun varsayımının altında; sapma `kalibrasyon.py imu` ile çıkarılıyor |
| Güç | 2 × 18650 seri (2S, 7,4 V) üst katta + 5 V düşürücü | Yazılım PWM'i pil gerilimine göre ölçekliyor (motora sabit 6 V), 6,4 V'ta motorları kesiyor. |
| Enkoder | Yok | Gözlemde kullanılmıyor; kalibrasyon jiro ve ultrasonikle yapılıyor |

Dört küçük teker dik kenarlı 1 cm basamakta arka tekerde takılıyor (durağan denge hesabı, NOTLAR.md); gerçek pistte çıtanın iki
yanına küçük eğim konur. Alüminyum mini sumo gövdeleri **uygun değil**: yere sürtünecek kadar alçaklar.

## Liste

| # | Parça | Adet | Birim (TL) | Toplam (TL) | Not |
|---|---|---|---|---|---|
| 1 | 3D baskı gövde (3 parça + ölçü deneme parçası, PLA ya da PETG) | 1 | ? | ? | Okulda basılırsa ücretsiz olabilir; sorulacak |
| 2 | N20 6V 200 rpm mikro metal redüktörlü motor | 6 | ~175 | 1.050 | 4 takılı, 2 yedek (dişli kutusu kırılabiliyor) |
| 2b | 43 × 19 mm N20 tekerlek (3 mm D mil) | 4 | ? | ? | Fiyat link taramasında yazılacak |
| 3 | ESP32 DevKit V1 (WROOM-32, USB'li) | 2 | ~360 | 720 | 1 yedek; ters besleme ya da kısa devrede yanıyor |
| 4 | TB6612FNG çift motor sürücü | 2 | ~180 | 360 | 1 yedek |
| 5 | HC-SR04 ultrasonik sensör | 4 | ~50 | 200 | 2 yedek |
| 6 | MPU6050 GY-521 | 2 | ~200 | 400 | 1 yedek (klon kalitesi değişken) |
| 7 | 18650 Li-ion hücre, marka (LG/Samsung), 2500 mAh+ | 4 | ~150 | 600 | 2 takım: biri şarjdayken diğeriyle deneme |
| 8 | 18650 2'li şarj cihazı (hücre başına ayrı) | 1 | ~300 | 300 | Hücreler yuvadan çıkarılıp şarj edilir |
| 9 | 2'li 18650 yuvası (seri, anahtarlı) + 2S koruma kartı (BMS) | 1+1 | ~100+~100 | 200 | Donanım koruması; yazılımda ayrıca kesme var |
| 10 | MP1584 ayarlanabilir voltaj düşürücü (5 V'a ayarlanacak) | 2 | ~45 | 90 | ESP32 ve sensörleri besler; 1 yedek |
| 11 | M3 vida-somun seti + M3 × 35 mm dişi-dişi aralayıcı (4) + kablo bağı | 1 | ~150 | 150 | Katlar arası; vida boyları `montaj/govde/govde.py` başında |
| 12 | Bağlantı: erkek/dişi pin başlığı, jumper kablo seti, direnç seti (1k, 2k, 10k, 20k), makaron, JST/XT30 konnektör, çift taraflı köpük bant | – | – | ~450 | Kablolama |
| | **Toplam** (gövde ve teker hariç) | | | **~4.520** | |
| | **Kalan** | | | **~3.280** | Gövde, teker, fiyat artışı ve yanan parçalar için pay; araştırmaya göre harcanmayan kısım TÜBİTAK'a iade ediliyor (danışmana teyit ettirilecek) |

Test pisti (karton/köpük levha duvarlar, karton bardak koniler, 1 cm çıta, kontrplak rampa, halı parçası) ucuzdur
ve teçhizat sayılmaz; bütçeye yazılmadan karşılanabilir (SIM2REAL.md bölüm 5).

## Siparişten önce sorulacaklar (danışman)

1. Sensör, motor, pil, kablo gibi parçalar Makine/Teçhizat kaleminden alınabiliyor mu, yoksa Tüketim/Sarf kalemine
   aktarma mı gerekiyor?
2. Bulunan kaynaklara göre faturalar yürütücü (ya da ortak) adına kesilmeli, kurumsal fatura kabul edilmiyor (teyit edilecek). Pazar yeri
   satıcılarında (Trendyol vb.) e-fatura kesilip kesilmediği sipariş öncesi kontrol edilmeli.
3. Demirbaş kaydı gerekiyor mu (ESP32 gibi kalıcı parçalar)?

## Ölçüler ve simülasyon uyumu

- Modeller 11 cm çaplı yuvarlak gövdeyle eğitildi. ~11 × 10 cm köşeli gövdeyle ölçüldü, başarı düşmedi (ANALIZ_PLANI.md, Sapmalar 1).
- Sensörler: simülasyonda çıkış noktaları merkezden 4,5 cm önde ve ±1,2 cm yanda. İki HC-SR04 kartı (her biri 4,5 cm)
  oraya sığmıyor; şablondaki Λ düzeninde açılar aynı, çıkış noktaları ±2,2 cm yanda (~1 cm fark).
- Araç toplanınca boy ve sensör konumları ölçülür. Fark sonucu etkileyecek gibiyse modeller gerçek ölçülerle Kaggle'da
  yeniden eğitilir (aynı tarif, birkaç saat).
- Pil (2 × 18650, ~95 g) üst katta ortaya; ağırlık merkezi ortada olursa rampada burun kalkmaz.

## Montaj sırası (parçalar gelince)

1. MP1584'ü bağlamadan önce pille besleyip multimetreyle **5,0 V'a ayarla**, sonra devreye bağla.
2. ESP32'ye yazılımı yükle, seri ekranda MPU ve WiFi mesajlarını gör (SIM2REAL.md bölüm 2).
3. Motorları bağla; `kalibrasyon.py motor 120 120` ile dört tekerin de ileri döndüğünü gör.
4. Sensörleri şablonla ±15° tak; `kalibrasyon.py izle` ile sol/sağ okumayı elle kontrol et.
5. Kalibrasyon: eksen → imu → donus → ileri; sonra `kontrol.py --kuru`, ardından gerçek denemeler.
