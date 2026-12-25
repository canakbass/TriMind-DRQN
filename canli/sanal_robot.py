"""Sanal robot: ESP32 yazılımıyla AYNI UDP protokolünü konuşan simülasyon. Donanım gelmeden tüm zinciri
(UDP -> eksen eşleme -> jiro sapması -> normalize -> topluluk -> eylem) uçtan uca denemek için.

  python canli/sanal_robot.py                       # pist bölümleri, kilit adım (olabildiğince hızlı)
  python canli/sanal_robot.py --gercek-zaman        # 10 Hz, gerçek robot gibi
  python canli/sanal_robot.py --montaj=-Y,-Z,+X --kayip 0.05

--montaj: IMU çipinin robota takılış yönü (gövde x,y,z = çipin hangi ekseni). Kontrolcünün ayar dosyasındaki
          "eksen" bununla aynı olmalı; 'kalibrasyon.py eksen --sanal' bunu kendisi bulmalı.
Motor komutu (M) gelirse basit bir kalibrasyon sahnesine geçer: duvara bakan robot, tekerlek hızı ~ PWM.
"""
import argparse, os, socket, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import PORT, eksen_matrisi, G  # noqa: E402
from engel.sim import make_env, ARACLAR  # noqa: E402
from engel.politika import obs_to_raw  # noqa: E402

DT = 0.1


class KalibSahnesi:
    """Duvara bakan robot; tekerlek hızı = k*(|pwm|-ölü bölge). Gerçek motorlar gibi iki tekerlek biraz farklı."""
    def __init__(self, rng):
        self.rng = rng; self.k = np.array([0.00165, 0.00150]); self.olu = 35.0; self.b = 0.085
        self.sifirla()

    def sifirla(self):
        self.d = 1.6; self.pwm = np.zeros(2); self.poz = "duz"
        self.zemin = np.array([0.12, -0.08])   # masa/zemin hafif eğik (~0,7° ve ~0,5°)

    def adim(self):
        v_t = np.sign(self.pwm) * np.maximum(np.abs(self.pwm) - self.olu, 0) * self.k
        v = v_t.mean(); w = (v_t[1] - v_t[0]) / self.b
        self.d = max(self.d - v * DT, 0.02)
        acc = np.array([*self.zemin, G]); gyr = np.array([0.0, 0.0, w])
        if self.poz == "ters":                      # aynı yerde 180° çevrilmiş: zemin eğimi ters işaretli görünür
            acc = np.array([*-self.zemin, G])
        if self.poz == "burun":
            acc = np.array([G * np.sin(0.5), 0.0, G * np.cos(0.5)])
        elif self.poz == "sol":
            gyr = np.array([0.0, 0.0, 1.2])
        acc = acc + self.rng.normal(0, 0.05, 3); gyr = gyr + self.rng.normal(0, 0.01, 3)
        return self.d + self.rng.normal(0, 0.005), self.d + self.rng.normal(0, 0.005), acc, gyr


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--arac", default="dortteker11", choices=list(ARACLAR))
    p.add_argument("--montaj", default="+X,+Y,+Z", help="gövde x,y,z = çip ekseni, ör. -Y,-Z,+X")
    p.add_argument("--tohum0", type=int, default=3_000_000, help="bölüm i için ortam tohumu = tohum0 + i")
    p.add_argument("--gercek-zaman", action="store_true")
    p.add_argument("--kayip", type=float, default=0.0, help="sensör paketlerinin kaybolma olasılığı")
    p.add_argument("--sapma", type=float, nargs=3, default=[0.03, -0.02, 0.04], help="çip jiro sapması rad/s")
    p.add_argument("--ivme-sapma", type=float, nargs=3, default=[0.35, -0.45, 0.6],
                   help="çip ivmeölçer sapması m/s^2 (MPU6050 fabrika toleransı x,y ±0,5, z ±0,8)")
    a = p.parse_args()
    R = eksen_matrisi(dict(zip("xyz", a.montaj.split(","))))   # gövde = R @ çip  ->  çip = R.T @ gövde
    b_cip = np.array(a.sapma); ba_cip = np.array(a.ivme_sapma)
    rng = np.random.default_rng(0)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", a.port))
    print(f"sanal robot dinliyor :{a.port}  montaj {a.montaj}", flush=True)
    hedef = None; seq = 0; t_ms0 = time.time()
    pwm_tab = {0: (150, 150), 1: (0, 170), 2: (170, 0)}
    kal = KalibSahnesi(rng); kip = "bekle"          # bekle | kos | kalib
    bolum = 0; env = make_env("pist", 0, test=True, arac=a.arac, episode_seeds=[a.tohum0]); obs = env.reset()[0]
    son_eylem = 0; bekleyen = None; t_gonder = 0.0; sonuclar = []; tekrar = 0; t_komut = 0.0

    def gonder(metin):
        if hedef:
            s.sendto(metin.encode(), hedef)

    def sensor_gonder(us_l, us_r, acc_g, gyr_g):
        nonlocal seq
        seq += 1
        if a.kayip and rng.random() < a.kayip:
            return seq
        acc = R.T @ acc_g + ba_cip; gyr = R.T @ gyr_g + b_cip
        gonder("S,%d,%d,%.5f,%.5f,%s,%s,%d,-1" % (seq, int((time.time() - t_ms0) * 1000), us_l, us_r,
                                                  ",".join("%.5f" % x for x in acc), ",".join("%.5f" % x for x in gyr), 0))
        return seq

    def durgun():
        """Bölüm başlamadan (ilk eylem gelmeden) robot hareketsiz: başlangıç gözlemi + jiro gürültüsü."""
        us_l, us_r, _, _ = obs_to_raw(obs)
        return us_l, us_r, np.array([0, 0, G]) + rng.normal(0, 0.03, 3), rng.normal(0, 0.008, 3)

    def env_adim(e):
        nonlocal obs, bolum, env
        o, _, d, inf = env.step(np.array([e]))
        if d[0]:
            sonuc = "basari" if inf["success"][0] else ("carpisma" if inf["collision"][0] else "sure")
            sonuclar.append(sonuc)
            gonder(f"E,{sonuc},{int(inf['steps'][0])},{float(inf['progress'][0]):.4f}")
            k = sum(x == "basari" for x in sonuclar)
            print(f"bölüm {bolum} (tohum {a.tohum0 + bolum}): {sonuc}   toplam {k}/{len(sonuclar)} başarı", flush=True)
            bolum += 1; env = make_env("pist", 0, test=True, arac=a.arac, episode_seeds=[a.tohum0 + bolum]); obs = env.reset()[0]
        else:
            obs = o[0]

    while True:
        # --- gelen komutlar
        s.settimeout(0.005 if kip != "kos" else 0.002)
        try:
            veri, adr = s.recvfrom(256)
            m = veri.decode().strip().split(",")
        except socket.timeout:
            m = None
        if m:
            if m[0] == "MERHABA":
                hedef = adr; gonder("MERHABA,sanal-1"); print("bağlandı:", adr, flush=True)
            elif m[0] == "P":
                pwm_tab[int(m[1])] = (int(m[2]), int(m[3])); gonder(f"OK,P,{m[1]}")
            elif m[0] == "DUR":
                kal.pwm[:] = 0
                if kip == "kalib":
                    kip = "bekle"
            elif m[0] == "M":
                kip = "kalib"; kal.pwm = np.array([float(m[1]), float(m[2])])
            elif m[0] == "SANAL_POZ":
                kal.poz = m[1]; kip = "kalib"
            elif m[0] == "SANAL_SIFIRLA":
                kal.sifirla(); kip = "kalib"
            elif m[0] == "A":
                q, e = int(m[1]), int(m[2]); t_komut = time.time()
                if kip == "bekle":
                    kip = "kos"; env_adim(e); son_eylem = e; bekleyen = None
                elif kip == "kos" and bekleyen is not None and q == bekleyen:
                    env_adim(e); son_eylem = e; bekleyen = None
        now = time.time()
        if kip == "bekle" or kip == "kalib":
            if now - t_gonder >= DT:
                t_gonder = now
                sensor_gonder(*(durgun() if kip == "bekle" else kal.adim()))
        elif kip == "kos":
            if bekleyen is None:
                if a.gercek_zaman and now - t_gonder < DT:
                    continue
                t_gonder = now
                us_l, us_r, acc, gyr = obs_to_raw(obs)
                bekleyen = sensor_gonder(us_l, us_r, acc, gyr)
            elif now - t_gonder > (0.4 if a.gercek_zaman else 0.25):
                # yanıt gelmedi: gerçek robot son komutla devam eder (bekçi 400 ms sonra durdurur)
                if now - t_komut > 2.0:          # kontrolcü kapandı: bölümü bırak, hareketsiz bekle
                    print("kontrolcü sustu; bölüm bırakıldı, bekleniyor", flush=True)
                    env = make_env("pist", 0, test=True, arac=a.arac, episode_seeds=[a.tohum0 + bolum]); obs = env.reset()[0]
                    kip = "bekle"; bekleyen = None
                else:
                    tekrar += 1; env_adim(son_eylem); bekleyen = None


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
