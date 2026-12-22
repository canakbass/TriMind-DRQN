"""Tekil modeller ve topluluk (ensemble) birleştirme yöntemlerini aynı test bölümlerinde karşılaştır.

python -m engel.ensemble --models agresif=out/a/model.pt dengeli=out/d/model.pt konservatif=out/k/model.pt \
    --episodes 500 --out out/ensemble_s0

Her bölüm kendi tohumuyla kurulur; bu yüzden bütün politikalar aynı dünyayı ve aynı sensör gürültüsünü görür
(eşleştirilmiş karşılaştırma). Birleştirme yöntemleri (rapordaki üç yöntem):
  ortalama      : Q = (1/N) sum Q_i
  en_yakin_ikili: Q vektörleri birbirine en yakın iki modelin ortalaması
  dinamik       : engele yaklaştıkça konservatif modelin, açıkta agresif modelin ağırlığı artar
Q ölçekleri profiller arasında farklı olduğundan (ödül ağırlıkları farklı) her yöntem iki türlü denenir:
ham Q ve her modelde eylemler üzerinden standartlaştırılmış Q ("_norm").
"""
import argparse, json, os
import numpy as np
import torch

from .envs import make_env, ENV_KINDS
from .pist import ZONE_NAMES
from .drqn import DRQN

from .politika import CRIT_DIST, RULE_THRESH, rule_policy, norm_q, combine  # robotla aynı kod


def run_policies(models, names, policies, episodes, seed0, env_kind):
    """Her politika için her bölümün sonucu: 0 başarı, 1 çarpışma, 2 süre doldu; adım sayısı; sigmaQ kayıtları."""
    out = {}
    for pol in policies:
        envs = [make_env(env_kind, 1, "dengeli", seed0 + e, test=True) for e in range(episodes)]
        cfg = envs[0].c
        prog = np.zeros(episodes); zone_end = np.zeros(episodes, int)
        obs = np.concatenate([e.reset() for e in envs])
        hcs = [m.zero_state(episodes) for m in models]
        alive = np.ones(episodes, bool)
        result = np.full(episodes, -1); steps = np.zeros(episodes, int)
        sig_crit, sig_safe = [], []
        with torch.no_grad():
            while alive.any():
                qs = []
                for k, m in enumerate(models):
                    q, hcs[k] = m(torch.from_numpy(obs)[:, None], hcs[k])
                    qs.append(q[:, 0].numpy())
                q = np.stack(qs)                                   # (M, B, A)
                us_min = obs[:, :2].min(1) * cfg.us_max
                if pol == "kural":
                    act = rule_policy(obs, cfg.us_max)
                elif pol in names:
                    act = q[names.index(pol)].argmax(-1)
                else:
                    act = combine(pol, q, us_min, names)
                if len(models) > 1:
                    sq = norm_q(q).std(0).mean(-1)                 # modeller arası uyuşmazlık
                    crit = (us_min < CRIT_DIST) & alive
                    sig_crit.extend(sq[crit].tolist()); sig_safe.extend(sq[(~crit) & alive].tolist())
                for e in np.flatnonzero(alive):
                    o, _, d, inf = envs[e].step(act[e:e + 1])
                    obs[e] = o[0]
                    if d[0]:
                        alive[e] = False; steps[e] = inf["steps"][0]
                        prog[e] = inf.get("progress", np.ones(1))[0]; zone_end[e] = inf.get("zone", np.zeros(1, int))[0]
                        result[e] = 0 if inf["success"][0] else (1 if inf["collision"][0] else 2)
        out[pol] = dict(result=result, steps=steps, progress=prog, zone_end=zone_end,
                        sigma_q_kritik=float(np.mean(sig_crit)) if sig_crit else None,
                        sigma_q_guvenli=float(np.mean(sig_safe)) if sig_safe else None)
    return out


def summarize(r):
    res, st = r["result"], r["steps"]
    ok = res == 0
    col_zone = {}
    for z in r["zone_end"][res == 1]:
        col_zone[ZONE_NAMES[int(z)]] = col_zone.get(ZONE_NAMES[int(z)], 0) + 1
    return dict(ort_tamamlanan=float(r["progress"].mean()), carpisma_bolgesi=col_zone,basari=float(ok.mean()), carpisma=float((res == 1).mean()), sure_doldu=float((res == 2).mean()),
                ort_sure_sn_basarili=float(st[ok].mean() * 0.1) if ok.any() else None,
                sigma_q_kritik=r["sigma_q_kritik"], sigma_q_guvenli=r["sigma_q_guvenli"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True, help="ad=yol; ad profil adı olmalı")
    p.add_argument("--env", default="pist", choices=ENV_KINDS)
    p.add_argument("--hid", type=int, default=64)
    p.add_argument("--episodes", type=int, default=500)
    p.add_argument("--seed0", type=int, default=1_000_000, help="test tohumları eğitimdekilerden ayrı")
    p.add_argument("--no-ensemble", action="store_true")
    p.add_argument("--out", default="out/ensemble")
    a = p.parse_args()
    names, models = [], []
    for s in a.models:
        n, path = s.split("=", 1)
        m = DRQN(hid=a.hid); m.load_state_dict(torch.load(path, map_location="cpu")); m.eval()
        names.append(n); models.append(m)
    pols = ["kural"] + list(names)
    if not a.no_ensemble and len(models) > 1:
        for meth in ["ortalama", "en_yakin_ikili", "dinamik"]:
            pols += [meth, meth + "_norm"]
    raw = run_policies(models, names, pols, a.episodes, a.seed0, a.env)
    os.makedirs(a.out, exist_ok=True)
    np.savez(f"{a.out}/bolumler.npz", **{f"{k}__result": v["result"] for k, v in raw.items()},
             **{f"{k}__steps": v["steps"] for k, v in raw.items()},
             **{f"{k}__progress": v["progress"] for k, v in raw.items()},
             **{f"{k}__zone": v["zone_end"] for k, v in raw.items()})
    summ = {k: summarize(v) for k, v in raw.items()}
    json.dump(dict(models=a.models, episodes=a.episodes, seed0=a.seed0, sonuc=summ), open(f"{a.out}/ozet.json", "w"), indent=1)
    print(f"{'politika':<22}{'basari':>8}{'carpisma':>10}{'sure':>7}{'ort_sn':>8}{'sQ_krit':>9}{'sQ_guv':>8}{'tamam':>7}  carpisma yerleri")
    for k, s in summ.items():
        f = lambda v, w=8, d=3: f"{v:>{w}.{d}f}" if v is not None else f"{'-':>{w}}"
        print(f"{k:<22}{f(s['basari'])}{f(s['carpisma'], 10)}{f(s['sure_doldu'], 7)}{f(s['ort_sure_sn_basarili'], 8, 1)}"
              f"{f(s['sigma_q_kritik'], 9)}{f(s['sigma_q_guvenli'])}{f(s['ort_tamamlanan'], 7, 2)}  {s['carpisma_bolgesi']}")


if __name__ == "__main__":
    main()
