"""Laptop tarafı ortak parçalar: UDP bağlantısı, paket biçimi, eksen eşleme, ayar dosyası.

PROTOKOL (UDP, düz metin, virgülle ayrılmış; port 4210)
  Laptop -> Robot
    MERHABA                 robot bu adresi hedef olarak kaydeder, "MERHABA,<sürüm>" ile yanıtlar
    A,<seq>,<eylem>         eylem 0 ileri, 1 sol, 2 sağ (PWM tablosundan)
    M,<pwm_sol>,<pwm_sag>   doğrudan motor komutu (-255..255), kalibrasyon için
    P,<eylem>,<pwm_sol>,<pwm_sag>   eylemin PWM değerlerini ayarla, "OK,P,<eylem>" ile yanıtlar
    DUR                     motorları frenle
  Robot -> Laptop (10 Hz)
    S,<seq>,<ms>,<us_sol>,<us_sag>,<ax>,<ay>,<az>,<gx>,<gy>,<gz>,<komut_yasi_ms>,<vbat>
      us: metre (yankı yoksa 2.0); ivme m/s^2 ve jiro rad/s ÇİP EKSENİNDE ham (eşleme laptopta yapılır)
      komut_yasi_ms: son A/M komutundan beri geçen süre; vbat: volt (ölçülmüyorsa -1)
    (yalnız sanal robot) E,<sonuç>,<adım>,<ilerleme>   bölüm bitti: sonuç basari/carpisma/sure
Robotta bekçi: 400 ms komut gelmezse motorlar durur.
"""
import json, os, socket, sys, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from engel.politika import normalize_raw, G  # noqa: E402

PORT = 4210
VARSAYILAN_AYAR = os.path.join(ROOT, "canli", "robot_ayar.json")
EYLEMLER = ["ileri", "sol", "sag"]


# ---------------------------------------------------------------- ayar
def ayar_oku(yol=VARSAYILAN_AYAR):
    return json.load(open(yol, encoding="utf-8"))


def ayar_yaz(ayar, yol=VARSAYILAN_AYAR):
    json.dump(ayar, open(yol, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("ayar kaydedildi:", yol)


# ---------------------------------------------------------------- eksen eşleme
def eksen_matrisi(eksen):
    """eksen = {"x": "+Y", "y": "-X", "z": "+Z"}: gövde x ekseni = çipin +Y ekseni ...
    Dönen R için: gövde = R @ çip."""
    R = np.zeros((3, 3))
    for i, k in enumerate("xyz"):
        s = eksen[k].strip().upper()
        R[i, "XYZ".index(s[1])] = -1.0 if s[0] == "-" else 1.0
    if abs(abs(np.linalg.det(R)) - 1) > 1e-9:
        raise ValueError(f"eksen eşlemesi geçersiz: {eksen}")
    if np.linalg.det(R) < 0:
        print("UYARI: eksen eşlemesi sol-el sistemi veriyor (det=-1); kalibrasyonu tekrarla", file=sys.stderr)
    return R


def matristen_eksen(R):
    return {k: ("+" if R[i].sum() > 0 else "-") + "XYZ"[int(np.abs(R[i]).argmax())] for i, k in enumerate("xyz")}


# ---------------------------------------------------------------- paketler
def s_coz(satir):
    p = satir.split(",")
    if p[0] != "S" or len(p) < 11:
        return None
    v = [float(x) for x in p[3:]]
    return dict(seq=int(p[1]), ms=int(p[2]), us_l=v[0], us_r=v[1], acc=np.array(v[2:5]), gyr=np.array(v[5:8]),
                komut_yasi=v[8] if len(v) > 8 else -1, vbat=v[9] if len(v) > 9 else -1)


def govde(pkt, R, jiro_sapma, ivme_sapma=None):
    """Çip eksenindeki ham ivme/jiro -> gövde ekseni (sağ-el: x ileri, y sol, z yukarı), sapmalar çıkarılmış.
    ivme_sapma: 'kalibrasyon.py imu' ile bulunan, gövde ekseninde ivmeölçer sapması (m/s^2)."""
    a = R @ pkt["acc"]
    if ivme_sapma is not None:
        a = a - ivme_sapma
    return a, R @ pkt["gyr"] - jiro_sapma


def ivme_sapmasi(ayar):
    if "ivme_sapma" not in ayar:
        print("UYARI: ivme sapması kalibre edilmemiş ('kalibrasyon.py imu'); MPU6050'de ±0,5 m/s^2 olabilir")
        return None
    return np.array(ayar["ivme_sapma"], dtype=float)


def gozlem(pkt, R, jiro_sapma, ivme_sapma=None):
    a, g = govde(pkt, R, jiro_sapma, ivme_sapma)
    return normalize_raw(pkt["us_l"], pkt["us_r"], *a, *g)


# ---------------------------------------------------------------- bağlantı
class Baglanti:
    def __init__(self, ip, port=PORT):
        self.adres = (ip, port)
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind(("0.0.0.0", 0))
        self.kayip = 0; self._son_seq = None

    def gonder(self, metin):
        self.s.sendto(metin.encode(), self.adres)

    def al(self, zaman_asimi=0.5):
        """Bir satır al; zaman aşımında None."""
        self.s.settimeout(zaman_asimi)
        try:
            veri, _ = self.s.recvfrom(512)
        except (socket.timeout, BlockingIOError):
            return None
        return veri.decode(errors="replace").strip()

    def temizle(self):
        self.s.setblocking(False)
        try:
            while True:
                self.s.recvfrom(512)
        except (BlockingIOError, socket.timeout):
            pass
        self.s.setblocking(True)

    def paket(self, zaman_asimi=0.5, en_son=True):
        """Sıradaki sensör paketi (S) ya da sanal robotun bölüm sonu (E). en_son=True: birikmişse en yenisini al
        (laptop geride kalırsa eski paketlere yanıt vermemek için)."""
        t_son = time.time() + zaman_asimi
        sonuc = None
        while True:
            if sonuc is None:
                kalan = t_son - time.time()
                if kalan <= 0:
                    return None
                satir = self.al(kalan)
            else:
                satir = self.al(0.0)          # bloklamadan: birikmiş paket var mı
            if satir is None:
                return sonuc
            if satir.startswith("E,"):
                p = satir.split(",")
                return dict(tip="E", sonuc=p[1], adim=int(p[2]), ilerleme=float(p[3]))
            pkt = s_coz(satir)
            if pkt is None:
                continue
            pkt["tip"] = "S"
            if self._son_seq is not None and pkt["seq"] > self._son_seq + 1:
                self.kayip += pkt["seq"] - self._son_seq - 1
            self._son_seq = pkt["seq"]
            sonuc = pkt
            if not en_son:
                return sonuc

    def merhaba(self, deneme=20):
        for _ in range(deneme):
            self.gonder("MERHABA")
            t = time.time() + 0.5
            while time.time() < t:
                r = self.al(0.2)
                if r and r.startswith("MERHABA"):
                    print("robot bağlandı:", r)
                    return r
        raise SystemExit(f"robottan yanıt yok ({self.adres[0]}:{self.adres[1]}). "
                         "WiFi ağına (ENGEL-ROBOT) bağlı mısın? Robot açık mı?")

    def pwm_yukle(self, pwm):
        for i, ad in enumerate(EYLEMLER):
            l, r = pwm[ad]
            for _ in range(5):
                self.gonder(f"P,{i},{int(l)},{int(r)}")
                t = time.time() + 0.3; ok = False
                while time.time() < t:
                    y = self.al(0.1)
                    if y and y.startswith(f"OK,P,{i}"):
                        ok = True; break
                if ok:
                    break
            else:
                raise SystemExit(f"PWM ayarı gönderilemedi ({ad})")

    def dur(self):
        for _ in range(3):
            self.gonder("DUR"); time.sleep(0.02)

    def jiro_sapmasi(self, R, sure=2.0, ivme_sapma=None):
        """Robot HAREKETSİZKEN jiro ortalaması (gövde ekseninde) = sapma. İvme büyüklüğünü de kontrol eder."""
        self.temizle()
        gs, acs = [], []
        t = time.time() + sure
        while time.time() < t:
            p = self.paket(0.5, en_son=False)
            if p and p["tip"] == "S":
                gs.append(R @ p["gyr"]); acs.append(R @ p["acc"])
        if len(gs) < 5:
            raise SystemExit("sensör paketi gelmiyor")
        gs, acs = np.array(gs), np.array(acs)
        b = gs.mean(0); hareket = gs.std(0).max(); az = acs[:, 2].mean() - (ivme_sapma[2] if ivme_sapma is not None else 0)
        print(f"jiro sapması (rad/s): {np.round(b, 4)}  oynama: {hareket:.4f}  az: {az:.2f} m/s^2")
        if hareket > 0.05:
            print("UYARI: robot kıpırdıyor olabilir, sapma ölçümü güvenilmez")
        if abs(az - G) > 1.5:
            print("UYARI: az ~ +9.8 değil; eksen eşlemesi yanlış ya da robot eğik. 'kalibrasyon.py eksen' çalıştır.")
        return b


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 1.0
    p = k / n; d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)
