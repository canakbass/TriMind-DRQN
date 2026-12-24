# Simülasyondan gerçek robota geçiş rehberi

Malzemeler gelince bu sırayla ilerle. Parça listesi ve tasarım kararları: MALZEME_LISTESI.md. Her adımın yazılımı hazır ve sanal robotla denendi; donanımda değişecek
tek şey pin numaraları ile kalibrasyon değerleri.

## 0. Genel yapı

```
ESP32 (robotta)                         Laptop (canli/kontrol.py)
 2x HC-SR04 + MPU6050  --S paketi 10 Hz-->  eksen eşleme + jiro sapması
 TB6612 + 2 motor      <--A,<seq>,<eylem>--  normalize -> 3 DRQN (NumPy) -> dinamik güvenlik -> eylem
 bekçi: 400 ms komut yoksa dur              her adım CSV'ye
```

- Karar laptopta verilir: ESP32'ye model yüklemeye gerek yok, model değişince yeniden yükleme yok.
- Laptop tarafı yalnız NumPy ister (torch gerekmez). Kurulum: `uv venv -p 3.12 .venv && VIRTUAL_ENV=.venv uv pip install numpy`
- Robota konacak modeller: `modeller/robot_modeli/` (agresif/dengeli/konservatif.npz + meta.json). Hangi eğitim
  tohumunun seçildiği ve neden seçildiği meta.json'da yazıyor (test bölümlerine bakılmadan, ayrı doğrulama bölümleriyle seçildi).

## 1. Kablolama (ESP32 DevKit, WROOM-32)

| Parça | Pin | Not |
|---|---|---|
| HC-SR04 sol TRIG / ECHO | 25 / 34 | ECHO 5 V verir: **1 kΩ + 2 kΩ gerilim bölücü** ile 3,3 V'a indir (HC-SR04P ise gerekmez) |
| HC-SR04 sağ TRIG / ECHO | 33 / 35 | aynı bölücü; VCC 5 V |
| MPU6050 SDA / SCL | 21 / 22 | VCC 3,3 V, AD0 = GND (adres 0x68) |
| TB6612 PWMA / AIN1 / AIN2 | 32 / 18 / 19 | sol motor |
| TB6612 PWMB / BIN1 / BIN2 | 23 / 16 / 17 | sağ motor |
| TB6612 STBY | 4 | |
| TB6612 VM | pil (+) | motor gerilimi; VCC = 3,3 V; GND'ler ortak |
| Pil ölçümü | 36 | 20 kΩ / 10 kΩ bölücü (oran 3,0). Gerilim telafisi ve 6,4 V düşük pil kesmesi buna bağlı; yoksa `VBAT_PIN = -1` |

- DRV8833 kullanılırsa: `firmware/engel_robot/engel_robot.ino` içinde `SURUCU_TB6612 0` yap (iki kipin de derlendiği denendi).
- Pin değişirse yalnız dosyanın başındaki sabitleri değiştir. 0, 2, 5, 12, 15 numaralı pinleri motor/sensöre verme (açılışta sorun çıkarır).
- Motor yönü ters çıkarsa kablo değiştirmek yerine `SOL_TERS` / `SAG_TERS` değerini çevir.

### Sensör montajı (önemli)

- İki ultrasonik sensör önde, **±15°** açıyla dışa bakacak (sol sensör 15° sola, sağ sensör 15° sağa).
  Simülasyonda ±30° denendi, önde kör bölge bıraktığı için pistte başarı düştü (%58 → %25, kural ajanıyla); modeller ±15°'yle eğitildi.
- 3D baskı gövdede (`montaj/govde/`) sensör yerleri hazır: merkezden 5 cm önde, yerden 5,4 cm. Hazır şaside merkezden ~4,5 cm önde, yerden 3–5 cm yukarıda; zemine yankı yapmasın diye hafif yukarı bakabilir.
- MPU6050'nin takılış yönü önemli değil (kalibrasyon bulur) ama **sıkı** bağlanmalı; oynayan çip jiroyu bozar.

## 2. Yazılımı yükleme

```bash
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/engel_robot
arduino-cli upload  --fqbn esp32:esp32:esp32 -p /dev/ttyUSB0 firmware/engel_robot
arduino-cli monitor -p /dev/ttyUSB0 -c baudrate=115200
```

Seri ekranda `MPU WHO_AM_I = 0x68` ve `erişim noktası ENGEL-ROBOT, IP 192.168.4.1` görülmeli.
Robot kendi WiFi ağını açar (şifre `engel2209`); laptopu bu ağa bağla. Var olan bir ağ kullanılacaksa `ERISIM_NOKTASI 0`.

## 3. Kalibrasyon (yaklaşık 15 dk)

Hepsi `canli/robot_ayar.json` dosyasına yazar; kontrolcü her bağlantıda PWM değerlerini robota yükler.

```bash
P=.venv/bin/python
$P canli/kalibrasyon.py motor 120 120   # 1 sn ileri: iki tekerlek de İLERİ dönmeli
$P canli/kalibrasyon.py eksen           # 3 poz: düz / burun kalkık / elle sola çevirme
$P canli/kalibrasyon.py imu             # ivme sapması + gürültü ölçümü: 5 sn hareketsiz, aynı yerde 180° çevir, 5 sn
$P canli/kalibrasyon.py izle            # kontrol: düzken az≈+1.00, burun kalkınca ax>0, sola çevirince gz>0
$P canli/kalibrasyon.py donus           # sol ve sağ dönüş 1,8 rad/s olana kadar PWM ayarlar (jiro ile)
$P canli/kalibrasyon.py ileri           # duvara 1,6 m'den sürer, ultrasonikten hız: 0,20 m/s + düz gitme
```

Neden bu değerler: simülasyonda ileri 0,20 m/s, dönüş 1,8 rad/s (artı ±%20 rastgele). Gerçek araç bu aralıkta
kalırsa model eğitimde gördüğü dinamiği görür. Pil zayıfladıkça hız düşer: denemeler sırasında vbat'a bak,
belirgin düşüşte `donus` ve `ileri` adımlarını tekrarla.

IMU: MPU6050 yeterli, daha pahalı bir modele gerek yok. Simülasyon adım başına ivme gürültüsü 0,05 m/s^2,
jiro gürültüsü 0,02 rad/s ve bölüm başına aynı büyüklükte sapma varsayıyor. MPU6050'nin gürültüsü (veri sayfası:
ivme ~400 µg/√Hz, jiro ~0,005 °/s/√Hz; 44 Hz süzgeç + 100 ms ortalama) bunun altında kalır. Fabrika sapmaları ise
büyüktür (ivme x,y ±0,5, z ±0,8 m/s^2; jiro ±0,35 rad/s). Jiro sapması her açılışta, ivme sapması `imu` adımında
ölçülüp çıkarılır; ikisinden sonra kalan hata simülasyonun varsaydığı düzeye iner. `imu` adımı ölçülen gürültüyü
simülasyon değerleriyle karşılaştırıp yazar: 2 katını geçerse çip gevşek ya da titreşim var demektir.
Klon modüller (WHO_AM_I 0x70/0x98, aslında MPU6500 ailesi) aynı yazmaçları kullanır, sorun çıkarmaz.

Dönüş eylemi simülasyonda neredeyse yerinde dönüş (iç tekerlek ~0). Kalibrasyon iç tekerleği 0 bırakıp dış tekerleği ayarlar.

## 4. Deneme

```bash
$P canli/kontrol.py --kuru     # önce motorsuz: robotu elle engele yaklaştır, kararlar mantıklı mı?
$P canli/kontrol.py            # gerçek deneme
```

- Her deneme öncesi Enter; deneme sırasında **Ctrl-C robotu durdurur** ve sonucu sorar
  (b başarı / c çarpışma / s süre doldu / i iptal). 150 sn sınırı simülasyondaki test bölümüyle aynı (1500 adım).
- Adım adım kayıt: `kayitlar/<tarih>/deneme_XXX.csv` (ham sensör, gözlem, 3 modelin Q değerleri, birleşik Q,
  dinamik ağırlıklar, σQ, eylem, işlem süresi, kayıp paket). Özet: `kayitlar/denemeler.csv`.
- Her denemeden sonra toplam başarı ve %95 güven aralığı yazılır; raporda hedef 50 denemede %70.
- Robot WiFi koparsa 400 ms içinde kendiliğinden durur.

## 5. Test pisti (1/10 ölçek, simülasyonla aynı ölçüler)

| Öğe (rapordaki adı) | Simülasyonda | Gerçekte öneri |
|---|---|---|
| Şerit | 3–4 şerit, her biri 2,4–2,8 m boy, 50–70 cm en; uçlarda U dönüşü | Karton/köpük levha duvarlar (≥10 cm yükseklik, ultrasonik görsün) |
| Trafik konileri | r = 3,5 cm, 45 cm arayla, orta çizgiden ±0,1·şerit eni sağa-sola | Ters çevrilmiş karton bardak (~7 cm çap) |
| Kutular (boş yuvalar) | 6–12 cm kenarlı, yanında en az 20 cm geçit | Küçük karton kutular |
| Dik engel (10 cm → 1 cm) | 1 cm basamak; araç 35°'den yatık yaklaşırsa takılır | 1 cm çıta; iki yanına küçük eğim (küçük tekerler dik kenarı çıkamıyor) |
| Dik eğim (çıkış + iniş) | 10–20°, 30 cm çıkış + 10 cm düzlük + 30 cm iniş | Karton/kontrplak rampa |
| Yan eğim | 8–15°, 60 cm | Bir kenarı takozla kaldırılmış levha |
| Engebeli arazi | 60 cm | Halı/keçe altına kablo, kalem, çubuk |
| Hızlanma | engelsiz düz kısım | Boş bırak |

Simülasyondaki ±%20 hız, sensör açısı ±5°, yankı kaybı %5, gecikme gibi rastgeleleştirmeler gerçek pistteki
kusurları karşılamak için var; pisti milimetrik kurmaya gerek yok.

## 6. Donanım gelmeden yazılımı deneme (sanal robot)

`canli/sanal_robot.py` ESP32 ile aynı UDP protokolünü konuşur; içinde pist simülasyonu çalışır. Laptop tarafı
gerçek robottan farkını bilmez.

```bash
# terminal 1
$P canli/sanal_robot.py --montaj=-Y,-Z,+X           # çip tuhaf takılmış gibi
# terminal 2
$P canli/kalibrasyon.py eksen --sanal --ayar /tmp/a.json   # montajı bulmalı
$P canli/kontrol.py --sanal --bolum 50 --ayar /tmp/a.json  # bölüm sonuçları otomatik gelir
```

`tests/uctan_uca.py` bunu otomatik yapar ve sonuçları doğrudan simülasyon değerlendirmesiyle karşılaştırır.

## 7. Sorun giderme

| Belirti | Olası neden |
|---|---|
| `robottan yanıt yok` | Laptop ENGEL-ROBOT ağına bağlı değil; güvenlik duvarı UDP 4210'u kesiyor |
| `az ~ +9.8 değil` uyarısı | `kalibrasyon.py eksen` yapılmamış ya da robot eğik zeminde |
| Ultrasonik hep 2.00 | ECHO bölücü yanlış, TRIG/ECHO yer değiştirmiş, sensör 5 V almıyor |
| Ultrasonik zıplıyor | Sensörler birbirini duyuyor (yazılım 12 ms bekliyor; gerekirse `mesgul(12)` değerini artır) ya da zemine bakıyor |
| Kalibrasyonda "ters yöne döndürüyor" | Sol/sağ motor yer değiştirmiş ya da `*_TERS` ayarı |
| Robot düz gitmiyor | `kalibrasyon.py ileri` tekrarı; tekerlek kayması/sürtünme |
| Kayıp paket çok | Laptop–robot mesafesi, kalabalık 2,4 GHz kanal; `kayip_toplam` sütununa bak |
| Model sürekli dönüyor | Sensör açıları/montaj yönü (sol sensör gerçekten solda mı?): `kalibrasyon.py izle` ile elle kontrol |
