// Engel kaçınma robotu — ESP32 yazılımı (Arduino çekirdeği esp32 3.x)
//
// Görevi yalnızca sensör okumak ve motor sürmek; karar laptopta (canli/kontrol.py) verilir.
//   - 2 x HC-SR04 (sırayla okunur, karışma olmasın diye aralarında bekleme), yankı yoksa 2.0 m
//   - MPU6050 (ham I2C, kütüphane gerekmez): ±4 g, ±500 °/s, 44 Hz alçak geçiren; 100 ms içindeki örneklerin ortalaması
//   - 10 Hz'de UDP ile "S,..." paketi gönderir, "A,<seq>,<eylem>" ile gelen eylemi PWM tablosundan uygular
//   - Bekçi: 400 ms komut gelmezse motorlar durur (WiFi koparsa robot kaçmaz)
// Eksen eşleme, jiro sapması ve ölçekleme laptopta yapılır; burada ham çip ekseni SI birimlerinde gönderilir.
// Protokolün tamamı: canli/ortak.py başındaki açıklama.

#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>

#define SURUM "engel-1"

// ------------------------------------------------------------------ WiFi
#define ERISIM_NOKTASI 1            // 1: robot kendi ağını açar (laptop ona bağlanır). 0: var olan ağa bağlanır
const char* AP_ADI = "ENGEL-ROBOT";
const char* AP_SIFRE = "engel2209";   // en az 8 karakter
const char* AG_ADI = "";              // ERISIM_NOKTASI 0 ise
const char* AG_SIFRE = "";
const uint16_t PORT = 4210;

// ------------------------------------------------------------------ Pinler (ESP32 DevKit / WROOM-32)
// Strapping pinleri (0, 2, 5, 12, 15) motor/sensör için kullanılmadı. 34-39 yalnız giriştir (yankı için uygun).
const int US_SOL_TRIG = 25, US_SOL_ECHO = 34;   // ECHO 5V çıkış verir: 1k/2k gerilim bölücü ile 3.3V'a indir
const int US_SAG_TRIG = 33, US_SAG_ECHO = 35;   // (HC-SR04P / 3.3V sürüm kullanılırsa bölücü gerekmez)
const int I2C_SDA = 21, I2C_SCL = 22;
const int VBAT_PIN = 36;            // pil ölçümü (ADC1). Bölücü yoksa -1 yap
const float VBAT_ORAN = 3.0;        // ör. 20k/10k bölücü -> 3.0
// 2S Li-ion (2x18650): dolu 8.4 V, boş ~6.6 V. Motorlar 6 V'luk N20.
// Gerilim telafisi: PWM, motora ortalama V_MOTOR_REF volt düşecek şekilde ölçeklenir; pil boşaldıkça hız
// değişmez (kalibrasyon bir kez yapılır). Düşük pil: VBAT_KES altında 2 sn kalırsa motorlar kilitlenir.
const float V_MOTOR_REF = 6.0;
const float VBAT_KES = 6.4;         // 2S için hücre başına 3.2 V
const float VBAT_UYARI = 6.8;
const int LED_PIN = 2;

// Motor sürücü: TB6612FNG (varsayılan) ya da DRV8833
#define SURUCU_TB6612 1
#if SURUCU_TB6612
const int M_SOL_PWM = 32, M_SOL_IN1 = 18, M_SOL_IN2 = 19;   // PWMA, AIN1, AIN2
const int M_SAG_PWM = 23, M_SAG_IN1 = 16, M_SAG_IN2 = 17;   // PWMB, BIN1, BIN2
const int M_STBY = 4;
#else  // DRV8833: her motor için 2 giriş, ikisi de PWM
const int M_SOL_IN1 = 18, M_SOL_IN2 = 19;
const int M_SAG_IN1 = 16, M_SAG_IN2 = 17;
#endif
// Motor yönü ters takıldıysa kablo değiştirmek yerine bunu çevir
const bool SOL_TERS = false, SAG_TERS = false;
const int PWM_FREKANS = 20000, PWM_BIT = 8;   // 8 bit: 0..255

// ------------------------------------------------------------------ Zamanlama
const uint32_t PERIYOT_MS = 100;    // 10 Hz (simülasyondaki dt = 0.1 s)
const uint32_t BEKCI_MS = 400;
const float US_MAX = 2.0f;
const uint32_t US_ZAMAN_ASIMI_US = 12500;   // 2 m gidiş-dönüş ~11.7 ms

// ------------------------------------------------------------------ Durum
WiFiUDP udp;
IPAddress hedefIP; uint16_t hedefPort = 0;
int pwmTablo[3][2] = {{150, 150}, {0, 170}, {170, 0}};   // laptop P komutuyla günceller
uint32_t sonKomutMs = 0, sonPaketMs = 0, seq = 0;
bool motorAktif = false;
float vbatFilt = -1; uint32_t dusukPilMs = 0; bool pilBitti = false;
const uint8_t MPU = 0x68;
bool mpuVar = false;
double ivmeTop[3], jiroTop[3]; uint32_t imuSay = 0, sonImuMs = 0;

// ------------------------------------------------------------------ Motor
void motorYaz(int pwmPin, int in1, int in2, int deger, bool ters) {
  if (ters) deger = -deger;
  deger = constrain(deger, -255, 255);
#if SURUCU_TB6612
  if (deger > 0)      { digitalWrite(in1, HIGH); digitalWrite(in2, LOW); }
  else if (deger < 0) { digitalWrite(in1, LOW);  digitalWrite(in2, HIGH); }
  else                { digitalWrite(in1, HIGH); digitalWrite(in2, HIGH); }   // kısa devre freni
  ledcWrite(pwmPin, abs(deger));
#else
  if (deger > 0)      { ledcWrite(in1, deger); ledcWrite(in2, 0); }
  else if (deger < 0) { ledcWrite(in1, 0); ledcWrite(in2, -deger); }
  else                { ledcWrite(in1, 255); ledcWrite(in2, 255); }            // fren
#endif
}

int telafi(int pwm) {
  if (vbatFilt < 3.0f) return pwm;                // ölçüm yok: olduğu gibi
  float k = V_MOTOR_REF / vbatFilt;
  if (k > 1.0f) k = 1.0f;                         // pil 6 V'un altındaysa yapılacak bir şey yok
  return (int)lroundf(pwm * k);
}

void motorlar(int sol, int sag) {
  if (pilBitti) { sol = 0; sag = 0; }
  sol = telafi(sol); sag = telafi(sag);
#if SURUCU_TB6612
  motorYaz(M_SOL_PWM, M_SOL_IN1, M_SOL_IN2, sol, SOL_TERS);
  motorYaz(M_SAG_PWM, M_SAG_IN1, M_SAG_IN2, sag, SAG_TERS);
#else
  motorYaz(-1, M_SOL_IN1, M_SOL_IN2, sol, SOL_TERS);
  motorYaz(-1, M_SAG_IN1, M_SAG_IN2, sag, SAG_TERS);
#endif
  motorAktif = (sol != 0 || sag != 0);
}

void motorKurulum() {
#if SURUCU_TB6612
  pinMode(M_SOL_IN1, OUTPUT); pinMode(M_SOL_IN2, OUTPUT);
  pinMode(M_SAG_IN1, OUTPUT); pinMode(M_SAG_IN2, OUTPUT);
  pinMode(M_STBY, OUTPUT); digitalWrite(M_STBY, HIGH);
  ledcAttach(M_SOL_PWM, PWM_FREKANS, PWM_BIT);
  ledcAttach(M_SAG_PWM, PWM_FREKANS, PWM_BIT);
#else
  ledcAttach(M_SOL_IN1, PWM_FREKANS, PWM_BIT); ledcAttach(M_SOL_IN2, PWM_FREKANS, PWM_BIT);
  ledcAttach(M_SAG_IN1, PWM_FREKANS, PWM_BIT); ledcAttach(M_SAG_IN2, PWM_FREKANS, PWM_BIT);
#endif
  motorlar(0, 0);
}

// ------------------------------------------------------------------ MPU6050 (ham register)
void mpuYaz(uint8_t reg, uint8_t deger) {
  Wire.beginTransmission(MPU); Wire.write(reg); Wire.write(deger); Wire.endTransmission();
}

bool mpuKurulum() {
  Wire.begin(I2C_SDA, I2C_SCL, 400000);
  Wire.beginTransmission(MPU);
  if (Wire.endTransmission() != 0) return false;
  mpuYaz(0x6B, 0x01);   // uyandır, saat: X jiroskobu PLL
  delay(50);
  mpuYaz(0x1A, 0x03);   // DLPF ~44 Hz
  mpuYaz(0x1B, 0x08);   // jiro ±500 °/s  -> 65.5 LSB/(°/s)
  mpuYaz(0x1C, 0x08);   // ivme ±4 g      -> 8192 LSB/g
  Wire.beginTransmission(MPU); Wire.write(0x75); Wire.endTransmission(false);
  Wire.requestFrom(MPU, (uint8_t)1);
  uint8_t kim = Wire.available() ? Wire.read() : 0;
  Serial.printf("MPU WHO_AM_I = 0x%02X (0x68 beklenir; klonlarda 0x70/0x72/0x98 olabilir)\n", kim);
  return true;
}

void imuOrnekle() {
  if (!mpuVar || millis() - sonImuMs < 5) return;
  sonImuMs = millis();
  Wire.beginTransmission(MPU); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return;
  if (Wire.requestFrom(MPU, (uint8_t)14) != 14) return;
  int16_t r[7];
  for (int i = 0; i < 7; i++) r[i] = (int16_t)((Wire.read() << 8) | Wire.read());
  const double IVME = 9.81 / 8192.0, JIRO = (PI / 180.0) / 65.5;
  for (int i = 0; i < 3; i++) { ivmeTop[i] += r[i] * IVME; jiroTop[i] += r[4 + i] * JIRO; }
  imuSay++;
}

// ------------------------------------------------------------------ Ultrasonik
float mesafeOku(int trig, int echo) {
  digitalWrite(trig, LOW); delayMicroseconds(2);
  digitalWrite(trig, HIGH); delayMicroseconds(10); digitalWrite(trig, LOW);
  uint32_t d = pulseIn(echo, HIGH, US_ZAMAN_ASIMI_US);
  if (d == 0) return US_MAX;                    // yankı yok: simülasyondaki gibi 2.0 m
  float m = d * 343.0e-6f / 2.0f;
  return m > US_MAX ? US_MAX : m;
}

// ------------------------------------------------------------------ UDP
void udpGonder(const char* s) {
  if (hedefPort == 0) return;
  udp.beginPacket(hedefIP, hedefPort); udp.print(s); udp.endPacket();
}

void komutIsle() {
  char buf[96];
  int n;
  while ((n = udp.parsePacket()) > 0) {
    int k = udp.read(buf, sizeof(buf) - 1); if (k < 0) k = 0; buf[k] = 0;
    if (strncmp(buf, "MERHABA", 7) == 0) {
      hedefIP = udp.remoteIP(); hedefPort = udp.remotePort();
      udpGonder("MERHABA," SURUM);
      Serial.printf("laptop: %s:%u\n", hedefIP.toString().c_str(), hedefPort);
    } else if (buf[0] == 'A') {
      unsigned long q; int e;
      if (sscanf(buf, "A,%lu,%d", &q, &e) == 2 && e >= 0 && e < 3) {
        motorlar(pwmTablo[e][0], pwmTablo[e][1]); sonKomutMs = millis();
      }
    } else if (buf[0] == 'M') {
      int l, r;
      if (sscanf(buf, "M,%d,%d", &l, &r) == 2) { motorlar(l, r); sonKomutMs = millis(); }
    } else if (buf[0] == 'P') {
      int e, l, r;
      if (sscanf(buf, "P,%d,%d,%d", &e, &l, &r) == 4 && e >= 0 && e < 3) {
        pwmTablo[e][0] = constrain(l, -255, 255); pwmTablo[e][1] = constrain(r, -255, 255);
        char y[24]; snprintf(y, sizeof(y), "OK,P,%d", e); udpGonder(y);
      }
    } else if (strncmp(buf, "DUR", 3) == 0) {
      motorlar(0, 0);
    }
  }
}

// Bekleme sırasında da komut ve IMU işlensin
void mesgul(uint32_t ms) {
  uint32_t t = millis();
  while (millis() - t < ms) { komutIsle(); imuOrnekle(); }
}

void olcVeGonder() {
  float sol = mesafeOku(US_SOL_TRIG, US_SOL_ECHO);
  mesgul(12);                                    // ilk sensörün yankısı sönsün (karışma)
  float sag = mesafeOku(US_SAG_TRIG, US_SAG_ECHO);
  double a[3] = {0, 0, 0}, g[3] = {0, 0, 0};
  if (imuSay > 0) for (int i = 0; i < 3; i++) { a[i] = ivmeTop[i] / imuSay; g[i] = jiroTop[i] / imuSay; }
  for (int i = 0; i < 3; i++) { ivmeTop[i] = 0; jiroTop[i] = 0; }
  imuSay = 0;
  float vbat = -1;
  if (VBAT_PIN >= 0) {
    vbat = analogReadMilliVolts(VBAT_PIN) / 1000.0f * VBAT_ORAN;
    vbatFilt = (vbatFilt < 0) ? vbat : 0.9f * vbatFilt + 0.1f * vbat;   // motor akımı dalgalanmasını süz
    if (vbatFilt > 3.0f && vbatFilt < VBAT_KES) {
      if (dusukPilMs == 0) dusukPilMs = millis();
      if (millis() - dusukPilMs > 2000 && !pilBitti) {
        pilBitti = true; motorlar(0, 0);
        Serial.println("PİL BİTTİ: motorlar kilitlendi, pili şarj et ve robotu yeniden başlat");
      }
    } else dusukPilMs = 0;
    vbat = vbatFilt;
  }
  char s[200];
  snprintf(s, sizeof(s), "S,%lu,%lu,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f,%.4f,%.4f,%lu,%.2f",
           (unsigned long)++seq, (unsigned long)millis(), sol, sag, a[0], a[1], a[2], g[0], g[1], g[2],
           (unsigned long)(millis() - sonKomutMs), vbat);
  udpGonder(s);
}

// ------------------------------------------------------------------ Ana akış
void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  pinMode(US_SOL_TRIG, OUTPUT); pinMode(US_SAG_TRIG, OUTPUT);
  pinMode(US_SOL_ECHO, INPUT); pinMode(US_SAG_ECHO, INPUT);
  motorKurulum();
  mpuVar = mpuKurulum();
  if (!mpuVar) Serial.println("HATA: MPU6050 bulunamadı (SDA/SCL, besleme, AD0=GND?) — IMU sıfır gönderilecek");
#if ERISIM_NOKTASI
  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_ADI, AP_SIFRE);
  Serial.printf("erişim noktası %s, IP %s\n", AP_ADI, WiFi.softAPIP().toString().c_str());
#else
  WiFi.mode(WIFI_STA);
  WiFi.begin(AG_ADI, AG_SIFRE);
  while (WiFi.status() != WL_CONNECTED) { delay(250); Serial.print("."); }
  Serial.printf("\nağa bağlandı, IP %s\n", WiFi.localIP().toString().c_str());
#endif
  WiFi.setSleep(false);                          // güç tasarrufu gecikme yaratır, kapalı
  udp.begin(PORT);
  sonPaketMs = millis();
}

void loop() {
  komutIsle();
  imuOrnekle();
  if (millis() - sonPaketMs >= PERIYOT_MS) {
    sonPaketMs += PERIYOT_MS;
    if (millis() - sonPaketMs > PERIYOT_MS) sonPaketMs = millis();   // geride kaldıysa kaydırma
    olcVeGonder();
  }
  if (motorAktif && millis() - sonKomutMs > BEKCI_MS) motorlar(0, 0);   // bekçi
  if (pilBitti) digitalWrite(LED_PIN, (millis() / 100) % 2);          // hızlı yanıp sönme: pil bitti
  else digitalWrite(LED_PIN, (millis() - sonKomutMs < 300) ? HIGH : ((millis() / 500) % 2));
}
