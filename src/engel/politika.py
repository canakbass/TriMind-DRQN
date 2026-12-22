"""Torch'suz politika katmanı: simülasyon değerlendirmesi, video ve gerçek robot aynı kodu kullanır.

- NumpyDRQN       : PyTorch DRQN ağırlıklarıyla (npz) birebir aynı ileri geçiş (kodlayıcı -> LSTM -> Q başı)
- combine         : rapordaki üç birleştirme yöntemi (+ "_norm" varyantları) ve ek karşılaştırmalar:
                    dinamik_suzgec (kapı son 3 okumanın en küçüğüne bakar), kapi_ikili (yalnız agresif + konservatif)
- EnsemblePolicy  : adım adım çalışan topluluk; robotta her sensör paketinde bir kez çağrılır
- normalize_raw   : fiziksel birimlerdeki sensör okumasını simülasyondaki gözlem ölçeğine çevirir
"""
import json
import numpy as np

# Gözlem ölçekleri: simülasyon (sim.py) ve gerçek robot aynı sabitleri buradan alır
G = 9.81
US_MAX = 2.0        # m; HC-SR04 yankı gelmezse bu değer
US_MIN = 0.02
W_TURN = 1.8        # rad/s; jiroskop bu değere bölünür
ACT_NAMES = ["ileri", "sol", "sag"]

CRIT_DIST = 0.5     # raporda "engele <50 cm" kritik durum
RULE_THRESH = 0.2   # kural ajanı: en yakın okuma bu eşiğin altındaysa açık tarafa dön
DYN_FAR, DYN_NEAR = 0.5, 0.15   # dinamik güvenlik: bu aralıkta konservatif ağırlığı 0 -> 2/3
SUZGEC = 3                      # dinamik_suzgec: tek yankı kaybı kapıyı agresife çevirmesin diye


def normalize_raw(us_l, us_r, ax, ay, az, gx, gy, gz):
    """Fiziksel birimler -> 8 boyutlu gözlem.

    Girdi sağ-el kuralına uyan gövde ekseninde olmalı: x ileri, y sol, z yukarı (m, m/s^2, rad/s).
    İvmeölçer dururken az=+g; burun yukarı eğimde ax>0; sola dönüşte gz>0.
    Simülasyonda gy = d(eğim)/dt ve eğim burun yukarıyken pozitif; sağ-el kuralında ise burun kalkarken gy<0.
    Bu yüzden gy'nin işareti burada çevrilir (gerçek robot ile simülasyon aynı anlama gelsin diye).
    """
    us = np.clip(np.array([us_l, us_r], dtype=np.float64), US_MIN, US_MAX)
    o = np.empty(8, dtype=np.float32)
    o[0:2] = us / US_MAX
    o[2:5] = np.array([ax, ay, az]) / G
    o[5:8] = np.array([gx, -gy, gz]) / W_TURN
    return o


def obs_to_raw(o):
    """normalize_raw'ın tersi (sanal robot için): gözlem -> (us_l, us_r, ivme[3], jiro[3]) sağ-el gövde ekseninde."""
    o = np.asarray(o, dtype=np.float64)
    acc = o[2:5] * G
    gyr = o[5:8] * W_TURN * np.array([1.0, -1.0, 1.0])
    return o[0] * US_MAX, o[1] * US_MAX, acc, gyr


def rule_policy(obs, us_max=US_MAX):
    L, R = obs[:, 0] * us_max, obs[:, 1] * us_max
    a = np.zeros(len(obs), int); near = np.minimum(L, R) < RULE_THRESH
    a[near & (L > R)] = 1; a[near & (L <= R)] = 2
    return a


def norm_q(q):                           # q: (M, B, A)
    return (q - q.mean(-1, keepdims=True)) / (q.std(-1, keepdims=True) + 1e-6)


def dynamic_weights(us_min, names):
    s = np.clip((DYN_FAR - us_min) / (DYN_FAR - DYN_NEAR), 0, 1)       # 0: açık alan, 1: engel çok yakın
    w = np.zeros((len(names), len(us_min)))
    for i, n in enumerate(names):
        w[i] = {"agresif": (2 / 3) * (1 - s), "konservatif": (2 / 3) * s}.get(n, 1 / 3)
    return w / w.sum(0, keepdims=True)


def combine(method, q, us_min, names, return_q=False):
    """q: (M, B, A); us_min: (B,) metre. Döner: (B,) eylem (return_q ise birleşik Q da)."""
    if method.endswith("_norm"):
        q = norm_q(q); method = method[:-5]
    M = q.shape[0]
    if method == "ortalama":
        Q = q.mean(0)
    elif method == "en_yakin_ikili":
        d = np.stack([np.linalg.norm(q[i] - q[j], axis=-1) for i in range(M) for j in range(i + 1, M)])  # (P,B)
        pairs = [(i, j) for i in range(M) for j in range(i + 1, M)]
        k = d.argmin(0)
        Q = np.stack([(q[pairs[kk][0], b] + q[pairs[kk][1], b]) / 2 for b, kk in enumerate(k)])
    elif method == "dinamik":
        w = dynamic_weights(us_min, names)
        Q = (w[..., None] * q).sum(0)
    elif method == "kapi_ikili":
        k = [names.index("agresif"), names.index("konservatif")]
        w = dynamic_weights(us_min, ["agresif", "konservatif"])
        Q = (w[..., None] * q[k]).sum(0)
    else:
        raise ValueError(method)
    return (Q.argmax(-1), Q) if return_q else Q.argmax(-1)


def _sig(x):
    return 1.0 / (1.0 + np.exp(-x))


class NumpyDRQN:
    """PyTorch DRQN'in (drqn.DRQN) NumPy karşılığı. LSTM kapı sırası PyTorch'taki gibi: i, f, g, o."""

    def __init__(self, w):
        f = lambda k: np.asarray(w[k], dtype=np.float64)
        self.W_enc, self.b_enc = f("enc.0.weight"), f("enc.0.bias")
        self.W_ih, self.W_hh = f("lstm.weight_ih_l0"), f("lstm.weight_hh_l0")
        self.b = f("lstm.bias_ih_l0") + f("lstm.bias_hh_l0")
        self.W_h1, self.b_h1 = f("head.0.weight"), f("head.0.bias")
        self.W_h2, self.b_h2 = f("head.2.weight"), f("head.2.bias")
        self.hid = self.W_hh.shape[1]

    @classmethod
    def load(cls, path):
        return cls(dict(np.load(path)))

    def zero_state(self, B=1):
        return (np.zeros((B, self.hid)), np.zeros((B, self.hid)))

    def step(self, obs, state):
        """obs: (B, 8). Döner: Q (B, 3), yeni durum."""
        h, c = state
        z = np.maximum(np.asarray(obs, np.float64) @ self.W_enc.T + self.b_enc, 0)
        g = z @ self.W_ih.T + h @ self.W_hh.T + self.b
        i, f, gg, o = np.split(g, 4, axis=1)
        c = _sig(f) * c + _sig(i) * np.tanh(gg)
        h = _sig(o) * np.tanh(c)
        y = np.maximum(h @ self.W_h1.T + self.b_h1, 0)
        return y @ self.W_h2.T + self.b_h2, (h, c)


class EnsemblePolicy:
    """Adım adım topluluk politikası. method: 'dinamik' (varsayılan, rapordaki dinamik güvenlik), 'ortalama', ...
    ya da tek bir model adı ('konservatif' gibi)."""

    def __init__(self, models, names, method="dinamik"):
        self.models, self.names, self.method = models, list(names), method
        self.reset(1)

    @classmethod
    def from_dir(cls, d, method="dinamik", names=("agresif", "dengeli", "konservatif")):
        return cls([NumpyDRQN.load(f"{d}/{n}.npz") for n in names], names, method)

    def reset(self, B=1):
        self.states = [m.zero_state(B) for m in self.models]
        self.us_son = np.full((B, SUZGEC), US_MAX)          # son okumaların en küçükleri

    def act(self, obs, done_mask=None):
        """obs: (B, 8). done_mask: (B,) True olan ortamların LSTM durumu sıfırlanır (adımdan sonra çağır)."""
        qs = []
        for k, m in enumerate(self.models):
            q, self.states[k] = m.step(obs, self.states[k])
            qs.append(q)
        q = np.stack(qs)                                    # (M, B, A)
        us_min = np.asarray(obs)[:, :2].min(1) * US_MAX
        self.us_son = np.concatenate([self.us_son[:, 1:], us_min[:, None]], 1)
        method = self.method
        if method == "dinamik_suzgec":
            method, us_min = "dinamik", self.us_son.min(1)
        if self.method in self.names:
            Q = q[self.names.index(self.method)]; a = Q.argmax(-1)
        else:
            a, Q = combine(method, q, us_min, self.names, return_q=True)
        info = dict(q=q, Q=Q, us_min=us_min,
                    w=dynamic_weights(us_min, self.names) if self.method.startswith("dinamik") else None,
                    sigma_q=norm_q(q).std(0).mean(-1))
        return a, info

    def mask_done(self, done):
        if np.any(done):
            m = (~np.asarray(done, bool)).astype(np.float64)[:, None]
            self.states = [(h * m, c * m) for (h, c) in self.states]
            self.us_son[np.asarray(done, bool)] = US_MAX

    def tut(self, idx):
        """Yalnız bu ortamlarla devam et (biten bölümler atılır)."""
        self.states = [(h[idx], c[idx]) for (h, c) in self.states]; self.us_son = self.us_son[idx]

