# TriMind-DRQN

**Üç akıl, tek karar: kamerasız, lidarsız, yalnızca iki ultrasonik sensör ve bir IMU ile engel kaçınma.**

TriMind-DRQN, farklı karakterlerde eğitilmiş üç derin tekrarlayan Q-ağını (DRQN) tek bir sürücüye dönüştürür.
**Agresif** ajan hızlı ilerlemek ister, **konservatif** ajan çarpmamayı önemser, **dengeli** ajan ikisinin arasındadır.
**Dinamik güvenlik** birleştirmesi duruma göre söz hakkını değiştirir: açık alanda cesur ajan öne çıkar, engel
yaklaştıkça temkinli ajanın ağırlığı artar.

- Basamak, rampa, yan eğim, engebe ve koni slalomu içeren virajlı pistte **%76,3 başarı**. Üç eğitim tohumunun
  üçünde de en iyi tekil modelden yüksek: ortalama **+8,7 puan** (tohum düzeyinde p ≈ 0,03; yalnız 3 tohum).
- Toplam 8 sayılık gözlem: 2 mesafe + 3 ivme + 3 açısal hız; LSTM bellekli ağ.
- Robot yazılımı hazır, donanımda henüz denenmedi: ESP32 yazılımı, otomatik kalibrasyon, laptopta yalnız NumPy ile
  ~1 ms hesap süresi (ağ gecikmesi hariç).

> TÜBİTAK 2209-A Üniversite Öğrencileri Araştırma Projesi: *Ensemble Reinforcement Learning (ERL) Destekli Deep
> Recurrent Q-Network (DRQN) Mimarisine Dayalı, Minimal Sensör Konfigürasyonuna Sahip Adaptif Engel Kaçınma Algoritması*

![Dinamik güvenlik topluluğu pisti çarpmadan bitiriyor (3 kat hızlı)](sonuclar/v0.1/pist/gif/dinamik_guvenlik_3x.gif)

*Dinamik güvenlik topluluğu 4 şeritlik pisti 91,7 saniyede çarpmadan bitiriyor (3 kat hızlı). Üst satırda o anki
bölge, eğim/yatış ve "temkinli ağırlığı" (konservatif modelin payı, 0 → 0,67) görülüyor. Bu bölüm, 30 tohum
arasından ilk başarılı olan seçilerek kaydedildi; ortalama davranış için aşağıdaki tabloya bakın.*

## Sonuçlar (simülasyon, v0.1)

> Bu bölümdeki sayılar ilk sürüme ([v0.1](https://github.com/canakbass/TriMind-DRQN/tree/v0.1)) aittir ve o etiketteki
> kodla üretildi. Simülatör ve öğrenme kodu sonradan düzeltildi (aşağıda); deneyler 10 eğitim tohumuyla, önceden
> yazılmış bir [analiz planıyla](ANALIZ_PLANI.md) baştan koşulacak ve bu bölüm değişecek.

Test pisti, başvurudaki parkurun ~1/10 ölçekli karşılığı: 3–4 şerit, U dönüşler; her pistte **1 cm basamak** (10 cm
dik engelin ölçekli hâli), **yan eğim** 8–15°, **hızlanma** bölgesi (engelsiz düzlük; araçta ayrı gaz eylemi yok), **trafik konisi** slalomu, **engebeli arazi** ve
**rampa** (10–20° çıkış + iniş), boş yuvalarda kutu engeller. Her bölümde pist rastgele üretiliyor.

![Rastgele pist örnekleri](sonuclar/v0.1/pist/pist_ornekleri.png)

3 profil × 3 eğitim tohumu × 5 milyon adım; her tohum için aynı 500 test bölümünde eşleştirilmiş karşılaştırma
(test tohumları eğitimdekilerden ayrı). Tamamı: [sonuclar/v0.1/pist/tablo.md](sonuclar/v0.1/pist/tablo.md).

| Politika | Başarı | Tohumlar arası std | Tamamlanan pist |
|---|---|---|---|
| Kural tabanlı (eşik 0,2 m) | %58,2 | 0,000 | %76 |
| DRQN agresif | %6,4 | 0,003 | %32 |
| DRQN dengeli | %44,7 | 0,123 | %67 |
| DRQN konservatif (en iyi tekil) | %67,7 | 0,023 | %82 |
| Topluluk: ağırlıksız ortalama | %62,7 | 0,046 | %80 |
| Topluluk: en yakın ikili | %65,6 | 0,078 | %82 |
| **Topluluk: dinamik güvenlik** | **%76,3** | **0,016** | **%87** |

![Başarı grafiği](sonuclar/v0.1/pist/basari_grafik.png)

- Dinamik güvenlik, en iyi tekil modeli (konservatif) üç tohumda da geçiyor: +11,2 / +8,6 / +6,2 puan; her tohumun
  kendi eşleştirilmiş McNemar testinde p ≤ 0,017. Tohumlar birlikte ele alınınca p ≈ 0,03 (t-testi, 2 serbestlik
  derecesi). Üç tohum az; daha fazla tohumla tekrar planlanıyor. Dinamik güvenlik yöntemi ve sabitleri başvuruda ve
  ilk deneyde önceden tanımlıydı.
- Kalan çarpışmalar çoğunlukla koni ve kutularda; iyi modeller basamak, rampa ve engebede neredeyse hiç çarpmıyor.
  Kural tabanlı ajan da (IMU kullanmıyor) bu öğelerde çarpmıyor; yani bu öğeler şu hâliyle IMU'nun katkısını
  ölçmeye yetmiyor. IMU'nun etkisi ayrı bir deneyle sınanacak.
- Başvurudaki %80 simülasyon başarı ölçütü pistte **karşılanmadı** (en iyi %76,3).
- Daha basit düz koridorda (ilk deney, [sonuclar/v0.1/koridor/tablo.md](sonuclar/v0.1/koridor/tablo.md)) sonuç tersti: en iyi tekil model
  %89,5, dinamik güvenlik %85,3. İki deney birebir karşılaştırılamaz: koridor daha eski kodla (süre dolması bölüm
  sonu sayılıyordu), 3M adımla ve ±30° sensörle koştu. Koridor güncel kodla yeniden koşulacak.

| Konservatif | Dengeli | Agresif |
|---|---|---|
| ![](sonuclar/v0.1/pist/gif/konservatif_s0_3x.gif) | ![](sonuclar/v0.1/pist/gif/dengeli_s0_3x.gif) | ![](sonuclar/v0.1/pist/gif/agresif_s2_3x.gif) |

### v0.1'den sonra değişenler

- **Tek simülatör:** koridor ve pist aynı fizik ve sensör kodunu kullanıyor; araç gövdesi, sensör yeri ve hızlar tek yerde.
- **Ultrasonik modeli zorlaştı:** zemin ve rampa yankısı, yanlış kısa okuma, motor titreşimi eklendi.
- **Öğrenme hatası giderildi:** bölümlerin ilk 10 adımı kayba hiç girmiyordu.
- **İstatistik tohum düzeyinde:** aynı pistleri birkaç kez bağımsız örnek sayan testler kaldırıldı.
- **Testler:** geometri, sensör, IMU işaretleri, dizi belleği, kayıp ve istatistik için otomatik testler.

## Yöntem

- **Gözlem (8):** sol/sağ ultrasonik (÷2 m), ivme x,y,z (÷g), jiro x,y,z (÷1,8 rad/s); 10 Hz.
- **Eylem (3):** ileri (0,2 m/s), sola dön, sağa dön (1,8 rad/s; iç teker durur).
- **Ağ:** Linear(8→64) → LSTM(64) → Linear(64) → Q(3). Gizli durumlu dizi tekrar belleği (40 adım, 10 adım ısınma),
  Double DQN, Huber kaybı, γ = 0,97, 64 paralel ortam.
- **Profiller (ödül ağırlıkları):** agresif ilerlemeye, konservatif çarpışma cezasına ve engele yakınlık cezasına ağırlık veriyor.
- **Birleştirme:** ağırlıksız ortalama, en yakın iki modelin ortalaması, dinamik güvenlik (en yakın engel 0,5 m'den
  0,15 m'ye inerken konservatif ağırlığı 0 → 2/3); her birinin Q-normalize edilmiş hâli. Model uyuşmazlığı σQ ile ölçülüyor.
- **Alan rastgeleleştirme:** hız ve dönüş ±%20, sensör açısı ±5°, ses konisi 7,5–15°, yatık yüzeyde yankı kaybı,
  zemin yankısı, yanlış kısa okuma, %5 veri kaybı, %50 olasılıkla bir adım gecikme, IMU sapması, gürültü ve titreşim.
- **Simülatör:** Unity yerine kendi vektörlü NumPy simülatörü (tekrarlanabilir, hızlı, bağımlılığı az); eğitim bulutta CPU çekirdeklerinde.

## Gerçek robota geçiş (sim2real)

Donanım hazır olduğunda doğrudan çalışacak şekilde kuruldu; ayrıntılar [SIM2REAL.md](SIM2REAL.md), parçalar
[MALZEME_LISTESI.md](MALZEME_LISTESI.md).

```
ESP32 (robotta)                         Laptop (canli/kontrol.py)
 2x HC-SR04 + MPU6050  --sensör 10 Hz-->  eksen eşleme + sapma düzeltme
 TB6612 + 2 motor      <--eylem--------    normalize -> 3 DRQN (NumPy) -> dinamik güvenlik
 400 ms komut yoksa dur                    her adım CSV'ye
```

- Karar laptopta, **yalnız NumPy** ile (`src/engel/politika.py`). PyTorch modelleriyle Q farkı en çok 3,3·10⁻⁴, eylem uyumu %100.
- Robota konan modeller ([modeller/robot_modeli](modeller/robot_modeli)) test bölümlerine bakılmadan, ayrı 300
  doğrulama bölümüyle seçildi.
- `firmware/engel_robot`: ESP32 yazılımı (ham MPU6050, iki ultrasonik, UDP, bekçi, pil gerilimi telafisi, düşük pil kesmesi).
- `canli/kalibrasyon.py`: IMU takılış yönü, ivme ve jiro sapması (zemin eğiminden ayrılarak), dönüş ve ileri hız ayarı.
- `canli/sanal_robot.py`: ESP32 ile aynı protokolü konuşan simülasyon. Uçtan uca denemede (IMU ters takılı ve sapmalı
  gibi) 30 bölümün 28'inde doğrudan simülasyonla aynı sonuç; hesap süresi ~1 ms.

## Klasörler

```
src/engel/        sim.py (simülatör: pist + koridor), drqn.py + train.py (öğrenme), politika.py (topluluk, robotla ortak),
                  degerlendir.py (eşleştirilmiş test), analiz.py (istatistik), render.py (video), disa_aktar.py
canli/            laptop kontrolcüsü, kalibrasyon, sanal robot
firmware/         ESP32 yazılımı (Arduino)
modeller/         eğitilmiş modeller (npz; robot_modeli = robotta kullanılan)
sonuclar/v0.1/    ilk deneyler: tablo, grafik, GIF ve videolar
tests/            pytest testleri ve uçtan uca deneme
tools/            bulutta (Kaggle) eğitim işi gönderme aracı
montaj/govde/     3D baskı dört tekerlekli gövde (parametrik çizim, STL, STEP)
montaj/           1:1 ölçekli sensör tutucu şablonu (hazır şasi kullanılırsa)
ANALIZ_PLANI.md   son koşunun önceden yazılmış planı
NOTLAR.md         kararlar ve ölçümler, tarihli
```

## Çalıştırma

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest     # numpy, scipy, matplotlib
export PYTHONPATH=src

# torch gerektirmeyenler
.venv/bin/python -m pytest                                 # testler (öğrenme testleri torch yoksa atlanır)
.venv/bin/python tests/uctan_uca.py --bolum 30             # sanal robot + kontrolcü, uçtan uca
.venv/bin/python -m engel.render --npz-dir modeller/robot_modeli --out video.mp4

# eğitim (torch gerekir: requirements-egitim.txt); her profil ve tohum için bir kez
python -m engel.train --env pist --profile konservatif --seed 0 --out out/pist/konservatif_s0

# değerlendirme ve istatistik (torch gerekmez)
python -m engel.degerlendir --modeller out/pist --tohumlar 0-9 --bolum 300 --out out/dogrulama_pist
python -m engel.analiz out/dogrulama_pist --out sonuclar/dogrulama_pist
```

Bulutta çalıştırmak için `tools/kaggle_job.py` kaynak kodu tek betiğe gömüp çekirdek olarak gönderir
(`KAGGLE_USERNAME` ya da `~/.kaggle/kaggle.json` gerekir).

## Durum

- [x] Simülatör, parkur öğeleri, DRQN eğitimi, üç birleştirme yöntemi, istatistiksel karşılaştırma
- [x] Torch'suz politika, ESP32 yazılımı, kalibrasyon, sanal robotla uçtan uca deneme
- [ ] 10 tohumlu son koşu (araç ölçüleri kesinleşince)
- [ ] Donanım montajı ve gerçek pistte 50 deneme (hedef %70)

## Lisans

[MIT](LICENSE)
