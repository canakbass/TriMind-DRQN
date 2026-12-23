"""Tek bir DRQN ajanı eğit: python -m engel.train --profile dengeli --seed 0 --out out/pist/dengeli_s0"""
import argparse, json, os, time
from collections import deque
import numpy as np
import torch

from .degerlendir import bolumleri_oyna, DOGRULAMA0
from .politika import EnsemblePolicy, NumpyDRQN
from .sim import PROFILES, ENV_KINDS, ARACLAR, make_env
from dataclasses import asdict
from .drqn import DRQN, SeqReplay, EpisodeChunker, td_loss


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env", default="pist", choices=ENV_KINDS)
    p.add_argument("--arac", default="yuvarlak11", choices=list(ARACLAR))
    p.add_argument("--imu-kapali", action="store_true", help="yalnız ultrasonik (IMU kanalları sabit)")
    p.add_argument("--profile", default="dengeli", choices=list(PROFILES))
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--steps", type=int, default=5_000_000, help="toplam ortam geçişi")
    p.add_argument("--n-envs", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--gamma", type=float, default=0.97)
    p.add_argument("--hid", type=int, default=64)
    p.add_argument("--seq-len", type=int, default=40)
    p.add_argument("--stride", type=int, default=20)
    p.add_argument("--burn", type=int, default=10)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--replay", type=int, default=20000, help="dizi sayısı")
    p.add_argument("--warmup", type=int, default=500, help="öğrenme başlamadan önceki dizi sayısı")
    p.add_argument("--update-every", type=int, default=1, help="kaç vektör adımında bir güncelleme")
    p.add_argument("--target-every", type=int, default=250)
    p.add_argument("--eps-start", type=float, default=1.0)
    p.add_argument("--eps-end", type=float, default=0.05)
    p.add_argument("--eps-frac", type=float, default=0.3)
    p.add_argument("--log-every", type=int, default=50_000)
    p.add_argument("--dogrulama-bolum", type=int, default=300, help="eğitim sonunda doğrulama pistlerinde (2.000.000+) ölçüm")
    p.add_argument("--threads", type=int, default=0)
    p.add_argument("--out", default="out/run")
    a = p.parse_args()

    if a.threads:
        torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    os.makedirs(a.out, exist_ok=True)
    ek = dict(imu_kapali=a.imu_kapali)
    env = make_env(a.env, a.n_envs, a.profile, a.seed, arac=a.arac, **ek)
    json.dump(dict(args=vars(a), sim=asdict(env.c), reward=asdict(env.r)), open(f"{a.out}/config.json", "w"), indent=1)
    online, target = DRQN(hid=a.hid), DRQN(hid=a.hid)
    target.load_state_dict(online.state_dict())
    opt = torch.optim.Adam(online.parameters(), lr=a.lr)
    replay = SeqReplay(a.replay, a.seq_len, a.hid, seed=a.seed)
    chunker = EpisodeChunker(a.n_envs, a.seq_len, a.stride, a.hid)
    rng = np.random.default_rng(a.seed + 1)

    obs = env.reset(); hc = online.zero_state(a.n_envs)
    ep_ret = np.zeros(a.n_envs); recent = deque(maxlen=500)
    vec_steps = a.steps // a.n_envs
    n_upd, t0, last_log, losses, qs = 0, time.time(), 0, [], []
    log = open(f"{a.out}/log.csv", "w")
    log.write("steps,eps,episodes,ret,success,collision,timeout,loss,q,sps\n")
    for it in range(vec_steps):
        T = it * a.n_envs
        eps = max(a.eps_end, a.eps_start - (a.eps_start - a.eps_end) * T / (a.eps_frac * a.steps))
        h_np, c_np = hc[0][0].numpy().copy(), hc[1][0].numpy().copy()
        with torch.no_grad():
            q, hc = online(torch.from_numpy(obs)[:, None], hc)
        act = q[:, 0].argmax(-1).numpy()
        rnd = rng.random(a.n_envs) < eps
        act = np.where(rnd, rng.integers(0, 3, a.n_envs), act)
        nobs, rew, done, info = env.step(act)
        chunker.push(replay, obs, act, rew, done, h_np, c_np, nobs, term=info["success"] | info["collision"])
        ep_ret += rew
        for e in np.flatnonzero(done):
            recent.append((ep_ret[e], info["success"][e], info["collision"][e], info["timeout"][e]))
            ep_ret[e] = 0
        if done.any():
            m = torch.from_numpy(1.0 - done.astype(np.float32))[None, :, None]
            hc = (hc[0] * m, hc[1] * m)
        obs = nobs

        if replay.size >= a.warmup and it % a.update_every == 0:
            loss, qsa = td_loss(online, target, replay.sample(a.batch), a.gamma, a.burn)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(online.parameters(), 10.0); opt.step()
            n_upd += 1; losses.append(loss.item()); qs.append(qsa.item())
            if n_upd % a.target_every == 0:
                target.load_state_dict(online.state_dict())

        if T - last_log >= a.log_every or it == vec_steps - 1:
            last_log = T
            R = np.array(recent) if recent else np.zeros((1, 4))
            sps = (T + a.n_envs) / (time.time() - t0)
            row = [T + a.n_envs, eps, len(recent), R[:, 0].mean(), R[:, 1].mean(), R[:, 2].mean(), R[:, 3].mean(),
                   np.mean(losses) if losses else float("nan"), np.mean(qs) if qs else float("nan"), sps]
            log.write(",".join(f"{v:.4g}" for v in row) + "\n"); log.flush()
            print(f"[{a.profile} s{a.seed}] adim {row[0]:>9,} eps {eps:.2f} getiri {row[3]:6.2f} "
                  f"basari {row[4]:.2f} carpisma {row[5]:.2f} sure_doldu {row[6]:.2f} "
                  f"kayip {row[7]:.4f} Q {row[8]:.2f} | {sps:,.0f} adim/sn", flush=True)
            losses, qs = [], []

    torch.save(online.state_dict(), f"{a.out}/model.pt")
    np.savez(f"{a.out}/model.npz", **{k: v.numpy() for k, v in online.state_dict().items()})
    sure = time.time() - t0
    pol = EnsemblePolicy([NumpyDRQN.load(f"{a.out}/model.npz")], [a.profile], a.profile)
    r = bolumleri_oyna(pol, range(DOGRULAMA0, DOGRULAMA0 + a.dogrulama_bolum), a.env, a.arac, **ek)
    ev = dict(bolum=a.dogrulama_bolum, basari=float((r["sonuc"] == 0).mean()), carpisma=float((r["sonuc"] == 1).mean()),
              sure_doldu=float((r["sonuc"] == 2).mean()), ilerleme=float(r["ilerleme"].mean()), egitim_saniye=sure)
    json.dump(ev, open(f"{a.out}/dogrulama.json", "w"), indent=1)
    print(f"DOGRULAMA {a.out}:", json.dumps(ev), flush=True)


if __name__ == "__main__":
    main()
