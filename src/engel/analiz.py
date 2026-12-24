"""Tohum düzeyinde istatistik: python -m engel.analiz out/test_pist --out sonuclar/pist
İki eğitim düzeni (ör. IMU'lu ve IMU'suz): python -m engel.analiz out/test_pist --karsi out/test_imusuz --out sonuclar/imu

Bağımsız tekrar birimi EĞİTİM TOHUMUDUR; aynı pistler her tohumda yeniden kullanıldığı için pistler bağımsız örnek sayılmaz.
Ana karşılaştırma önceden sabittir (ANALIZ_PLANI.md): dinamik - konservatif, başarı oranı.
  - tohum başına eşli fark, eşli t-testi (iki yönlü), %95 güven aralığı; yanında Wilcoxon işaretli sıra
  - önyükleme aralığı: tohumlar ve pistler birlikte yeniden örneklenir
  - ANOVA (başvurudaki söz): tohumlar tekrarlı ölçüm; üç tekil + üç topluluk yöntemi, Greenhouse-Geisser düzeltmeli
  - ikincil karşılaştırmalar (sabit liste, IKINCIL): aynı test, Holm düzeltmesi
  - 'uc_konservatif' tohumlar arasında model paylaştığı için teste girmez, yalnız betimlenir
"""
import argparse, glob, json, os, re
import numpy as np
from scipy import stats

ETIKET = {"kural": "Kural tabanlı", "agresif": "DRQN agresif", "dengeli": "DRQN dengeli", "konservatif": "DRQN konservatif",
          "ortalama": "Topluluk: ortalama", "ortalama_norm": "Topluluk: ortalama (norm.)",
          "en_yakin_ikili": "Topluluk: en yakın ikili", "en_yakin_ikili_norm": "Topluluk: en yakın ikili (norm.)",
          "dinamik": "Topluluk: dinamik güvenlik", "dinamik_norm": "Topluluk: dinamik güvenlik (norm.)",
          "dinamik_suzgec": "Topluluk: dinamik, süzgeçli kapı", "kapi_ikili": "Topluluk: agresif + konservatif kapı",
          "uc_konservatif": "3 × konservatif (ortalama)"}
ANA, KARSI = "dinamik", "konservatif"
IKINCIL = [("dinamik", "kural"), ("dinamik", "ortalama"), ("dinamik", "en_yakin_ikili"), ("dinamik", "kapi_ikili"),
           ("dinamik", "dinamik_norm"), ("dinamik", "dinamik_suzgec"), ("ortalama", "konservatif"), ("en_yakin_ikili", "konservatif")]


ANOVA_POL = ["agresif", "dengeli", "konservatif", "ortalama", "en_yakin_ikili", "dinamik"]


def esli_test(a, b):
    """a, b: (S,) tohum başarıları. Fark a-b."""
    d = np.asarray(a) - np.asarray(b); S = len(d)
    r = dict(fark=float(d.mean()), tohum_farklari=[round(float(x), 4) for x in d], S=S)
    if S > 1 and d.std(ddof=1) > 0:
        se = d.std(ddof=1) / np.sqrt(S); h = stats.t.ppf(0.975, S - 1) * se
        r.update(t=float(d.mean() / se), sd=S - 1, p=float(stats.ttest_1samp(d, 0).pvalue), ga95=[float(d.mean() - h), float(d.mean() + h)],
                 p_wilcoxon=float(stats.wilcoxon(d).pvalue))
    else:
        r.update(t=None, sd=S - 1, p=None, ga95=None, p_wilcoxon=None)
    return r


def tekrarli_anova(X):
    """X: (S, K) tohum x politika başarıları. Tekrarlı ölçüm ANOVA, Greenhouse-Geisser düzeltmeli p."""
    X = np.asarray(X, float); S, K = X.shape
    m = X.mean(); ss_p = S * ((X.mean(0) - m) ** 2).sum()
    E = X - X.mean(0) - X.mean(1, keepdims=True) + m
    d1, d2 = K - 1, (K - 1) * (S - 1)
    F = (ss_p / d1) / ((E ** 2).sum() / d2)
    C = np.cov(X.T); P = np.eye(K) - 1 / K; C = P @ C @ P                    # çift merkezlenmiş kovaryans
    eps = float(np.clip(np.trace(C) ** 2 / (d1 * (C ** 2).sum()), 1 / d1, 1))
    return dict(F=float(F), sd=[d1, d2], epsilon=eps, p=float(stats.f.sf(F, d1, d2)), p_gg=float(stats.f.sf(F, d1 * eps, d2 * eps)))


def onyukleme(A, B, n=10_000, seed=0):
    """A, B: (S, E) ikili sonuçlar. Tohum ve pist birlikte yeniden örneklenerek farkın %95 aralığı."""
    rng = np.random.default_rng(seed); D = A.astype(float) - B; S, E = D.shape
    w_s = rng.multinomial(S, np.full(S, 1 / S), n) / S
    w_e = rng.multinomial(E, np.full(E, 1 / E), n) / E
    return np.percentile(np.einsum("ns,se,ne->n", w_s, D, w_e, optimize=True), [2.5, 97.5]).tolist()


def holm(ps):
    ps = np.asarray(ps, float); k = np.argsort(ps); m = len(ps); out = np.empty(m); en = 0.0
    for i, j in enumerate(k):
        en = max(en, min(1.0, (m - i) * ps[j])); out[j] = en
    return out.tolist()


def yukle(d):
    fs = sorted(glob.glob(os.path.join(d, "tohum*.npz")), key=lambda f: int(re.search(r"tohum(\d+)", f).group(1)))
    Z = [np.load(f) for f in fs]
    pol = [k[:-7] for k in Z[0].files if k.endswith("__sonuc")]
    al = lambda k: {p: np.stack([z[f"{p}__{k}"] for z in Z]) for p in pol}
    return pol, al("sonuc"), al("adim"), al("ilerleme"), al("bolge"), al("sigma_q"), json.load(open(os.path.join(d, "config.json")))


def analiz(d):
    pol, son, adim, iler, bolge, sq, cfg = yukle(d)
    S, E = son[pol[0]].shape
    basari = {p: (son[p] == 0) for p in pol}
    tablo = {}
    for p in pol:
        oran = basari[p].mean(1); car = son[p] == 1
        q = sq[p].sum(0)
        tablo[p] = dict(basari=float(oran.mean()), tohum_std=float(oran.std(ddof=1)) if S > 1 and p != "kural" else None,
                        tohumlar=oran.round(4).tolist(), carpisma=float(car.mean()), sure_doldu=float((son[p] == 2).mean()),
                        ilerleme=float(iler[p].mean()), sure_sn=float(adim[p][basari[p]].mean() * cfg["sim"]["dt"]) if basari[p].any() else None,
                        carpisma_yeri={cfg["bolgeler"][z]: int((bolge[p][car] == z).sum()) for z in np.unique(bolge[p][car])},
                        sigma_q=[float(q[j, 0] / q[j, 1]) if q[j, 1] else None for j in (0, 1)])
    R = dict(tohum_sayisi=S, pist_sayisi=E, seed0=cfg["komut"]["seed0"], tablo=tablo)
    if ANA in pol and KARSI in pol:
        R["ana"] = dict(karsilastirma=f"{ANA} - {KARSI}", **esli_test(basari[ANA].mean(1), basari[KARSI].mean(1)),
                        onyukleme95=onyukleme(basari[ANA], basari[KARSI]))
        T = [dict(karsilastirma=f"{a} - {b}", **esli_test(basari[a].mean(1), basari[b].mean(1))) for a, b in IKINCIL if a in pol and b in pol]
        g = [t for t in T if t["p"] is not None]
        for t, h in zip(g, holm([t["p"] for t in g])):
            t["p_holm"] = h
        R["ikincil"] = T
    if S > 1 and all(p in pol for p in ANOVA_POL):
        R["anova"] = tekrarli_anova(np.stack([basari[p].mean(1) for p in ANOVA_POL], 1))
    return R


def markdown(R):
    f = lambda v, d=3: "-" if v is None else f"{v:.{d}f}"
    pf = lambda v: "-" if v is None else (f"{v:.3f}" if v >= 0.001 else f"{v:.1e}")
    L = [f"{R['tohum_sayisi']} eğitim tohumu × {R['pist_sayisi']} pist (tohum {R['seed0']}+). ± : tohumlar arası standart sapma.", "",
         "| Politika | Başarı | Çarpışma | Süre doldu | Ort. ilerleme | Süre (sn, başarılı) |", "|---|---|---|---|---|---|"]
    for p, r in R["tablo"].items():
        pm = f" ± {r['tohum_std']:.3f}" if r["tohum_std"] is not None else ""
        L.append(f"| {ETIKET.get(p, p)} | {f(r['basari'])}{pm} | {f(r['carpisma'])} | {f(r['sure_doldu'])} | {f(r['ilerleme'], 2)} | {f(r['sure_sn'], 1)} |")
    if "ana" in R:
        a = R["ana"]; ga = a["ga95"] or [None, None]
        L += ["", f"**Ana karşılaştırma ({a['karsilastirma']}):** fark {a['fark']:+.3f}, %95 GA [{f(ga[0])}, {f(ga[1])}], "
                  f"t({a['sd']}) = {f(a['t'], 2)}, p = {pf(a['p'])}; Wilcoxon p = {pf(a['p_wilcoxon'])}; "
                  f"tohum+pist önyüklemesi [{f(a['onyukleme95'][0])}, {f(a['onyukleme95'][1])}].", "",
              "İkincil karşılaştırmalar (Holm düzeltmeli):", "", "| Karşılaştırma | Fark | %95 GA | p | p (Holm) |", "|---|---|---|---|---|"]
        for t in R["ikincil"]:
            ga = t["ga95"] or [None, None]
            L.append(f"| {t['karsilastirma']} | {t['fark']:+.3f} | [{f(ga[0])}, {f(ga[1])}] | {pf(t['p'])} | {pf(t.get('p_holm'))} |")
    if "anova" in R:
        v = R["anova"]
        L += ["", f"Tekrarlı ölçüm ANOVA (üç tekil + üç topluluk, tohum düzeyinde): F({v['sd'][0]}, {v['sd'][1]}) = {v['F']:.1f}, "
                  f"ε = {v['epsilon']:.2f}, p = {pf(v['p_gg'])} (Greenhouse-Geisser)."]
    zn = sorted({z for r in R["tablo"].values() for z in r["carpisma_yeri"]})
    if zn:
        L += ["", "Çarpışma yerleri (bütün tohumların toplamı):", "", "| Politika | " + " | ".join(zn) + " |", "|---" * (len(zn) + 1) + "|"]
        L += [f"| {ETIKET.get(p, p)} | " + " | ".join(str(r["carpisma_yeri"].get(z, 0)) for z in zn) + " |" for p, r in R["tablo"].items()]
    return "\n".join(L) + "\n"


def iki_duzen(d1, d2):
    """Aynı pistlerde iki ayrı eğitim düzeni: politika başına tohum düzeyinde Welch testi (modeller bağımsız eğitildi)."""
    (p1, s1, *_, c1), (p2, s2, *_, c2) = yukle(d1), yukle(d2)
    if any(c1["komut"][k] != c2["komut"][k] for k in ("seed0", "bolum", "env", "arac")):
        raise SystemExit("iki klasör aynı pistlerde üretilmemiş")
    R = {}
    for p in [p for p in p1 if p in p2 and p != "kural"]:
        a, b = (s1[p] == 0).mean(1), (s2[p] == 0).mean(1); t = stats.ttest_ind(a, b, equal_var=False); ci = t.confidence_interval()
        R[p] = dict(basari=[float(a.mean()), float(b.mean())], fark=float(a.mean() - b.mean()), ga95=[float(ci.low), float(ci.high)], p=float(t.pvalue), n=[len(a), len(b)])
    L = [f"{d1} − {d2} (politika başına Welch t-testi, tohum düzeyinde; düzeltmesiz, betimleyici)", "",
         "| Politika | Birinci | İkinci | Fark | %95 GA | p |", "|---|---|---|---|---|---|"]
    for p, r in R.items():
        L.append(f"| {ETIKET.get(p, p)} | {r['basari'][0]:.3f} | {r['basari'][1]:.3f} | {r['fark']:+.3f} | [{r['ga95'][0]:.3f}, {r['ga95'][1]:.3f}] | {r['p']:.2g} |")
    return R, "\n".join(L) + "\n"


def grafik(R, yol):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    T = R["tablo"]; pol = list(T)[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 0.36 * len(pol) + 1.2), dpi=150)
    for i, p in enumerate(pol):
        c = "#777777" if p == "kural" else ("#4c72b0" if p in ("agresif", "dengeli", "konservatif") else "#dd8452")
        t = T[p]["tohumlar"] if p != "kural" else T[p]["tohumlar"][:1]
        ax.plot(t, [i] * len(t), "o", ms=4, color=c, alpha=.45, mew=0)
        ax.plot([T[p]["basari"]] * 2, [i - .3, i + .3], color=c, lw=2.5)
    ax.set_yticks(range(len(pol))); ax.set_yticklabels([ETIKET.get(p, p) for p in pol], fontsize=8)
    ax.set_xlabel("Başarı oranı (nokta: bir eğitim tohumu, çizgi: ortalama)", fontsize=8); ax.tick_params(axis="x", labelsize=8)
    ax.grid(axis="x", alpha=.3); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(yol); plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dir", help="degerlendir çıktısı")
    p.add_argument("--karsi", help="aynı pistlerde ikinci eğitim düzeninin çıktısı")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.karsi:
        R, md = iki_duzen(a.dir, a.karsi)
    else:
        R = analiz(a.dir); md = markdown(R); grafik(R, os.path.join(a.out, "basari.png"))
    json.dump(R, open(os.path.join(a.out, "analiz.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(a.out, "tablo.md"), "w").write(md)
    print(md)


if __name__ == "__main__":
    main()
