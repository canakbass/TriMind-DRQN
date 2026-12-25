"""Eşleştirilmiş değerlendirme (torch gerekmez): bütün politikalar aynı pistleri ve aynı gürültüyü görür.

python -m engel.degerlendir --modeller out/pist --tohumlar 0-9 --env pist --bolum 1000 --seed0 5000000 --out out/test_pist

--modeller klasöründe <profil>_s<tohum>/model.npz beklenir. Her tohum için bir npz yazar: <politika>__{sonuc,adim,ilerleme,bolge}.
sonuc: 0 başarı, 1 çarpışma, 2 süre doldu.
Uzun test parçalara bölünebilir (ardışık --seed0 aralıkları); parçalar sonra: python -m engel.degerlendir --birlestir p0 p1 ... --out tam

Tohum aralıkları (karışmasın diye sabit): eğitim 0-999 · doğrulama 2.000.000+ (ayar seçimi, robota konacak model)
· sanal robot 3.000.000+ · test 5.000.000+ (yalnız son koşu, bkz. ANALIZ_PLANI.md)
"""
import argparse, json, os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")      # her işlem tek iş parçacığı: işlemler birbirini yavaşlatmasın (numpy'den önce)
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import numpy as np

from .politika import NumpyDRQN, EnsemblePolicy, rule_policy, CRIT_DIST
from .sim import make_env, ENV_KINDS, ARACLAR, ZONE_NAMES

DOGRULAMA0, TEST0 = 2_000_000, 5_000_000
PROFIL = ["agresif", "dengeli", "konservatif"]
TOPLULUK = ["ortalama", "ortalama_norm", "en_yakin_ikili", "en_yakin_ikili_norm", "dinamik", "dinamik_norm",
            "dinamik_suzgec", "kapi_ikili"]
SONUC = ["basari", "carpisma", "sure_doldu"]


class KuralPolitikasi:
    def reset(self, B): pass
    def tut(self, idx): pass
    def act(self, obs): return rule_policy(obs), {}


def politika_kur(klasor, tohum, ad, tohumlar=()):
    """ad: 'kural', profil adı, topluluk yöntemi ya da 'uc_konservatif' (ardışık üç tohumun konservatif modeli, ortalama)."""
    yol = lambda p, s: os.path.join(klasor, f"{p}_s{s}", "model.npz")
    if ad == "kural":
        return KuralPolitikasi()
    if ad in PROFIL:
        return EnsemblePolicy([NumpyDRQN.load(yol(ad, tohum))], [ad], ad)
    if ad == "uc_konservatif":
        k = list(tohumlar).index(tohum); s3 = [tohumlar[(k + j) % len(tohumlar)] for j in range(3)]
        return EnsemblePolicy([NumpyDRQN.load(yol("konservatif", s)) for s in s3], [f"k{s}" for s in s3], "ortalama")
    return EnsemblePolicy([NumpyDRQN.load(yol(p, tohum)) for p in PROFIL], PROFIL, ad)


def bolumleri_oyna(pol, seeds, env_kind="pist", arac=None, **ek):
    """Bir politikanın verilen bölümlerdeki sonuçları."""
    env = make_env(env_kind, 0, test=True, arac=arac, episode_seeds=seeds, **ek)
    E = env.n
    r = dict(sonuc=np.full(E, -1, np.int8), adim=np.zeros(E, np.int16), ilerleme=np.zeros(E, np.float32), bolge=np.zeros(E, np.int8))
    sq = np.zeros((2, 2))                                  # modeller arası uyuşmazlık: [kritik, güvenli] x [toplam, sayı]
    kim = np.arange(E)                                     # env'deki satır -> bölüm
    obs = env.reset(); pol.reset(E); canli = np.ones(E, bool)
    while canli.any():
        a, bilgi = pol.act(obs)
        if len(getattr(pol, "models", ())) > 1:
            kr = obs[:, :2].min(1) * env.c.us_max < CRIT_DIST
            for j, m in enumerate((kr & canli, ~kr & canli)):
                sq[j] += bilgi["sigma_q"][m].sum(), m.sum()
        obs, _, d, inf = env.step(a)
        yeni = d & canli
        if yeni.any():
            k = kim[yeni]
            r["sonuc"][k] = np.where(inf["success"], 0, np.where(inf["collision"], 1, 2))[yeni]
            r["adim"][k] = inf["steps"][yeni]; r["ilerleme"][k] = inf["progress"][yeni]; r["bolge"][k] = inf["zone"][yeni]
            canli &= ~d
            if 0 < canli.sum() < 0.7 * len(canli):         # bitenleri at, kalanla hızlı devam et
                idx = np.flatnonzero(canli)
                env.tut(idx); pol.tut(idx); obs, kim, canli = obs[idx], kim[idx], canli[idx]
    r["sigma_q"] = sq
    return r


def _is(a):
    klasor, tohum, ad, tohumlar, seeds, env_kind, arac, ek = a
    return tohum, ad, seeds[0], bolumleri_oyna(politika_kur(klasor, tohum, ad, tohumlar), seeds, env_kind, arac, **ek)


def birlestir(dirs, out):
    """Aynı ayarla, ardışık pist aralıklarında koşulmuş parçaları tek çıktıda topla."""
    C = sorted(((json.load(open(os.path.join(d, "config.json"))), d) for d in dirs), key=lambda x: x[0]["komut"]["seed0"])
    ayar = lambda c: {**{k: v for k, v in c["komut"].items() if k not in ("seed0", "bolum", "out", "parca", "isci")}, "sim": c["sim"]}
    bek = C[0][0]["komut"]["seed0"]
    for c, d in C:
        if ayar(c) != ayar(C[0][0]):
            raise SystemExit(f"{d}: ayarlar farklı")
        if c["komut"]["seed0"] != bek:
            raise SystemExit(f"{d}: pist aralığı ardışık değil ({bek} bekleniyordu)")
        bek += c["komut"]["bolum"]
    os.makedirs(out, exist_ok=True)
    for t in tohum_listesi(C[0][0]["komut"]["tohumlar"]):
        Z = [np.load(os.path.join(d, f"tohum{t}.npz")) for _, d in C]
        np.savez_compressed(os.path.join(out, f"tohum{t}.npz"),
                            **{k: sum(z[k] for z in Z) if k.endswith("__sigma_q") else np.concatenate([z[k] for z in Z]) for k in Z[0].files})
    c = C[0][0]; c["komut"].update(bolum=bek - c["komut"]["seed0"], out=out)
    json.dump(c, open(os.path.join(out, "config.json"), "w"), indent=1, ensure_ascii=False)
    print(f"{len(C)} parça birleşti: {c['komut']['bolum']} pist")


def tohum_listesi(s):
    if "-" in s:
        a, b = s.split("-"); return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modeller")
    p.add_argument("--birlestir", nargs="+", metavar="KLASOR")
    p.add_argument("--tohumlar", default="0-9")
    p.add_argument("--env", default="pist", choices=ENV_KINDS)
    p.add_argument("--arac", default="yuvarlak11", choices=list(ARACLAR))
    p.add_argument("--politikalar", nargs="+", default=["kural"] + PROFIL + TOPLULUK + ["uc_konservatif"])
    p.add_argument("--bolum", type=int, default=1000)
    p.add_argument("--seed0", type=int, default=DOGRULAMA0)
    p.add_argument("--imu-kapali", action="store_true")
    p.add_argument("--parca", type=int, default=250, help="bir işlemdeki bölüm sayısı (sonucu değiştirmez)")
    p.add_argument("--isci", type=int, default=os.cpu_count())
    p.add_argument("--out", required=True)
    a = p.parse_args()
    if a.birlestir:
        return birlestir(a.birlestir, a.out)
    if not a.modeller:
        p.error("--modeller gerekli")
    del a.birlestir
    T = tohum_listesi(a.tohumlar); os.makedirs(a.out, exist_ok=True)
    ek = dict(imu_kapali=True) if a.imu_kapali else {}
    parcalar = [range(a.seed0 + i, a.seed0 + min(i + a.parca, a.bolum)) for i in range(0, a.bolum, a.parca)]
    # kural ajanı tohumdan bağımsızdır; bir kez oynanır, her dosyaya aynısı yazılır
    isler = [(a.modeller, t, ad, T, s, a.env, a.arac, ek) for ad in a.politikalar for t in (T[:1] if ad == "kural" else T) for s in parcalar]
    ham = {}
    with ProcessPoolExecutor(a.isci) as ex:
        for t, ad, s0, r in ex.map(_is, isler):
            ham.setdefault((t, ad), []).append((s0, r))
    ozet = {}
    for t in T:
        d = {}
        for ad in a.politikalar:
            rs = [r for _, r in sorted(ham[(T[0] if ad == "kural" else t, ad)], key=lambda x: x[0])]
            for k in ("sonuc", "adim", "ilerleme", "bolge"):
                d[f"{ad}__{k}"] = np.concatenate([r[k] for r in rs])
            d[f"{ad}__sigma_q"] = sum(r["sigma_q"] for r in rs)
            ozet.setdefault(ad, []).append([float((d[f"{ad}__sonuc"] == j).mean()) for j in range(3)])
        np.savez_compressed(os.path.join(a.out, f"tohum{t}.npz"), **d)
    env = make_env(a.env, 0, test=True, arac=a.arac, episode_seeds=[a.seed0], **ek)
    json.dump(dict(komut=vars(a), sim=asdict(env.c), bolgeler=ZONE_NAMES), open(os.path.join(a.out, "config.json"), "w"), indent=1, ensure_ascii=False)
    print(f"{'politika':<22}" + "".join(f"{s:>12}" for s in SONUC) + "   tohum tohum başarı")
    for ad, v in ozet.items():
        v = np.array(v); print(f"{ad:<22}" + "".join(f"{x:>12.3f}" for x in v.mean(0)) + "   " + " ".join(f"{x:.3f}" for x in v[:, 0]))


if __name__ == "__main__":
    main()
