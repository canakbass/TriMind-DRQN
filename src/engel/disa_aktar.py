"""Robota konacak topluluğu seç: DOĞRULAMA pistlerinde (2.000.000+) dinamik güvenlik başarısı en yüksek tohum.

python -m engel.disa_aktar --modeller out/pist --dogrulama out/dogrulama_pist --out modeller/robot_modeli
Test pistlerine (5.000.000+) bakılmaz; --dogrulama klasörü test tohumlarıyla üretilmişse hata verir.
"""
import argparse, glob, json, os, re, shutil
import numpy as np

from .degerlendir import PROFIL, DOGRULAMA0, TEST0
from .politika import G, US_MAX, W_TURN, ACT_NAMES


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modeller", required=True)
    p.add_argument("--dogrulama", required=True)
    p.add_argument("--out", default="modeller/robot_modeli")
    a = p.parse_args()
    cfg = json.load(open(os.path.join(a.dogrulama, "config.json")))
    s0, n = cfg["komut"]["seed0"], cfg["komut"]["bolum"]
    if not (DOGRULAMA0 <= s0 and s0 + n <= DOGRULAMA0 + 1_000_000 < TEST0):
        raise SystemExit(f"model seçimi yalnız doğrulama pistleriyle yapılır (bulunan: {s0}+)")
    oran = {int(re.search(r"tohum(\d+)", f).group(1)): float((np.load(f)["dinamik__sonuc"] == 0).mean())
            for f in glob.glob(os.path.join(a.dogrulama, "tohum*.npz"))}
    en_iyi = max(sorted(oran), key=oran.get)
    os.makedirs(a.out, exist_ok=True)
    for ad in PROFIL:
        shutil.copy(os.path.join(a.modeller, f"{ad}_s{en_iyi}", "model.npz"), os.path.join(a.out, f"{ad}.npz"))
    json.dump(dict(secilen_tohum=en_iyi, secim=f"{n} doğrulama pistinde ({s0}+) en yüksek dinamik güvenlik başarısı",
                   dogrulama_basari=dict(sorted(oran.items())), yontem="dinamik", modeller=PROFIL, arac=cfg["sim"]["arac"], dt=cfg["sim"]["dt"],
                   gozlem=dict(sira=["us_sol_m", "us_sag_m", "ax", "ay", "az", "gx", "gy", "gz"], olcek=dict(us=US_MAX, ivme=G, jiro=W_TURN),
                               eksen="gövde: x ileri, y sol, z yukarı; dururken az=+g; sola dönüşte gz>0; burun yukarı eğimde ax>0"),
                   eylem=ACT_NAMES), open(os.path.join(a.out, "meta.json"), "w"), indent=1, ensure_ascii=False)
    print("seçilen tohum:", en_iyi, oran)


if __name__ == "__main__":
    main()
