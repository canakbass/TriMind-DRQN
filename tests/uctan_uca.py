"""Uçtan uca deneme: sanal robot (ESP32 protokolü) + canli/kontrol.py, sonra aynı tohumlarda doğrudan simülasyon.

Zincir: sim gözlemi -> fiziksel birim -> tuhaf IMU montajı + jiro sapması -> UDP metin -> eksen eşleme ->
sapma çıkarma -> normalize -> topluluk -> eylem -> UDP -> sim. Her halka doğruysa iki yolun sonuçları
neredeyse aynı olmalı (fark: metin yuvarlaması ve sapma kestirimindeki küçük hata, LSTM'de kaotik büyüyebilir).

  .venv/bin/python tests/uctan_uca.py --bolum 30
"""
import argparse, csv, json, os, subprocess, sys, tempfile, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from engel.sim import make_env  # noqa: E402
from engel.politika import EnsemblePolicy  # noqa: E402


def dogrudan(model, seeds):
    pol = EnsemblePolicy.from_dir(model, "dinamik"); out = []
    for s in seeds:
        env = make_env("pist", 0, test=True, arac="dortteker11", episode_seeds=[s]); o = env.reset(); pol.reset(1)
        while True:
            a, _ = pol.act(o)
            o, _, d, inf = env.step(a)
            if d[0]:
                out.append("basari" if inf["success"][0] else ("carpisma" if inf["collision"][0] else "sure")); break
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bolum", type=int, default=30)
    p.add_argument("--model", default=os.path.join(ROOT, "modeller", "robot_modeli"))
    p.add_argument("--montaj", default="-Y,-Z,+X")
    p.add_argument("--kayip", type=float, default=0.0)
    p.add_argument("--port", type=int, default=4210)
    a = p.parse_args()
    tmp = tempfile.mkdtemp()
    ayar = json.load(open(os.path.join(ROOT, "canli", "robot_ayar.json")))
    ayar.update(model_klasoru=os.path.relpath(a.model, ROOT), port=a.port)
    ayar_yol = os.path.join(tmp, "ayar.json"); json.dump(ayar, open(ayar_yol, "w"))
    py = sys.executable
    robot = subprocess.Popen([py, "canli/sanal_robot.py", f"--montaj={a.montaj}", "--kayip", str(a.kayip),
                              "--port", str(a.port)], cwd=ROOT, stdout=open(os.path.join(tmp, "robot.log"), "w"),
                             stderr=subprocess.STDOUT)
    try:
        time.sleep(2)
        r = subprocess.run([py, "canli/kalibrasyon.py", "eksen", "--sanal", "--ayar", ayar_yol], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        print(r.stdout.strip().splitlines()[-2])
        r2 = subprocess.run([py, "canli/kalibrasyon.py", "imu", "--sanal", "--ayar", ayar_yol], cwd=ROOT,
                            capture_output=True, text=True, timeout=60)
        print("\n".join(r2.stdout.strip().splitlines()[1:4]))
        bulunan = json.load(open(ayar_yol))["eksen"]
        assert ",".join(bulunan[k] for k in "xyz") == a.montaj, f"montaj bulunamadı: {bulunan}"
        t0 = time.time()
        subprocess.run([py, "canli/kontrol.py", "--sanal", "--bolum", str(a.bolum), "--ayar", ayar_yol,
                        "--kayit", os.path.join(tmp, "kayit"), "--sessiz"], cwd=ROOT, check=True, timeout=3600)
        sure = time.time() - t0
    finally:
        robot.terminate()
    rows = list(csv.DictReader(open(os.path.join(tmp, "kayit", "denemeler_sanal.csv"))))
    udp = [r["sonuc"] for r in rows]
    ms = np.mean([float(r["ort_islem_ms"]) for r in rows])
    seeds = range(3_000_000, 3_000_000 + a.bolum)
    dog = dogrudan(a.model, seeds)
    ayni = np.mean([x == y for x, y in zip(udp, dog)])
    rapor = dict(bolum=a.bolum, montaj=a.montaj, kayip=a.kayip,
                 udp_basari=float(np.mean([x == "basari" for x in udp])),
                 dogrudan_basari=float(np.mean([x == "basari" for x in dog])),
                 ayni_sonuc_orani=float(ayni), ort_karar_ms=float(ms), toplam_sn=round(sure, 1))
    print(json.dumps(rapor, ensure_ascii=False, indent=1))
    print("kayıtlar:", tmp)


if __name__ == "__main__":
    main()
