"""DRQN: kodlayıcı -> LSTM -> Q başı; dizi tekrar belleği (saklanan gizli durum + ısınma).

Isınma (burn-in) yalnız bölüm ortasından başlayan dizilerde kayıptan düşülür: orada saklanan LSTM durumu eskimiş olabilir.
Bölüm başından başlayan dizide durum zaten kesin sıfırdır; ilk adımlar da kayba girer (yoksa hiç öğrenilmezler)."""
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
        self.bas = np.zeros(cap, np.float32)      # 1: dizi bölümün ilk adımından başlıyor
        self.i = 0; self.size = 0
        self.rng = np.random.default_rng(seed)

    def add(self, obs, act, rew, done, h0, c0, next_obs, drop_last=False, bas=False):
        n = len(act); j = self.i
        self.obs[j] = 0; self.act[j] = 0; self.rew[j] = 0; self.done[j] = 0; self.mask[j] = 0
        self.obs[j, :n] = obs
        self.obs[j, n] = next_obs if next_obs is not None else 0
        self.act[j, :n] = act; self.rew[j, :n] = rew; self.done[j, :n] = done; self.mask[j, :n] = 1
        if drop_last:
            self.mask[j, n - 1] = 0
        self.h0[j] = h0; self.c0[j] = c0; self.bas[j] = float(bas)
        self.i = (j + 1) % self.cap; self.size = min(self.size + 1, self.cap)

    def sample(self, B):
        k = self.rng.integers(0, self.size, B)
        t = torch.from_numpy
        return (t(self.obs[k]), t(self.act[k]), t(self.rew[k]), t(self.done[k]), t(self.mask[k]),
                t(self.h0[k])[None], t(self.c0[k])[None], t(self.bas[k]))


class EpisodeChunker:
    """Her ortamın akışını L uzunluklu, `stride` kaydırmalı dizilere böler."""

    def __init__(self, n_envs, L, stride, hid):
        self.n, self.L, self.stride = n_envs, L, stride
        self.tr = [dict(o=[], a=[], r=[], d=[], h=[], c=[]) for _ in range(n_envs)]
        self.cs = [0] * n_envs
        self.bas = [True] * n_envs                # sıradaki dizi bölüm başından mı başlıyor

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
                               T["h"][s], T["c"][s], nxt, drop_last=mask_last, bas=self.bas[e])
                    self.bas[e] = False
                    if end == n:
                        break
                    s += self.stride
                self.tr[e] = dict(o=[], a=[], r=[], d=[], h=[], c=[]); self.cs[e] = 0; self.bas[e] = True
            else:
                n = len(T["a"]); s = self.cs[e]
                # dizinin önyükleme gözlemi (o_{s+L}) bir sonraki adımda gelir
                if n - s >= self.L:
                    end = s + self.L
                    nxt = T["o"][end] if end < n else next_obs[e]
                    replay.add(np.stack(T["o"][s:end]), T["a"][s:end], T["r"][s:end], T["d"][s:end],
                               T["h"][s], T["c"][s], nxt, bas=self.bas[e])
                    self.bas[e] = False
                    self.cs[e] = s + self.stride
                    # artık gerekmeyen baştaki adımları at
                    cut = self.cs[e]
                    if cut > 0:
                        for key in T:
                            del T[key][:cut]
                        self.cs[e] = 0


def _ileri(net, o, h0, c0, bas, burn):
    """Bütün dizinin Q'su. Bölüm ortasından başlayan dizilerde gradyan ısınma adımlarına geri akmaz."""
    if burn <= 0:
        return net(o, (h0, c0))[0]
    q1, (h, c) = net(o[:, :burn], (h0, c0))
    b = bas[None, :, None]
    q2, _ = net(o[:, burn:], (b * h + (1 - b) * h.detach(), b * c + (1 - b) * c.detach()))
    return torch.cat([q1, q2], 1)


def td_loss(online, target, batch, gamma, burn):
    o, a, r, d, m, h0, c0, bas = batch
    q = _ileri(online, o, h0, c0, bas, burn)                 # (B, L+1, A)
    m = m.clone()
    m[:, :burn] *= bas[:, None]
    q_sa = q[:, :-1].gather(-1, a[..., None])[..., 0]
    with torch.no_grad():
        q_t = _ileri(target, o, h0, c0, bas, burn)
        a_star = q[:, 1:].argmax(-1, keepdim=True)          # Double DQN
        y = r + gamma * (1 - d) * q_t[:, 1:].gather(-1, a_star)[..., 0]
    err = nn.functional.smooth_l1_loss(q_sa, y, reduction="none")
    n = m.sum().clamp(min=1)
    return (err * m).sum() / n, ((q_sa.detach() * m).sum() / n)
