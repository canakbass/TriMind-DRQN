"""Gerçek zamanlı kontrolcü (laptop): robottan sensör paketini alır, topluluk politikası karar verir, eylemi yollar.

Gerçek robot:
  python canli/kontrol.py                     # robot_ayar.json'daki IP, model, yöntem
  python canli/kontrol.py --kuru              # motorlara komut göndermeden yalnız kararları göster
Sanal robot ile uçtan uca deneme (önce başka terminalde: python canli/sanal_robot.py):
  python canli/kontrol.py --sanal --bolum 50

Her deneme kayitlar/<tarih>/deneme_XXX.csv dosyasına adım adım yazılır; sonuçlar kayitlar/denemeler.csv'de birikir.
Deneme sırasında Ctrl-C: robot durur, sonuç sorulur (b başarı / c çarpışma / s süre doldu / i iptal-sayma).
"""
import argparse, csv, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortak import (ROOT, VARSAYILAN_AYAR, EYLEMLER, Baglanti, ayar_oku, eksen_matrisi, govde, gozlem, ivme_sapmasi,  # noqa: E402
                   wilson)
from engel.politika import EnsemblePolicy  # noqa: E402

SONUC_AD = {"b": "basari", "c": "carpisma", "s": "sure"}
BASLIK = (["zaman", "adim", "seq", "robot_ms", "us_sol", "us_sag", "ax", "ay", "az", "gx", "gy", "gz"]
          + [f"o{i}" for i in range(8)]
          + [f"q_{m}_{a}" for m in ("agr", "den", "kon") for a in EYLEMLER]
          + [f"Q_{a}" for a in EYLEMLER] + ["w_agr", "w_den", "w_kon", "sigma_q", "eylem", "islem_ms",
                                            "komut_yasi_ms", "vbat", "kayip_toplam"])


def ozet_yaz(yol, hedef, n_hedef):
    if not os.path.exists(yol):
        return
    rows = [r for r in csv.DictReader(open(yol, encoding="utf-8")) if r["sonuc"] in SONUC_AD.values()]
    n = len(rows); k = sum(r["sonuc"] == "basari" for r in rows)
    if n == 0:
        return
    lo, hi = wilson(k, n)
    c = sum(r["sonuc"] == "carpisma" for r in rows); s = n - k - c
    print(f"\n=== {n}/{n_hedef} deneme: başarı {k} (%{100 * k / n:.1f}, %95 GA %{100 * lo:.0f}-%{100 * hi:.0f}), "
          f"çarpışma {c}, süre doldu {s}  | hedef %{100 * hedef:.0f}"
          + ("  -> hedefin üstünde (alt sınır da geçiyor)" if lo >= hedef else "") + " ===\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ayar", default=VARSAYILAN_AYAR)
    p.add_argument("--model", help="npz klasörü (varsayılan: ayardaki model_klasoru)")
    p.add_argument("--yontem", help="dinamik, ortalama, en_yakin_ikili, ... ya da tek model adı")
    p.add_argument("--ip")
    p.add_argument("--kayit", default=os.path.join(ROOT, "kayitlar"))
    p.add_argument("--kuru", action="store_true", help="motor komutu gönderme, yalnız kararları yazdır")
    p.add_argument("--sanal", action="store_true", help="sanal robota bağlan (127.0.0.1), sonuçları otomatik al")
    p.add_argument("--bolum", type=int, default=0, help="sanal kipte bu kadar bölümden sonra dur")
    p.add_argument("--sessiz", action="store_true")
    a = p.parse_args()

    ayar = ayar_oku(a.ayar)
    model = a.model or os.path.join(ROOT, ayar["model_klasoru"])
    yontem = a.yontem or ayar["yontem"]
    pol = EnsemblePolicy.from_dir(model, yontem)
    R = eksen_matrisi(ayar["eksen"])
    ip = "127.0.0.1" if a.sanal else (a.ip or ayar["robot_ip"])
    b = Baglanti(ip, ayar.get("port", 4210))
    b.merhaba()
    b.pwm_yukle(ayar["pwm"])
    if not a.sanal:
        input("Robotu düz zemine koy ve DOKUNMA, jiro sapması ölçülecek. Enter... ")
    ivme_b = ivme_sapmasi(ayar)
    sapma = b.jiro_sapmasi(R, ivme_sapma=ivme_b)

    gun = time.strftime("%Y-%m-%d")
    kdir = os.path.join(a.kayit, ("sanal_" if a.sanal else "") + gun); os.makedirs(kdir, exist_ok=True)
    ozet_yol = os.path.join(a.kayit, "denemeler_sanal.csv" if a.sanal else "denemeler.csv")
    yeni = not os.path.exists(ozet_yol)
    ozet_f = open(ozet_yol, "a", newline="", encoding="utf-8"); ozet = csv.writer(ozet_f)
    if yeni:
        ozet.writerow(["tarih", "dosya", "model", "yontem", "sonuc", "sure_sn", "adim", "ilerleme", "kayip_paket",
                       "ort_islem_ms", "not"])
    ozet_yaz(ozet_yol, ayar["hedef_basari"], ayar["hedef_deneme"])
    no = len([f for f in os.listdir(kdir) if f.startswith("deneme_")])
    bolum = 0
    try:
        while True:
            if a.sanal and a.bolum and bolum >= a.bolum:
                break
            if not a.sanal:
                input(f"\n[deneme {no + 1}] Robotu başlangıç çizgisine koy. Başlatmak için Enter (çıkış: Ctrl-C)... ")
            no += 1; bolum += 1
            yol = os.path.join(kdir, f"deneme_{no:03d}.csv")
            f = open(yol, "w", newline="", encoding="utf-8"); w = csv.writer(f); w.writerow(BASLIK)
            pol.reset(1); b.kayip = 0; b._son_seq = None
            if not a.sanal:
                b.temizle()          # sanal kipte yeni bölümün ilk paketi zaten kuyrukta, silinmemeli
            t0 = time.time(); adim = 0; sonuc = None; ilerleme = ""; islem = []; bos = 0
            try:
                while True:
                    pkt = b.paket(0.5)
                    if pkt is None:
                        bos += 1
                        print("UYARI: robottan paket gelmiyor");
                        if bos > 10:
                            sonuc = "baglanti"; break
                        continue
                    bos = 0
                    if pkt["tip"] == "E":
                        sonuc, ilerleme = pkt["sonuc"], f"{pkt['ilerleme']:.3f}"; break
                    tc = time.perf_counter()
                    o = gozlem(pkt, R, sapma, ivme_b)
                    act, inf = pol.act(o[None])
                    e = int(act[0])
                    if not a.kuru:
                        b.gonder(f"A,{pkt['seq']},{e}")
                    ms = (time.perf_counter() - tc) * 1000; islem.append(ms)
                    acc, gyr = govde(pkt, R, sapma, ivme_b)
                    wv = inf["w"][:, 0] if inf["w"] is not None else [np.nan] * 3
                    w.writerow([f"{time.time() - t0:.3f}", adim, pkt["seq"], pkt["ms"], pkt["us_l"], pkt["us_r"],
                                *np.round(acc, 4), *np.round(gyr, 4), *np.round(o, 4),
                                *np.round(inf["q"][:, 0].ravel(), 4), *np.round(inf["Q"][0], 4),
                                *np.round(wv, 3), round(float(inf["sigma_q"][0]), 4), e, round(ms, 2),
                                pkt["komut_yasi"], pkt["vbat"], b.kayip])
                    adim += 1
                    if 0 < pkt["vbat"] < 6.8 and adim % 50 == 1:
                        print(f"\nUYARI: pil {pkt['vbat']:.2f} V; 6,4 V'ta robot motorları kilitler, şarj et")
                    if not a.sessiz and (a.kuru or adim % 10 == 0):
                        print(f"\r{time.time() - t0:6.1f}s  us {pkt['us_l']:.2f}/{pkt['us_r']:.2f}  "
                              f"w_kon {wv[2]:.2f}  -> {EYLEMLER[e]:<5}  kayıp {b.kayip}", end="", flush=True)
                    if time.time() - t0 > ayar["sure_siniri_sn"] and not a.sanal:
                        print("\nsüre sınırı doldu"); sonuc = "sure"; break
            except KeyboardInterrupt:
                pass
            finally:
                if not a.sanal:
                    b.dur()
                f.close()
            sure = time.time() - t0
            if sonuc is None:
                print()
                while sonuc is None:
                    c = input("Sonuç? [b]aşarı / [c]arpışma / [s]üre doldu / [i]ptal (sayılmaz): ").strip().lower()[:1]
                    sonuc = SONUC_AD.get(c, "iptal" if c == "i" else None)
            not_ = "" if a.sanal else input("Not (isteğe bağlı): ").strip()
            ozet.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), os.path.relpath(yol, a.kayit), os.path.relpath(model, ROOT),
                           yontem, sonuc, f"{sure:.1f}", adim, ilerleme, b.kayip,
                           f"{np.mean(islem):.2f}" if islem else "", not_])
            ozet_f.flush()
            if not a.sessiz or not a.sanal:
                print(f"\ndeneme {no}: {sonuc}  ({adim} adım, {sure:.1f} sn, kayıp paket {b.kayip})")
            if not a.sanal or bolum % 10 == 0:
                ozet_yaz(ozet_yol, ayar["hedef_basari"], ayar["hedef_deneme"])
    except KeyboardInterrupt:
        print("\nçıkılıyor")
    finally:
        b.dur(); ozet_f.close()
    ozet_yaz(ozet_yol, ayar["hedef_basari"], ayar["hedef_deneme"])


if __name__ == "__main__":
    main()
