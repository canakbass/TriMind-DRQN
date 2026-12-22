"""Tohumlar arası özet + istatistik testleri: python -m engel.analiz kaggle/jobs/tam_s*/cikti/out/ensemble_s* --out sonuclar"""
import argparse, json, os
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ETIKET = {"kural": "Kural tabanlı", "agresif": "DRQN agresif", "dengeli": "DRQN dengeli", "konservatif": "DRQN temkinli",
          "ortalama": "Ens. ortalama", "ortalama_norm": "Ens. ortalama (norm.)",
          "en_yakin_ikili": "Ens. en yakın ikili", "en_yakin_ikili_norm": "Ens. en yakın ikili (norm.)",
          "dinamik": "Ens. dinamik güvenlik", "dinamik_norm": "Ens. dinamik güvenlik (norm.)"}
TEKIL = ["agresif", "dengeli", "konservatif"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dirs", nargs="+")
    p.add_argument("--out", default="sonuclar")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    runs = []
    for d in sorted(a.dirs):
        z = np.load(os.path.join(d, "bolumler.npz")); o = json.load(open(os.path.join(d, "ozet.json")))
        runs.append(dict(dir=d, z=z, ozet=o["sonuc"]))
    pols = list(runs[0]["ozet"].keys())
    S = len(runs)
    succ = {k: np.stack([(r["z"][f"{k}__result"] == 0).astype(float) for r in runs]) for k in pols}   # (S, E)
    coll = {k: np.stack([(r["z"][f"{k}__result"] == 1).astype(float) for r in runs]) for k in pols}

    tablo = {}
    for k in pols:
        seed_rates = succ[k].mean(1)
        sq_k = [r["ozet"][k]["sigma_q_kritik"] for r in runs]
        sq_g = [r["ozet"][k]["sigma_q_guvenli"] for r in runs]
        prog_k = [r["ozet"][k].get("ort_tamamlanan") for r in runs]
        zones_k = {}
        for r in runs:
            for z, c in (r["ozet"][k].get("carpisma_bolgesi") or {}).items():
                zones_k[z] = zones_k.get(z, 0) + c
        tablo[k] = dict(tamamlanan_ort=float(np.mean(prog_k)) if None not in prog_k else None, carpisma_yerleri=zones_k,
                        basari_ort=float(seed_rates.mean()), basari_tohum_std=float(seed_rates.std(ddof=1)) if S > 1 else None,
                        basari_tohumlar=seed_rates.round(3).tolist(), carpisma_ort=float(coll[k].mean()),
                        sigma_q_kritik=float(np.mean(sq_k)) if None not in sq_k else None,
                        sigma_q_guvenli=float(np.mean(sq_g)) if None not in sq_g else None)

    # Her tohumda en iyi tekil modele karşı (eşleştirilmiş, aynı bölümler) - topluluk yöntemleri
    best_single = np.stack([succ[max(TEKIL, key=lambda k: succ[k][s].mean())][s] for s in range(S)])  # (S,E)
    testler = {}
    for k in pols:
        if k in TEKIL:
            continue
        diff = (succ[k] - best_single).ravel()
        t, pval = stats.ttest_rel(succ[k].ravel(), best_single.ravel())
        # McNemar (ikili sonuçlar için daha uygun eşleştirilmiş test)
        b = int(((succ[k] == 1) & (best_single == 0)).sum()); c = int(((succ[k] == 0) & (best_single == 1)).sum())
        mc = stats.binomtest(b, b + c, 0.5).pvalue if b + c > 0 else 1.0
        testler[k] = dict(fark_ort=float(diff.mean()), t=float(t), p_ttest=float(pval), mcnemar_b=b, mcnemar_c=c, p_mcnemar=float(mc))
    anova = stats.f_oneway(*[succ[k].ravel() for k in pols])

    sonuc = dict(tohum_sayisi=S, bolum_sayisi=int(succ[pols[0]].shape[1]), tablo=tablo,
                 en_iyi_tekile_karsi=testler, anova=dict(F=float(anova.statistic), p=float(anova.pvalue)))
    json.dump(sonuc, open(os.path.join(a.out, "analiz.json"), "w"), indent=1, ensure_ascii=False)

    L = ["| Politika | Başarı (ort.) | Tohumlar arası std | Çarpışma | Tamamlanan pist | σQ kritik | σQ güvenli |", "|---|---|---|---|---|---|---|"]
    f = lambda v, d=3: f"{v:.{d}f}" if v is not None else "-"
    for k in pols:
        r = tablo[k]
        L.append(f"| {ETIKET.get(k, k)} | {f(r['basari_ort'])} | {f(r['basari_tohum_std'])} | {f(r['carpisma_ort'])} | {f(r['tamamlanan_ort'], 2)} | "
                 f"{f(r['sigma_q_kritik'])} | {f(r['sigma_q_guvenli'])} |")
    L += ["", "En iyi tekil DRQN'e karşı (eşleştirilmiş, aynı test bölümleri):", "",
          "| Politika | Başarı farkı | t | p (t-testi) | p (McNemar) |", "|---|---|---|---|---|"]
    for k, r in testler.items():
        L.append(f"| {ETIKET.get(k, k)} | {r['fark_ort']:+.3f} | {r['t']:.2f} | {r['p_ttest']:.3g} | {r['p_mcnemar']:.3g} |")
    if any(tablo[k]["carpisma_yerleri"] for k in pols):
        zn = sorted({z for k in pols for z in tablo[k]["carpisma_yerleri"]})
        L += ["", "Çarpışmaların öğelere dağılımı (3 tohum toplamı):", "",
              "| Politika | " + " | ".join(zn) + " |", "|---" * (len(zn) + 1) + "|"]
        for k in pols:
            L.append(f"| {ETIKET.get(k, k)} | " + " | ".join(str(tablo[k]["carpisma_yerleri"].get(z, 0)) for z in zn) + " |")
    L += ["", f"Tek yönlü ANOVA (tüm politikalar, bölüm başarısı): F={anova.statistic:.2f}, p={anova.pvalue:.3g}"]
    open(os.path.join(a.out, "tablo.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=130)
    m = [tablo[k]["basari_ort"] for k in pols]
    e = [tablo[k]["basari_tohum_std"] or 0 for k in pols]
    col = ["#999" if k == "kural" else ("#4c72b0" if k in TEKIL else "#dd8452") for k in pols]
    ax.bar(range(len(pols)), m, yerr=e, color=col, capsize=3)
    ax.set_xticks(range(len(pols))); ax.set_xticklabels([ETIKET.get(k, k) for k in pols], rotation=35, ha="right", fontsize=8)
    ax.set_ylabel("Başarı oranı"); ax.set_ylim(0, 1)
    ax.set_title(f"Simülasyon test başarısı ({S} tohum × {succ[pols[0]].shape[1]} eşleştirilmiş bölüm; hata çubuğu: tohumlar arası std)", fontsize=9)
    ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "basari_grafik.png")); plt.close(fig)


if __name__ == "__main__":
    main()
