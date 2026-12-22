"""Robot kalibrasyonu. Sonuçlar robot_ayar.json'a yazılır (kontrol.py her bağlantıda PWM'leri robota yükler).

  python canli/kalibrasyon.py eksen    # IMU çipinin takılış yönünü bul (3 poz, elle)
  python canli/kalibrasyon.py imu      # ivmeölçer sapması + gürültü ölçümü (2 hareketsiz poz, arada 180° çevir)
  python canli/kalibrasyon.py donus    # sol/sağ dönüş PWM'i: jiro ile 1.8 rad/s hedefi
  python canli/kalibrasyon.py ileri    # ileri PWM'i: duvara doğru sürüp ultrasonikten 0.2 m/s hedefi + düz gitme
  python canli/kalibrasyon.py izle     # canlı sensör değerleri (gövde ekseninde, gözlem ölçeğinde)
  python canli/kalibrasyon.py motor 120 120   # 1 sn doğrudan motor komutu (yön/kablo kontrolü)

--sanal: sanal_robot.py'ye bağlanır, elle yapılacak adımları ona komutla yaptırır (yazılımı denemek için).
Sırası: eksen -> imu -> donus -> ileri. Sağlam zemin, dolu pil. Pil zayıfladıkça hız düşer; vbat'ı izle.
"""
import argparse, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import (VARSAYILAN_AYAR, Baglanti, ayar_oku, ayar_yaz, eksen_matrisi, matristen_eksen, gozlem, ivme_sapmasi,  # noqa: E402
                   G)
from engel.politika import W_TURN  # noqa: E402

V_HEDEF = 0.20      # m/s (simülasyon v_fwd)


def topla(b, sure, komut=None):
    """sure saniye boyunca S paketlerini topla; komut verilirse her pakette gönder (bekçi durdurmasın)."""
    b.temizle(); out = []
    t = time.time() + sure
    while time.time() < t:
        p = b.paket(0.5, en_son=False)
        if p and p["tip"] == "S":
            out.append(p)
            if komut:
                b.gonder(komut)
    return out


def poz(b, a, ad, mesaj):
    if a.sanal:
        b.gonder(f"SANAL_POZ,{ad}"); time.sleep(0.3)
    else:
        input(mesaj + " Hazır olunca Enter... ")


def eksen(b, a, ayar):
    poz(b, a, "duz", "1/3  Robotu DÜZ zemine koy, dokunma.")
    p1 = topla(b, 1.5); acc1 = np.mean([p["acc"] for p in p1], 0)
    poz(b, a, "burun", "2/3  Robotun BURNUNU ~30° kaldır (arkası yerde), öyle tut.")
    p2 = topla(b, 1.5); acc2 = np.mean([p["acc"] for p in p2], 0)
    poz(b, a, "sol", "3/3  Robotu düz zeminde yerinde SOLA (yukarıdan bakınca saat yönünün tersine) çevirmeye başla, "
                     "Enter'a bastıktan sonra 2 sn çevirmeye devam et.")
    p3 = topla(b, 2.0); gyr3 = np.mean([p["gyr"] for p in p3], 0) - np.mean([p["gyr"] for p in p1], 0)
    if a.sanal:
        b.gonder("SANAL_POZ,duz")
    kz = int(np.abs(acc1).argmax()); sz = np.sign(acc1[kz])
    if abs(abs(acc1[kz]) - G) > 2.0:
        raise SystemExit(f"düz pozda yerçekimi ekseni net değil: {np.round(acc1, 2)}")
    d = acc2 - acc1; d[kz] = 0
    kx = int(np.abs(d).argmax()); sx = np.sign(d[kx])
    if abs(d[kx]) < 2.0:
        raise SystemExit(f"burun kaldırınca ivme yeterince değişmedi: {np.round(d, 2)} (daha çok kaldır)")
    R = np.zeros((3, 3)); R[0, kx] = sx; R[2, kz] = sz
    R[1] = np.cross(R[2], R[0])                       # y = z × x (sağ-el)
    ky = int(np.abs(R[1]).argmax())
    if gyr3 @ R[2] < 0.3:
        print(f"UYARI: sola çevirmede gövde gz {gyr3 @ R[2]:.2f} rad/s (pozitif ve belirgin olmalı). "
              "Yön doğruysa jiro ekseni ivme ekseniyle tutarsız; çip/kablo kontrol et.")
    else:
        print(f"jiro tutarlı: sola dönüşte gz = {gyr3 @ R[2]:+.2f} rad/s")
    ayar["eksen"] = matristen_eksen(R)
    print("eksen eşlemesi:", ayar["eksen"], f"(y ekseni çipin {'XYZ'[ky]} ekseni)")
    ayar_yaz(ayar, a.ayar)


# Simülasyonun IMU varsayımları (sim.SimConfig): adım başına gürültü ve bölüm başına sapma (standart sapma)
SIM_IVME_GURULTU, SIM_JIRO_GURULTU, SIM_IVME_SAPMA, SIM_JIRO_SAPMA = 0.05, 0.02, 0.05, 0.02


def imu(b, a, ayar, R):
    """İvmeölçer sapması. Zemin tam düz olmayabilir: robot aynı yerde 180° çevrilince zemin eğiminin x,y'deki
    etkisi işaret değiştirir, çipin sapması değiştirmez -> iki ölçümün ortalaması zemin eğimini götürür."""
    ol = []
    for k, (ad, mesaj) in enumerate((("duz", "1/2  Robotu düz zemine koy, DOKUNMA (5 sn)."),
                                     ("ters", "2/2  Robotu AYNI YERDE 180° çevir (önü arkaya), DOKUNMA (5 sn)."))):
        poz(b, a, ad, mesaj)
        v = topla(b, 5.0)
        if len(v) < 20:
            raise SystemExit("yeterli paket gelmedi")
        ol.append((np.array([R @ q["acc"] for q in v]), np.array([R @ q["gyr"] for q in v])))
    if a.sanal:
        b.gonder("SANAL_POZ,duz")
    m1, m2 = ol[0][0].mean(0), ol[1][0].mean(0)
    sap = np.empty(3); sap[:2] = (m1[:2] + m2[:2]) / 2
    egim = (m1[:2] - m2[:2]) / 2                                   # zeminin x,y'deki yerçekimi bileşeni
    sap[2] = (m1[2] + m2[2]) / 2 - np.sqrt(max(G ** 2 - (egim ** 2).sum(), 0))
    ig = np.concatenate([o[0] - o[0].mean(0) for o in ol]).std(0)   # adım başına ivme gürültüsü
    jg = np.concatenate([o[1] - o[1].mean(0) for o in ol]).std(0)
    jsap = (ol[0][1].mean(0) + ol[1][1].mean(0)) / 2
    print(f"ivme sapması (gövde, m/s^2): {np.round(sap, 3)}   zemin eğimi ~{np.degrees(np.arcsin(np.linalg.norm(egim) / G)):.1f}°")
    print(f"jiro sapması (rad/s, her açılışta yeniden ölçülür): {np.round(jsap, 4)}")
    print(f"gürültü  ivme {np.round(ig, 3)} m/s^2 (simülasyon {SIM_IVME_GURULTU})   "
          f"jiro {np.round(jg, 4)} rad/s (simülasyon {SIM_JIRO_GURULTU})")
    if ig.max() > 2 * SIM_IVME_GURULTU or jg.max() > 2 * SIM_JIRO_GURULTU:
        print("UYARI: gürültü simülasyonun 2 katından fazla: çip gevşek mi, motorlar mı titretiyor (motor kapalıyken ölç)?")
    else:
        print("gürültü simülasyonun varsaydığı düzeyde ya da altında: uygun")
    if np.abs(sap).max() > 1.5:
        print("UYARI: sapma çok büyük (>1,5 m/s^2); eksen eşlemesi doğru mu, robot gerçekten hareketsiz miydi?")
    ayar["ivme_sapma"] = [round(float(x), 4) for x in sap]
    ayar_yaz(ayar, a.ayar)


def donus(b, a, ayar, R):
    sapma = b.jiro_sapmasi(R)
    for ad, ic, dis, isaret in (("sol", 0, 1, +1), ("sag", 1, 0, -1)):
        pwm = list(ayar["pwm"][ad]); p = float(max(pwm)); oran = min(pwm) / max(pwm) if max(pwm) else 0.0
        for it in range(8):
            pw = [0, 0]; pw[dis] = int(round(p)); pw[ic] = int(round(p * oran))
            if a.sanal:
                b.gonder("SANAL_SIFIRLA")
            veri = topla(b, 2.0, komut=f"M,{pw[0]},{pw[1]}")
            b.dur(); time.sleep(0.5)
            gz = np.array([(R @ q["gyr"] - sapma)[2] for q in veri[len(veri) // 3:]])
            w = isaret * gz.mean() if len(gz) else 0.0
            print(f"{ad}: pwm {pw}  ölçülen dönüş {w:+.2f} rad/s (hedef {W_TURN})")
            if w <= 0.05:
                if w < -0.05:
                    raise SystemExit(f"{ad} komutu ters yöne döndürüyor: motor kabloları ya da sol/sağ motor yer değiştirmiş")
                p = min(p * 1.4, 255); continue
            if abs(w - W_TURN) / W_TURN < 0.05:
                break
            p = float(np.clip(p * (1 + 0.8 * (W_TURN / w - 1)), 40, 255))
            if p >= 255:
                print("UYARI: tam güçte bile hedefe ulaşılamıyor olabilir")
        ayar["pwm"][ad] = pw
    ayar_yaz(ayar, a.ayar)


def ileri(b, a, ayar, R):
    sapma = b.jiro_sapmasi(R)
    l, r = map(float, ayar["pwm"]["ileri"])
    for it in range(6):
        if a.sanal:
            b.gonder("SANAL_SIFIRLA"); time.sleep(0.2)
        else:
            input(f"[{it + 1}] Robotu duvara DİK bakacak şekilde ~1.6 m uzağa koy. Enter... ")
        b.temizle(); veri = []; t0 = time.time()
        while time.time() - t0 < 10:
            q = b.paket(0.5, en_son=False)
            if q is None or q["tip"] != "S":
                continue
            us = min(q["us_l"], q["us_r"])
            if us < 0.35:
                break
            b.gonder(f"M,{int(l)},{int(r)}"); veri.append((time.time() - t0, q["us_l"], q["us_r"], (R @ q["gyr"] - sapma)[2]))
        b.dur(); time.sleep(0.5)
        v = np.array(veri)
        sec = (v[:, 0] > 0.5) & (v[:, 1:3].mean(1) < 1.5) & (v[:, 1:3].mean(1) > 0.35)
        if sec.sum() < 5:
            print("yeterli ölçüm yok (duvar görünmüyor ya da robot hareket etmiyor)"); l, r = l * 1.3, r * 1.3; continue
        hiz = -np.polyfit(v[sec, 0], v[sec, 1:3].mean(1), 1)[0]; gz = v[sec, 3].mean()
        print(f"pwm [{l:.0f},{r:.0f}]  hız {hiz:.3f} m/s (hedef {V_HEDEF})  sapma gz {gz:+.3f} rad/s")
        if hiz <= 0.02:
            print("robot ilerlemiyor: ileri yönde motor kutupları ters olabilir (motor 120 120 ile kontrol et)")
            l, r = l * 1.3, r * 1.3; continue
        ok_v = abs(hiz - V_HEDEF) / V_HEDEF < 0.05; ok_w = abs(gz) < 0.06
        if ok_v and ok_w:
            break
        k = 1 + 0.8 * (V_HEDEF / hiz - 1)
        # sola kayıyorsa (gz>0) sağ tekerlek hızlı: sağı azalt, solu artır
        d = float(np.clip(gz * ayar.get("iz_genisligi_m", 0.085) / 2 / max(hiz, 0.05), -0.2, 0.2))
        l, r = np.clip(l * k * (1 + d), 40, 255), np.clip(r * k * (1 - d), 40, 255)
    ayar["pwm"]["ileri"] = [int(round(l)), int(round(r))]
    ayar_yaz(ayar, a.ayar)


def izle(b, a, ayar, R):
    ivme_b = ivme_sapmasi(ayar)
    sapma = b.jiro_sapmasi(R, ivme_sapma=ivme_b)
    print("gözlem ölçeğinde (simülasyonun gördüğü): us_sol us_sag | ax ay az (g) | gx gy gz (/1.8 rad/s)   Ctrl-C çıkış")
    try:
        while True:
            q = b.paket(0.5)
            if q and q["tip"] == "S":
                o = gozlem(q, R, sapma, ivme_b)
                print("\r" + " ".join(f"{x:+.2f}" for x in o) + f"  vbat {q['vbat']:.2f}   ", end="", flush=True)
    except KeyboardInterrupt:
        print()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("is_", choices=["eksen", "imu", "donus", "ileri", "izle", "motor"])
    p.add_argument("pwm", type=int, nargs="*")
    p.add_argument("--ayar", default=VARSAYILAN_AYAR)
    p.add_argument("--sanal", action="store_true")
    a = p.parse_args()
    ayar = ayar_oku(a.ayar)
    b = Baglanti("127.0.0.1" if a.sanal else ayar["robot_ip"], ayar.get("port", 4210))
    b.merhaba()
    try:
        if a.is_ == "eksen":
            eksen(b, a, ayar)
        elif a.is_ == "motor":
            l, r = (a.pwm + [120, 120])[:2] if len(a.pwm) >= 2 else (120, 120)
            topla(b, 1.0, komut=f"M,{l},{r}")
        else:
            R = eksen_matrisi(ayar["eksen"])
            {"imu": imu, "donus": donus, "ileri": ileri, "izle": izle}[a.is_](b, a, ayar, R)
    finally:
        b.dur()


if __name__ == "__main__":
    main()
