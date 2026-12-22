"""Eğitilmiş modelleri robota hazırla (Kaggle'da, torch ile):
  1) model.pt -> npz (torch'suz NumPy politikası için)
  2) NumPy ileri geçişi PyTorch ile karşılaştır (gerçek simülasyon gözlemlerinde)
  3) NumPy topluluğunun daha önce ölçülen test bölümlerini aynen tekrarladığını doğrula
  4) Robota konacak tohumu AYRI doğrulama bölümleriyle seç (test bölümlerine bakmadan)
  5) Seçilen topluluğun videosunu üret

python -m engel.disa_aktar --girdi /kaggle/input --out out
"""
import argparse, glob, json, os, shutil
import numpy as np
import torch

from .drqn import DRQN
from .envs import make_env
from .politika import NumpyDRQN, EnsemblePolicy, export_torch_model, G, US_MAX, W_TURN
from .pist import PistConfig

NAMES = ["agresif", "dengeli", "konservatif"]


def find(girdi, pattern):
    r = sorted(glob.glob(os.path.join(girdi, "**", pattern), recursive=True))
    if not r:
        raise FileNotFoundError(pattern)
    return r[0]


def rollout_obs(n=16, T=300, seed=5):
    env = make_env("pist", n, "dengeli", seed)
    obs = [env.reset()]; rng = np.random.default_rng(seed)
    for _ in range(T - 1):
        o, _, _, _ = env.step(rng.integers(0, 3, n)); obs.append(o)
    return np.stack(obs, 1).astype(np.float32)          # (n, T, 8)


def run_episodes(pol, seeds, method):
    """EnsemblePolicy ile eşleştirilmiş bölümler; ensemble.run_policies ile aynı kurulum."""
    pol.method = method
    envs = [make_env("pist", 1, "dengeli", s, test=True) for s in seeds]
    E = len(envs)
    obs = np.concatenate([e.reset() for e in envs]); pol.reset(E)
    alive = np.ones(E, bool); result = np.full(E, -1)
    while alive.any():
        a, _ = pol.act(obs)
        for e in np.flatnonzero(alive):
            o, _, d, inf = envs[e].step(a[e:e + 1]); obs[e] = o[0]
            if d[0]:
                alive[e] = False
                result[e] = 0 if inf["success"][0] else (1 if inf["collision"][0] else 2)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--girdi", default="/kaggle/input")
    p.add_argument("--out", default="out")
    p.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    p.add_argument("--kontrol-bolum", type=int, default=100, help="test tekrarı için bölüm sayısı")
    p.add_argument("--dogrulama-bolum", type=int, default=300)
    a = p.parse_args()
    rapor = dict(birebirlik={}, test_tekrari={}, dogrulama={})
    obs = rollout_obs()

    for S in a.seeds:
        d = os.path.join(a.out, "modeller", f"s{S}"); os.makedirs(d, exist_ok=True)
        for n in NAMES:
            pt = find(a.girdi, f"{n}_s{S}/model.pt")
            export_torch_model(pt, f"{d}/{n}.npz")
            tm = DRQN(); tm.load_state_dict(torch.load(pt, map_location="cpu")); tm.eval()
            with torch.no_grad():
                q_t, _ = tm(torch.from_numpy(obs))
            nm = NumpyDRQN.load(f"{d}/{n}.npz"); st = nm.zero_state(obs.shape[0]); q_n = []
            for t in range(obs.shape[1]):
                q, st = nm.step(obs[:, t], st); q_n.append(q)
            q_n = np.stack(q_n, 1); q_t = q_t.numpy()
            rapor["birebirlik"][f"{n}_s{S}"] = dict(max_mutlak_fark=float(np.abs(q_n - q_t).max()),
                                                     eylem_uyumu=float((q_n.argmax(-1) == q_t.argmax(-1)).mean()))
        # 3) test bölümlerinin tekrarı (ensemble.py: seed0 = 1_000_000)
        z = np.load(find(a.girdi, f"ensemble_s{S}/bolumler.npz"))
        pol = EnsemblePolicy.from_dir(d)
        k = a.kontrol_bolum
        r_np = run_episodes(pol, range(1_000_000, 1_000_000 + k), "dinamik")
        r_old = z["dinamik__result"][:k]
        rapor["test_tekrari"][f"s{S}"] = dict(ayni_sonuc_orani=float((r_np == r_old).mean()),
                                             numpy_basari=float((r_np == 0).mean()), onceki_basari=float((r_old == 0).mean()))
        # 4) doğrulama (test tohumlarından ayrı: 2_000_000+)
        r_val = run_episodes(pol, range(2_000_000, 2_000_000 + a.dogrulama_bolum), "dinamik")
        rapor["dogrulama"][f"s{S}"] = float((r_val == 0).mean())
        print(f"s{S}:", json.dumps({k2: v[f's{S}'] if k2 != 'birebirlik' else None for k2, v in rapor.items()},
                                   ensure_ascii=False), flush=True)

    best = max(a.seeds, key=lambda S: rapor["dogrulama"][f"s{S}"])
    robot = os.path.join(a.out, "robot_modeli"); os.makedirs(robot, exist_ok=True)
    for n in NAMES:
        shutil.copy(f"{a.out}/modeller/s{best}/{n}.npz", f"{robot}/{n}.npz")
    c = PistConfig()
    meta = dict(secilen_tohum=best, secim="ayrı doğrulama bölümlerinde (2.000.000+) en yüksek dinamik güvenlik başarısı",
                dogrulama_basari=rapor["dogrulama"], yontem="dinamik", modeller=NAMES,
                gozlem=dict(sira=["us_sol_m", "us_sag_m", "ax", "ay", "az", "gx", "gy", "gz"],
                            olcek=dict(us=US_MAX, ivme=G, jiro=W_TURN),
                            eksen="gövde: x ileri, y sol, z yukarı; ivmeölçer dururken az=+g; sola dönüşte gz>0; burun yukarı eğimde ax>0"),
                eylem=["ileri", "sol", "sag"],
                arac=dict(dt=c.dt, v_ileri=c.v_fwd, v_donus=c.v_turn, w_donus=c.w_turn, yaricap=c.robot_r,
                          sensor_aci_derece=c.sensor_angle_deg, sensor_ofset=c.sensor_offset))
    json.dump(meta, open(f"{robot}/meta.json", "w"), indent=1, ensure_ascii=False)
    json.dump(rapor, open(f"{a.out}/disa_aktarma_raporu.json", "w"), indent=1, ensure_ascii=False)
    print("BIREBIRLIK:", json.dumps(rapor["birebirlik"]), flush=True)
    print("SECILEN TOHUM:", best, rapor["dogrulama"], flush=True)


if __name__ == "__main__":
    main()
