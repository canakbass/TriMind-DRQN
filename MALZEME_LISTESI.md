# Malzeme listesi (Aralık 2026)

Bütçe: 7.800 TL (TYBS'de tamamı Makine/Teçhizat). Siparişte güncel fiyata ve stoka bakılmalı.
Multimetre ve havya bütçeden alınmıyor, ödünç alınacak.

## Tasarım kararları

| Karar | Seçim | Neden |
|---|---|---|
| Gövde | **3D baskı, dört tekerlekli (~11 × 10 cm)**, çizim `montaj/govde/` | Simülasyondaki araca denk boy; motor, pil ve sensör yerleri parçalara göre. Yazıcı bulunamazsa son çare hazır 4WD şasi (~26 × 19 cm; pist de büyür) |
| Motor | 4 × N20 6 V **300 rpm** (12 mm mikro metal redüktörlü) + 43 mm tekerlek | 0,2 m/s için ~90 rpm, dönüşte dış yanda ~105 rpm gerekiyor. 200 rpm olanlar bakılan mağazalarda tükenmiş; 300 rpm hız kısılarak kullanılır |
| Sürücü | TB6612FNG (her yanın iki motoru bir kanala paralel) | Yazılım hazır; DRV8833 de destekleniyor. Kanal başına sürekli sınır 1,2 A: alınacak motorun **zorlanma (stall) akımı 0,6 A'i geçmemeli**, geçerse iki TB6612 |
| Beyin | ESP32 DevKit (WROOM-32), karar laptopta | Yazılım hazır ve derlendi. Model ESP32'ye yüklenmez, UDP üzerinden laptop karar verir |
| Mesafe | 2 × HC-SR04, önde ±15° | Simülasyonda en iyi sonucu veren açı. 3D baskı gövdede yeri hazır; hazır şaside dil çubuğu + sıcak silikon, şablon `montaj/sensor_sablonu_A4.pdf` |
| IMU | MPU6050 (GY-521) | Gürültüsü simülasyonun varsayımının altında; sapma `kalibrasyon.py imu` ile çıkarılıyor |
| Güç | 2 × 18650 seri (2S, 7,4 V) üst katta + 5 V düşürücü | Yazılım PWM'i pil gerilimine göre ölçekliyor (motora sabit 6 V), 6,4 V'ta motorları kesiyor. |
| Enkoder | Yok | Gözlemde kullanılmıyor; kalibrasyon jiro ve ultrasonikle yapılıyor |

Dört küçük teker dik kenarlı 1 cm basamakta arka tekerde takılıyor (durağan denge hesabı, NOTLAR.md); gerçek pistte çıtanın iki
yanına küçük eğim konur. Alüminyum mini sumo gövdeleri **uygun değil**: yere sürtünecek kadar alçaklar.

## Liste

Fiyat ve stoklar 25 Aralık 2026'da ürün sayfalarından okundu. Mağaza sayfalarında KDV'nin dahil olduğu yazmıyor; sepette kontrol edilmeli (hariç çıkarsa ~900 TL eklenir, bütçeye yine sığar).

**voltaj.net** (1.900 TL üstü kargo ücretsiz):

| # | Parça | Adet | Birim (TL) | Toplam (TL) | Not |
|---|---|---|---|---|---|
| 1 | [N20 6 V 300 rpm redüktörlü motor (stall 350 mA, ~25 mm, 3 mm D mil)](https://www.voltaj.net/n20-300rpm-6v-dc-mikro-metal-reduktorlu-motor-pmu861) | 6 | 219,31 | 1.315,86 | 4 takılı, 2 yedek; mil boyu ve gövde eni sayfada yok |
| 2 | [N20 tekerlek](https://www.voltaj.net/n20-tekerlek) | 4 | 36,20 | 144,80 | Fotoğrafta D delikli N20 tekeri; ölçü sayfada yok (~43 × 18-19 mm bekleniyor), gelince ölçülecek |
| 3 | [ESP32 DevKit, WROOM-32, 38 pin (~56 × 28 mm)](https://www.voltaj.net/esp32-nodemcu-cp2102-38-pin-wifi-bluetooth-gelistirme-karti) | 2 | 383,48 | 766,96 | 1 yedek; stok 5 |
| 4 | [TB6612FNG çift motor sürücü](https://www.voltaj.net/tb6612fng-cift-dc-motor-surucu-modulu-pmu4589) | 2 | 131,60 | 263,20 | 1 yedek |
| 5 | [HC-SR04 ultrasonik sensör](https://www.voltaj.net/hc-sr04-arduino-ultrasonik-mesafe-sensoru-pmu182) | 4 | 61,75 | 247,00 | 2 yedek; 5 V, Echo'ya gerilim bölücü |
| 6 | [MPU6050 (GY-521)](https://www.voltaj.net/mpu6050-gyro-jiroskop-modul-arduino-uyumlu-gy-521-pmu189) | 2 | 167,07 | 334,14 | 1 yedek |
| 7 | [XTAR VC2 şarj cihazı (iki yuva bağımsız)](https://www.voltaj.net/xtar-vc2-li-ion-18650-pil-sarj-cihazi) | 1 | 901,26 | 901,26 |  |
| 8 | [2'li 18650 yuvası, kablolu](https://www.voltaj.net/18650-2-li-pil-yuvasi-pmu898) | 2 | 26,75 | 53,50 | 1 yedek; ölçü sayfada çelişkili (~75 × 41 × 20 mm bekleniyor). Gelince multimetreyle seri (7,4 V) olduğu doğrulanacak |
| 9 | [2S 13 A BMS koruma kartı](https://www.voltaj.net/2s-13a-bms-18650-lityum-pil-sarj-koruma-devresi-pmu1297) | 1 | 76,24 | 76,24 |  |
| 10 | [Mini360 ayarlı gerilim düşürücü](https://www.voltaj.net/mini360-2a-dc-dc-ayarlanabilir-voltaj-dusurucu-regulator-karti-pmu3456) | 2 | 36,59 | 73,18 | 1 yedek; ESP32'den önce 5,0 V'a ayarla |
| 11 | [M3 × 35 mm dişi-dişi aralayıcı](https://www.voltaj.net/m3-35mm-metal-disi-disi-aralayici-standoff-metal-distans) | 4 | 17,28 | 69,12 |  |
| 12 | [M3 × 20 havşa vida (10'lu)](https://www.voltaj.net/m3x20mm-yhb-vida-din965-yildiz-havsa-basli-vida-10-adet) | 1 | 6,32 | 6,32 |  |
| 13 | [M3 × 8 havşa vida (10'lu)](https://www.voltaj.net/m3x8mm-yhb-vida-din965-yildiz-havsa-basli-vida-10-adet) | 1 | 5,32 | 5,32 |  |
| 14 | [M3 somun (10'lu)](https://www.voltaj.net/m3-altikose-beyaz-celik-somun-din934-pmu4678) | 1 | 5,27 | 5,27 |  |
| 15 | [KCD11 açma-kapama anahtarı](https://www.voltaj.net/kcd11-mini-on-off-anahtar-siyah-pmu60832) | 1 | 6,08 | 6,08 |  |
| 16 | [Jumper dişi-dişi 20 cm (40'lı)](https://www.voltaj.net/jumper-kablo-disi-disi-20cm-40-adet-pmu174) | 1 | 36,59 | 36,59 |  |
| 17 | [Jumper erkek-dişi 20 cm (40'lı)](https://www.voltaj.net/jumper-kablo-erkek-disi-20cm-40-adet-pmu172) | 1 | 36,40 | 36,40 |  |
| 18 | [Direnç seti (300 parça, 30 değer)](https://www.voltaj.net/300-parca-30-cesit-direnc-seti-1-4w-pmu35235) | 1 | 104,42 | 104,42 | 2k ya da 20k çıkmazsa iki 1k / iki 10k seri bağlanır |
| 19 | [Makaron seti](https://www.voltaj.net/164-parca-renkli-makaron-seti-pmu59347) | 1 | 74,25 | 74,25 |  |
| 20 | [Kablo bağı 100 × 2,5 mm (100'lü)](https://www.voltaj.net/tct-100-m-100x25-26-siyah-standart-kablo-bagi-100-adet-pmu3674) | 1 | 23,15 | 23,15 |  |
| | **Ara toplam** | | | **4.543,06** | |

**Diğer:**

| # | Parça | Adet | Birim (TL) | Toplam (TL) | Not |
|---|---|---|---|---|---|
| 21 | [Samsung 25R 18650, 2500 mAh](https://www.pilpaketi.com/samsung-inr18650-25r-2500-mah-3.7v-li-ion-sarjli-pil) | 4 | 190,86 | 883,43 (119,99 kargo dahil) | 2 takım. Tek fatura istenirse voltaj.net'te [Orion 3200 mAh](https://www.voltaj.net/orion-18650-37v-3200mah-3c-sarj-edilebilir-li-ion-pil-pmu4501), 207,99 TL; marka denenmedi |
| 22 | Çift taraflı köpük bant | 1 | – | ~50 | Kırtasiyeden |
| 23 | 3D baskı gövde (~85 g PLA/PETG, `montaj/govde/`) | 1 | ? | ? | Okulda basılırsa ücretsiz olabilir |

**Toplam ~5.480 TL** (baskı hariç), **kalan ~2.320 TL**. Kalan; baskı, fiyat artışı ve yanan parçalar için pay. Araştırmaya göre harcanmayan kısım TÜBİTAK'a iade ediliyor (danışmana teyit ettirilecek).

Teker ölçüsü tutmazsa: [motorobit 42 × 19 mm](https://www.motorobit.com/42x19-tekerlek), tanesi 110,25 TL, 3 mm D mil.

Gövde **parçalar gelip ölçüldükten sonra** basılır: `montaj/govde/govde.py` başındaki motor, teker ve pil ölçüleri güncellenir, önce `deneme_parcasi.stl` denenir.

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

1. Mini360'ü bağlamadan önce pille besleyip multimetreyle **5,0 V'a ayarla**, sonra devreye bağla.
2. ESP32'ye yazılımı yükle, seri ekranda MPU ve WiFi mesajlarını gör (SIM2REAL.md bölüm 2).
3. Motorları bağla; `kalibrasyon.py motor 120 120` ile dört tekerin de ileri döndüğünü gör.
4. Sensörleri şablonla ±15° tak; `kalibrasyon.py izle` ile sol/sağ okumayı elle kontrol et.
5. Kalibrasyon: eksen → imu → donus → ileri; sonra `kontrol.py --kuru`, ardından gerçek denemeler.
