"""DRQN: kodlayıcı -> LSTM -> Q başı; dizi tekrar belleği (saklanan gizli durum + ısınma)."""
import numpy as np
import torch
import torch.nn as nn

from .sim import OBS_DIM, N_ACT


class DRQN(nn.Module):
    def __init__(self, obs_dim=OBS_DIM, n_act=N_ACT, hid=64):
        super().__init__()
        self.hid = hid
        self.enc = nn.Sequential(nn.Linear(obs_dim, hid), nn.ReLU())
        self.lstm = nn.LSTM(hid, hid, batch_first=True)
        self.head = nn.Sequential(nn.Linear(hid, hid), nn.ReLU(), nn.Linear(hid, n_act))

    def forward(self, x, hc=None):          # x: (B, T, obs)
        y, hc = self.lstm(self.enc(x), hc)
        return self.head(y), hc

    def zero_state(self, b):
        z = torch.zeros(1, b, self.hid)
        return (z, z.clone())


class SeqReplay:
    """Sabit uzunluklu (L) diziler; her dizinin başındaki LSTM durumu da saklanır."""

    def __init__(self, cap, L, hid, obs_dim=OBS_DIM, seed=0):
        self.cap, self.L = cap, L
        self.obs = np.zeros((cap, L + 1, obs_dim), np.float32)
        self.act = np.zeros((cap, L), np.int64)
        self.rew = np.zeros((cap, L), np.float32)
        self.done = np.zeros((cap, L), np.float32)
        self.mask = np.zeros((cap, L), np.float32)
        self.h0 = np.zeros((cap, hid), np.float32)
        self.c0 = np.zeros((cap, hid), np.float32)
        self.i = 0; self.size = 0
        self.rng = np.random.default_rng(seed)

    def add(self, obs, act, rew, done, h0, c0, next_obs, drop_last=False):
        n = len(act); j = self.i
        self.obs[j] = 0; self.act[j] = 0; self.rew[j] = 0; self.done[j] = 0; self.mask[j] = 0
        self.obs[j, :n] = obs
        self.obs[j, n] = next_obs if next_obs is not None else 0
        self.act[j, :n] = act; self.rew[j, :n] = rew; self.done[j, :n] = done; self.mask[j, :n] = 1
        if drop_last:
            self.mask[j, n - 1] = 0
        self.h0[j] = h0; self.c0[j] = c0
        self.i = (j + 1) % self.cap; self.size = min(self.size + 1, self.cap)

    def sample(self, B):
        k = self.rng.integers(0, self.size, B)
        t = torch.from_numpy
        return (t(self.obs[k]), t(self.act[k]), t(self.rew[k]), t(self.done[k]), t(self.mask[k]),
                t(self.h0[k])[None], t(self.c0[k])[None])


class EpisodeChunker:
    """Her ortamın akışını L uzunluklu, `stride` kaydırmalı dizilere böler."""

    def __init__(self, n_envs, L, stride, hid):
        self.n, self.L, self.stride = n_envs, L, stride
        self.tr = [dict(o=[], a=[], r=[], d=[], h=[], c=[]) for _ in range(n_envs)]
        self.cs = [0] * n_envs

    def push(self, replay, obs, act, rew, done, h, c, next_obs, term=None):
        """obs: adımdan önceki gözlem; h,c: o gözlem işlenmeden önceki LSTM durumu.
        done: bölüm sınırı; term: gerçek son (çarpışma/başarı). Süre dolması kesmedir, önyükleme sürer."""
        term = done if term is None else term
        for e in range(self.n):
            T = self.tr[e]
            T["o"].append(obs[e]); T["a"].append(act[e]); T["r"].append(rew[e]); T["d"].append(float(term[e]))
            T["h"].append(h[e]); T["c"].append(c[e])
            if done[e]:
                n = len(T["a"])
                s = self.cs[e]
                while s < n:
                    end = min(s + self.L, n)
                    nxt = T["o"][end] if end < n else None
                    mask_last = end == n and not term[e]     # kesme: son adımın hedefi bilinmiyor
                    replay.add(np.stack(T["o"][s:end]), T["a"][s:end], T["r"][s:end], T["d"][s:end],
                               T["h"][s], T["c"][s], nxt, drop_last=mask_last)
                    if end == n:
                        break
                    s += self.stride
                self.tr[e] = dict(o=[], a=[], r=[], d=[], h=[], c=[]); self.cs[e] = 0
            else:
                n = len(T["a"]); s = self.cs[e]
                # dizinin önyükleme gözlemi (o_{s+L}) bir sonraki adımda gelir
                if n - s >= self.L:
                    end = s + self.L
                    nxt = T["o"][end] if end < n else next_obs[e]
                    replay.add(np.stack(T["o"][s:end]), T["a"][s:end], T["r"][s:end], T["d"][s:end],
                               T["h"][s], T["c"][s], nxt)
                    self.cs[e] = s + self.stride
                    # artık gerekmeyen baştaki adımları at
                    cut = self.cs[e]
                    if cut > 0:
                        for key in T:
                            del T[key][:cut]
                        self.cs[e] = 0


def td_loss(online, target, batch, gamma, burn):
    o, a, r, d, m, h0, c0 = batch
    with torch.no_grad():
        if burn > 0:
            _, hc_on = online(o[:, :burn], (h0, c0))
            _, hc_tg = target(o[:, :burn], (h0, c0))
        else:
            hc_on = hc_tg = (h0, c0)
        q_t, _ = target(o[:, burn:], hc_tg)
    q, _ = online(o[:, burn:], hc_on)                       # (B, L+1-burn, A)
    a_, r_, d_, m_ = a[:, burn:], r[:, burn:], d[:, burn:], m[:, burn:]
    q_sa = q[:, :-1].gather(-1, a_[..., None])[..., 0]
    with torch.no_grad():
        a_star = q[:, 1:].argmax(-1, keepdim=True)        # Double DQN
        q_next = q_t[:, 1:].gather(-1, a_star)[..., 0]
        y = r_ + gamma * (1 - d_) * q_next
    err = nn.functional.smooth_l1_loss(q_sa, y, reduction="none")
    return (err * m_).sum() / m_.sum().clamp(min=1), q_sa.detach()
