"""Tek simülatör: iki ultrasonik + 6 eksen IMU'lu küçük araç, 2.5B parkur. İki hazır ortam:

  "pist"    : U dönüşlü 3-4 şerit; rapordaki altı öğe her pistte bir kez, rastgele sırayla (1 cm basamak, yan eğim,
              hızlanma düzlüğü, koni slalomu, engebe, rampa); boş yuvalarda kutu engeller
  "koridor" : 3 m tek şerit, yalnız kutu engeller (aynı fizik ve sensör kodu)

Gözlem (8): [us_sol, us_sag, ax, ay, az, gx, gy, gz] (ölçekli).   Eylem (3): 0 ileri, 1 sol, 2 sağ.
Araç ölçüleri AracConfig'te; gerçek araca göre değiştirilir.

Rastgelelik iki kipte çalışır:
  - eğitim: ortak üreteç, biten ortam kendiliğinden yeniden başlar
  - test (episode_seeds verilirse): her bölümün pisti, araç parametreleri ve bütün adım gürültüsü kendi tohumundan önceden
    üretilir. Böylece karşılaştırılan bütün politikalar birebir aynı pistte ve aynı gürültüyle sınanır; ortam yeniden başlamaz.
"""
from dataclasses import dataclass, field, asdict, replace
import numpy as np

from .politika import G, US_MAX, W_TURN      # gözlem ölçekleri robotla ortak

OBS_DIM = 8
N_ACT = 3
FAR = 1e6
S_MAX, C_MAX, P_MAX, Z_MAX = 96, 16, 64, 12
Z_YOK, Z_ENGEBE, Z_YAN, Z_RCIK, Z_RIN, Z_DIK, Z_HIZ, Z_KONI, Z_KUTU = range(9)
ZONE_NAMES = ["yok", "engebe", "yan_egim", "rampa_cikis", "rampa_inis", "dik_engel", "hizlanma", "koniler", "kutular"]
OGELER = ("dik_engel", "yan_egim", "hizlanma", "koniler", "engebe", "rampa")      # rapordaki altı öğe


# ====================================================================== araç
@dataclass
class AracConfig:
    """Gerçek aracın ölçüleri (metre). Konumlar dönme merkezine göre: x ileri, y sol."""
    ad: str = "yuvarlak11"
    sekil: str = "daire"            # "daire" (yaricap) ya da "dikdortgen" (boy, en)
    yaricap: float = 0.055
    boy: float = 0.11
    en: float = 0.11
    merkez_x: float = 0.0           # gövde merkezi, dönme merkezinin ne kadar önünde
    sensor_x: float = 0.039         # HC-SR04 yüzünün konumu (sol sensör; sağdaki simetrik)
    sensor_y: float = 0.022         # iki kart yan yana (Λ), bkz. montaj/sensor_sablonu_A4.pdf
    sensor_aci_derece: float = 15.0
    sensor_h: float = 0.04          # yerden yükseklik
    v_ileri: float = 0.20
    v_donus: float = 0.077          # iç teker durur: v = w * iz / 2 (iz ~8,5 cm)
    w_donus: float = 1.8


ARACLAR = {
    "yuvarlak11": AracConfig(),
    # 3D baskı dört teker; ölçüler montaj/govde/govde.py çıktısından (iz 79 mm: v = w * iz / 2)
    "dortteker11": AracConfig(ad="dortteker11", sekil="dikdortgen", boy=0.106, en=0.098, merkez_x=0.0027, sensor_x=0.050, sensor_y=0.0258,
                              sensor_h=0.054, v_donus=0.071),
    # sipariş edilirse ölçülüp güncellenecek; palet dönüşünde iç palet durur: v = w * iz/2
    "paletli16": AracConfig(ad="paletli16", sekil="dikdortgen", boy=0.16, en=0.15, sensor_x=0.075, sensor_y=0.025,
                            sensor_h=0.06, v_donus=0.10),
}


# ====================================================================== ortam
@dataclass
class SimConfig:
    arac: AracConfig = field(default_factory=AracConfig)
    dt: float = 0.1                 # 10 Hz kontrol
    max_steps: int = 400
    start_mode: str = "random"      # "random": eğitim (pistte rastgele nokta); "start": test (pistin başından)
    start_frac_max: float = 0.85
    imu_kapali: bool = False        # True: IMU kanalları hareketsiz-düz değerinde (IMU'suz karşılaştırma)
    # --- parkur
    ogeler: tuple = OGELER
    n_lanes_min: int = 3
    n_lanes_max: int = 4
    lane_len_min: float = 2.4
    lane_len_max: float = 2.8
    lane_w_min: float = 0.5
    lane_w_max: float = 0.7
    slots_per_lane: int = 2
    boxes_min: int = 1              # kutu yuvası başına
    boxes_max: int = 2
    box_min: float = 0.06
    box_max: float = 0.12
    min_gap: float = 0.20           # kutunun yanında en az bu kadar geçit
    n_arc: int = 8
    ramp_deg_min: float = 10.0
    ramp_deg_max: float = 20.0
    ramp_len: float = 0.3
    ramp_top: float = 0.1
    side_deg_min: float = 8.0
    side_deg_max: float = 15.0
    side_len: float = 0.6
    rough_len: float = 0.6
    step_h: float = 0.01            # 10 cm basamağın 1/10'u; 2 cm genişliğinde çıta
    step_max_head_deg: float = 35.0
    cone_r: float = 0.035           # ~7 cm çaplı karton bardak
    cone_spacing: float = 0.45
    cone_offset: float = 0.1        # orta çizgiden yanal kayma (şerit genişliğinin oranı)
    # --- arazi etkileri
    slope_speed_k: float = 1.2      # 20° yokuşta hız ~%60
    slope_drift: float = 0.15
    rough_speed: float = 0.7
    rough_acc: float = 2.0
    rough_gyro: float = 0.8
    rough_head: float = 0.15
    # --- ultrasonik
    n_rays: int = 5
    us_min: float = 0.02
    us_max: float = US_MAX
    cone_half_deg: float = 10.0     # rastgeleleştirme kapalıyken
    cone_half_min: float = 7.5      # HC-SR04 koni genişliği belirsiz
    cone_half_max: float = 15.0
    us_noise_abs: float = 0.005
    us_noise_rel: float = 0.01
    us_dropout: float = 0.05        # yankı gelmezse azami mesafe
    us_miss_incidence_deg: float = 65.0
    us_miss_prob: float = 0.7       # yatık yüzeyden yankı dönmez
    ground_echo_max: float = 0.4    # bölüm başına U(0, bu): alt koni kenarı zemine/rampaya değince yankı olasılığı
    spurious_max: float = 0.02      # bölüm başına U(0, bu): rastgele kısa (yanlış) okuma olasılığı
    # --- alan rastgeleleştirme
    randomize: bool = True
    speed_scale_min: float = 0.8
    speed_scale_max: float = 1.2
    turn_scale_min: float = 0.8
    turn_scale_max: float = 1.2
    drift_std: float = 0.10
    act_noise: float = 0.05
    sensor_jitter_deg: float = 5.0
    sensor_jitter_pos: float = 0.005
    sensor_jitter_h: float = 0.01
    latency_prob: float = 0.5       # bölümlerin yarısında gözlem 1 adım gecikmeli
    acc_noise: float = 0.05         # çip gürültüsü
    gyro_noise: float = 0.02
    vib_acc_max: float = 0.6        # bölüm başına U(0, bu): hareket hâlinde palet/motor titreşimi (m/s^2)
    vib_gyro_max: float = 0.10
    acc_bias: float = 0.05          # kalibrasyondan sonra kalan sapma
    gyro_bias: float = 0.02


def ortam_config(kind, arac=None, test=False, randomize=True, **ek):
    """Hazır ortamlar. arac: AracConfig ya da ARACLAR anahtarı."""
    arac = ARACLAR[arac] if isinstance(arac, str) else (arac or AracConfig())
    if kind == "pist":
        c = SimConfig()
    elif kind == "koridor":
        c = SimConfig(ogeler=(), n_lanes_min=1, n_lanes_max=1, lane_len_min=3.0, lane_len_max=3.0,
                      lane_w_min=0.5, lane_w_max=0.8, slots_per_lane=3)
    else:
        raise ValueError(kind)
    en = 2 * arac.yaricap if arac.sekil == "daire" else arac.en
    k = max(1.0, en / 0.11)         # araç büyürse parkurun yatay ölçüleri aynı oranda büyür (basamak, eğim, rampa aynı)
    c = replace(c, arac=arac, randomize=randomize, start_mode="start" if test else "random",
                max_steps=int(1500 * k) if test else int(400 * k),
                lane_w_min=c.lane_w_min * k, lane_w_max=c.lane_w_max * k, lane_len_min=c.lane_len_min * k,
                lane_len_max=c.lane_len_max * k, min_gap=c.min_gap * k, cone_spacing=c.cone_spacing * k,
                box_min=c.box_min * k, box_max=c.box_max * k, side_len=c.side_len * k, rough_len=c.rough_len * k)
    return replace(c, **ek)


# ====================================================================== ödül
@dataclass
class RewardConfig:
    w_prog: float = 1.0     # pist boyunca ilerleme
    w_col: float = 10.0     # çarpışma cezası
    w_prox: float = 0.3     # engele yaklaşma cezası
    w_goal: float = 10.0
    step_cost: float = 0.01
    d_safe: float = 0.15


PROFILES = {
    "agresif": RewardConfig(w_prog=1.5, w_col=5.0, w_prox=0.0, step_cost=0.02),
    "dengeli": RewardConfig(),
    "konservatif": RewardConfig(w_prog=0.7, w_col=20.0, w_prox=1.0),
}


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


# adım başına gürültü sayıları (test tablolarının genişliği)
N_NORMAL = 2 + 1 + 2 + 6 + 5            # eylem 2, engebede yön 1, ultrasonik 2, IMU 6, engebe IMU 5


def _n_uniform(c):
    return 2 * c.n_rays + 2 + 2 + 2 + 2  # ıskalama 2R, zemin yankısı 2, düşme 2, yanlış okuma 2, sarsıntı 2


class ParkurEnv:
    def __init__(self, n, cfg=None, rcfg=None, seed=0, episode_seeds=None):
        self.c = cfg or ortam_config("pist")
        self.r = rcfg or RewardConfig()
        self.episode_seeds = None if episode_seeds is None else list(episode_seeds)
        self.n = n if self.episode_seeds is None else len(self.episode_seeds)
        n = self.n
        self.rng = np.random.default_rng(seed)
        c = self.c; A = c.arac
        self.seg = np.full((n, S_MAX, 4), FAR)
        self.circ = np.zeros((n, C_MAX, 3)); self.circ[..., :2] = FAR
        self.cl_a = np.full((n, P_MAX, 2), FAR); self.cl_b = np.full((n, P_MAX, 2), FAR)
        self.cl_s = np.full((n, P_MAX), FAR); self.cl_len = np.ones((n, P_MAX))
        self.zones = np.zeros((n, Z_MAX, 4)); self.zones[..., 1:3] = -1
        self.ramp = np.zeros((n, 4)); self.ramp[:, 0] = FAR          # başlangıç s, uzunluk, tepe, tan(eğim)
        self.step_s = np.full(n, FAR)
        self.s_total = np.ones(n)
        self.draw = [None] * n
        for k in ("x", "y", "th", "s", "tan", "v_prev", "pitch", "roll", "drift", "p_ground", "p_spur", "vib_a", "vib_g"):
            setattr(self, k, np.zeros(n))
        self.spd = np.ones(n); self.trn = np.ones(n)
        self.t = np.zeros(n, dtype=np.int64)
        self.sens_ang = np.zeros((n, 2)); self.sens_xy = np.zeros((n, 2, 2)); self.sens_h = np.full(n, A.sensor_h)
        self.cone = np.zeros((n, c.n_rays)); self.cone_half = np.zeros(n)
        self.acc_b = np.zeros((n, 3)); self.gyro_b = np.zeros((n, 3))
        self.latency = np.zeros(n, dtype=bool)
        self.last_obs = np.zeros((n, OBS_DIM), dtype=np.float32); self.last_us = np.zeros((n, 2))
        self.zone_now = np.zeros(n, dtype=np.int64)
        self._unit = np.linspace(-1, 1, c.n_rays)
        self._cos_miss = np.cos(np.deg2rad(c.us_miss_incidence_deg))
        self._acts = np.array([[A.v_ileri, 0.0], [A.v_donus, A.w_donus], [A.v_donus, -A.w_donus]])
        self._half = (A.yaricap if A.sekil == "daire" else A.boy / 2) + abs(A.merkez_x)   # kabaca öne/arkaya uzanım
        self.goal_margin = max(0.15, self._half + 0.08)
        self._tn = self._tu = None
        if self.episode_seeds is not None:
            T = c.max_steps + 1
            self._tn = np.empty((T, n, N_NORMAL), dtype=np.float32)
            self._tu = np.empty((T, n, _n_uniform(c)), dtype=np.float32)

    # ------------------------------------------------------------------ rastgelelik
    def _noise(self):
        """Bu adımın normal ve düzgün sayıları: (n, N_NORMAL), (n, n_uniform)."""
        if self._tn is not None:
            i = np.minimum(self.t, self._tn.shape[0] - 1)
            r = np.arange(self.n)
            return self._tn[i, r], self._tu[i, r]
        return self.rng.standard_normal((self.n, N_NORMAL)), self.rng.random((self.n, _n_uniform(self.c)))

    # ------------------------------------------------------------------ pist üretimi
    def _build(self, i, rng):
        c = self.c
        n = int(rng.integers(c.n_lanes_min, c.n_lanes_max + 1))
        Lx = rng.uniform(c.lane_len_min, c.lane_len_max)
        W = rng.uniform(c.lane_w_min, c.lane_w_max)
        b = np.arange(n + 1) * W
        yc = (b[:-1] + b[1:]) / 2
        segs = [(0, b[0], Lx, b[0]), (0, b[n], Lx, b[n])] + [(0, b[k], Lx, b[k]) for k in range(1, n)]
        covered = {True: set(), False: set()}
        arc = lambda right: (np.linspace(-np.pi / 2, np.pi / 2, c.n_arc + 1) if right
                             else np.linspace(-np.pi / 2, -1.5 * np.pi, c.n_arc + 1))
        for p in range(n - 1):
            right = p % 2 == 0
            cx, cy = (Lx if right else 0.0), b[p + 1]
            angs = arc(right)
            pts = np.stack([cx + W * np.cos(angs), cy + W * np.sin(angs)], 1)
            segs += [(*u, *v) for u, v in zip(pts[:-1], pts[1:])]
            covered[right] |= {p, p + 1}
        for right in (True, False):
            xe = Lx if right else 0.0
            segs += [(xe, b[l], xe, b[l + 1]) for l in range(n) if l not in covered[right]]

        # orta çizgi
        pts, lane_s = [(0.0, yc[0])], []
        for l in range(n):
            xe = Lx if l % 2 == 0 else 0.0
            pts.append((xe, yc[l]))
            if l < n - 1:
                right = l % 2 == 0
                cx, cy = (Lx if right else 0.0), b[l + 1]
                pts += [(cx + W / 2 * np.cos(a), cy + W / 2 * np.sin(a)) for a in arc(right)[1:-1]]
                pts.append((xe, yc[l + 1]))
        P = np.array(pts)
        L = np.linalg.norm(P[1:] - P[:-1], axis=1)
        S0 = np.concatenate([[0], np.cumsum(L)[:-1]])
        k = 0
        for l in range(n):
            while not (abs(P[k, 1] - yc[l]) < 1e-9 and abs(P[k + 1, 1] - yc[l]) < 1e-9 and L[k] > Lx * 0.9):
                k += 1
            lane_s.append((S0[k], S0[k] + L[k], 1.0 if l % 2 == 0 else -1.0, P[k, 0], yc[l]))
            k += 1

        # öğeleri yuvalara yerleştir
        slots = []
        for (s0, s1, d, x0, y0) in lane_s:
            a, e = s0 + 0.35, s1 - 0.35
            w = (e - a - 0.2 * (c.slots_per_lane - 1)) / c.slots_per_lane
            slots += [(a + j * (w + 0.2), a + j * (w + 0.2) + w, d, x0, y0, s0) for j in range(c.slots_per_lane)]
        feats = list(c.ogeler) + ["kutular"] * (len(slots) - len(c.ogeler))
        rng.shuffle(feats)
        zones, circles, draw = [], [], dict(zones=[], W=W, n=n, Lx=Lx)
        ramp = (FAR, 0, 0, 0); step_s = FAR
        xs = lambda s, d, x0, s0: x0 + d * (s - s0)
        for f, (a, e, d, x0, y0, s0) in zip(feats, slots):
            n0 = len(zones)
            if f == "koniler":
                kk = max(2, int((e - a) / c.cone_spacing))
                sign = rng.choice([-1, 1])
                for j in range(kk):
                    sj = a + (j + 0.5) * (e - a) / kk
                    circles.append((xs(sj, d, x0, s0), y0 + sign * (-1) ** j * c.cone_offset * W, c.cone_r))
                zones.append((Z_KONI, a - 0.08, e, 0))   # burnu değen çarpışma da bu öğeye yazılsın
            elif f == "kutular":
                for sj in np.sort(rng.uniform(a, e - c.box_max, rng.integers(c.boxes_min, c.boxes_max + 1))):
                    sx, sy = rng.uniform(c.box_min, c.box_max, 2)
                    for _ in range(10):
                        yo = rng.uniform(-W / 2 + sy / 2, W / 2 - sy / 2)
                        if max(yo - sy / 2 + W / 2, W / 2 - yo - sy / 2) >= c.min_gap:
                            break
                    else:
                        yo = (W / 2 - sy / 2) * rng.choice([-1, 1])
                    xa, xb = sorted([xs(sj, d, x0, s0), xs(sj + sx, d, x0, s0)])
                    ya, yb = y0 + yo - sy / 2, y0 + yo + sy / 2
                    segs += [(xa, ya, xb, ya), (xb, ya, xb, yb), (xb, yb, xa, yb), (xa, yb, xa, ya)]
                zones.append((Z_KUTU, a - 0.08, e, 0))
            elif f == "engebe":
                zones.append((Z_ENGEBE, a, min(e, a + c.rough_len), 0))
            elif f == "yan_egim":
                zones.append((Z_YAN, a, min(e, a + c.side_len),
                              rng.uniform(c.side_deg_min, c.side_deg_max) * rng.choice([-1, 1])))
            elif f == "rampa":
                deg = rng.uniform(c.ramp_deg_min, c.ramp_deg_max)
                zones.append((Z_RCIK, a, a + c.ramp_len, deg))
                zones.append((Z_RIN, a + c.ramp_len + c.ramp_top, a + 2 * c.ramp_len + c.ramp_top, deg))
                ramp = (a, c.ramp_len, c.ramp_top, np.tan(np.deg2rad(deg)))
            elif f == "dik_engel":
                m = (a + e) / 2
                zones.append((Z_DIK, m, m + 0.02, 0)); step_s = m
            elif f == "hizlanma":
                zones.append((Z_HIZ, a, e, 0))
            else:
                raise ValueError(f)
            for z in zones[n0:]:
                xa, xb = sorted([xs(z[1], d, x0, s0), xs(z[2], d, x0, s0)])
                draw["zones"].append((ZONE_NAMES[int(z[0])], xa, y0 - W / 2, xb - xa, W, z[3]))

        assert len(segs) <= S_MAX and len(circles) <= C_MAX and len(P) - 1 <= P_MAX and len(zones) <= Z_MAX
        self.seg[i] = FAR; self.seg[i, :len(segs)] = segs
        self.circ[i] = 0; self.circ[i, :, :2] = FAR
        if circles:
            self.circ[i, :len(circles)] = circles
        m = len(P) - 1
        self.cl_a[i] = FAR; self.cl_b[i] = FAR; self.cl_s[i] = FAR; self.cl_len[i] = 1
        self.cl_a[i, :m] = P[:-1]; self.cl_b[i, :m] = P[1:]; self.cl_s[i, :m] = S0; self.cl_len[i, :m] = L
        self.zones[i] = 0; self.zones[i, :, 1:3] = -1
        if zones:
            self.zones[i, :len(zones)] = zones
        self.ramp[i] = ramp; self.step_s[i] = step_s
        self.s_total[i] = S0[-1] + L[-1]
        draw["segs"] = np.array(segs); draw["circles"] = np.array(circles).reshape(-1, 3); draw["centerline"] = P
        self.draw[i] = draw

    def _point_at(self, i, s):
        k = int(np.searchsorted(self.cl_s[i], s, side="right") - 1)
        k = max(0, min(k, int((self.cl_s[i] < FAR).sum()) - 1))
        a, bb = self.cl_a[i, k], self.cl_b[i, k]
        u = (s - self.cl_s[i, k]) / self.cl_len[i, k]
        return a + u * (bb - a), np.arctan2(bb[1] - a[1], bb[0] - a[0])

    def _reset_idx(self, idx):
        c = self.c; A = c.arac
        s_min = self._half + 0.10
        for i in idx:
            rng = self.rng if self.episode_seeds is None else np.random.default_rng(self.episode_seeds[i])
            self._build(i, rng)
            for _ in range(50):
                s0 = s_min if c.start_mode == "start" else rng.uniform(s_min, c.start_frac_max * self.s_total[i])
                p, tang = self._point_at(i, s0)
                lat = rng.uniform(-0.08, 0.08)
                self.x[i] = p[0] - lat * np.sin(tang); self.y[i] = p[1] + lat * np.cos(tang)
                self.th[i] = tang + np.clip(rng.normal(0, 0.3), -0.7, 0.7)
                self.s[i] = s0; self.tan[i] = tang
                if self._min_dist(np.array([i]))[0] > 0.02:
                    break
            sa = np.deg2rad(A.sensor_aci_derece)
            nom = np.array([[A.sensor_x, A.sensor_y], [A.sensor_x, -A.sensor_y]])
            if c.randomize:
                self.spd[i] = rng.uniform(c.speed_scale_min, c.speed_scale_max)
                self.trn[i] = rng.uniform(c.turn_scale_min, c.turn_scale_max)
                self.drift[i] = rng.normal(0, c.drift_std)
                self.sens_ang[i] = np.array([sa, -sa]) + np.deg2rad(rng.uniform(-c.sensor_jitter_deg, c.sensor_jitter_deg, 2))
                self.sens_xy[i] = nom + rng.uniform(-c.sensor_jitter_pos, c.sensor_jitter_pos, (2, 2))
                self.sens_h[i] = max(0.015, A.sensor_h + rng.uniform(-c.sensor_jitter_h, c.sensor_jitter_h))
                self.cone_half[i] = np.deg2rad(rng.uniform(c.cone_half_min, c.cone_half_max))
                self.acc_b[i] = rng.normal(0, c.acc_bias, 3); self.gyro_b[i] = rng.normal(0, c.gyro_bias, 3)
                self.latency[i] = rng.random() < c.latency_prob
                self.p_ground[i] = rng.uniform(0, c.ground_echo_max); self.p_spur[i] = rng.uniform(0, c.spurious_max)
                self.vib_a[i] = rng.uniform(0, c.vib_acc_max); self.vib_g[i] = rng.uniform(0, c.vib_gyro_max)
            else:
                self.spd[i] = 1; self.trn[i] = 1; self.drift[i] = 0
                self.sens_ang[i] = [sa, -sa]; self.sens_xy[i] = nom; self.sens_h[i] = A.sensor_h
                self.cone_half[i] = np.deg2rad(c.cone_half_deg)
                self.acc_b[i] = 0; self.gyro_b[i] = 0; self.latency[i] = False
                self.p_ground[i] = 0; self.p_spur[i] = 0; self.vib_a[i] = 0; self.vib_g[i] = 0
            self.cone[i] = self.cone_half[i] * self._unit
            if self._tn is not None:
                self._tn[:, i] = rng.standard_normal(self._tn.shape[::2], dtype=np.float32)
                self._tu[:, i] = rng.random(self._tu.shape[::2], dtype=np.float32)
        self.v_prev[idx] = 0; self.t[idx] = 0; self.pitch[idx] = 0; self.roll[idx] = 0
        N, U = self._noise()
        us = self._ultrasonic(idx, N[idx, 3:5], U[idx])
        imu = np.zeros((len(idx), 6)); imu[:, 2] = G
        obs = self._pack(us, imu)
        self.last_obs[idx] = obs; self.last_us[idx] = us
        return obs

    def reset(self):
        return self._reset_idx(np.arange(self.n)).copy()

    # ------------------------------------------------------------------ gövde-engel mesafesi
    def _min_dist(self, idx=None):
        """Gövdenin en yakın engele uzaklığı (m); değiyorsa/iç içeyse <= 0."""
        idx = np.arange(self.n) if idx is None else idx
        A = self.c.arac
        co, si = np.cos(self.th[idx])[:, None], np.sin(self.th[idx])[:, None]
        cx = self.x[idx][:, None] + A.merkez_x * co; cy = self.y[idx][:, None] + A.merkez_x * si
        S = self.seg[idx]; C = self.circ[idx]
        ax, ay, bx, by = S[..., 0], S[..., 1], S[..., 2], S[..., 3]
        if A.sekil == "daire":
            ex, ey = bx - ax, by - ay
            u = np.clip(((cx - ax) * ex + (cy - ay) * ey) / (ex ** 2 + ey ** 2 + 1e-12), 0, 1)
            ds = np.hypot(ax + u * ex - cx, ay + u * ey - cy).min(-1)
            dc = (np.hypot(C[..., 0] - cx, C[..., 1] - cy) - C[..., 2]).min(-1)
            return np.minimum(ds, dc) - A.yaricap
        hl, hw = A.boy / 2, A.en / 2
        to_body = lambda px, py: ((px - cx) * co + (py - cy) * si, -(px - cx) * si + (py - cy) * co)
        x1, y1 = to_body(ax, ay); x2, y2 = to_body(bx, by)
        rect_d = lambda qx, qy: np.hypot(np.maximum(np.abs(qx) - hl, 0), np.maximum(np.abs(qy) - hw, 0))
        ex, ey = x2 - x1, y2 - y1
        L2 = ex ** 2 + ey ** 2 + 1e-12
        # kesişme (ayıran eksen testi): x ekseni, y ekseni, doğru parçasının normali
        ov = (np.minimum(x1, x2) <= hl) & (np.maximum(x1, x2) >= -hl) & (np.minimum(y1, y2) <= hw) & (np.maximum(y1, y2) >= -hw)
        cr = np.abs(x1 * ey - y1 * ex)                      # |orijinin doğruya uzaklığı| * |e|
        ov &= cr <= hl * np.abs(ey) + hw * np.abs(ex)
        d = np.minimum(rect_d(x1, y1), rect_d(x2, y2))
        for sx in (-1, 1):
            for sy in (-1, 1):
                px, py = sx * hl, sy * hw
                u = np.clip(((px - x1) * ex + (py - y1) * ey) / L2, 0, 1)
                d = np.minimum(d, np.hypot(x1 + u * ex - px, y1 + u * ey - py))
        ds = np.where(ov, 0.0, d).min(-1)
        qx, qy = to_body(C[..., 0], C[..., 1])
        dc = np.where(C[..., 2] > 0, rect_d(qx, qy) - C[..., 2], np.inf).min(-1)
        return np.minimum(ds, dc)

    # ------------------------------------------------------------------ ultrasonik
    def _ground_z(self, i, s):
        """Orta çizgi boyunca zemin yüksekliği z(s); i: (m,), s: (m, ...)."""
        ext = (slice(None),) + (None,) * (s.ndim - 1)
        a, L, top, tg = (self.ramp[i, k][ext] for k in range(4))
        up = np.clip(s - a, 0, L) * tg
        down = np.clip(s - (a + L + top), 0, L) * tg
        z = np.where((s >= a) & (s <= a + 2 * L + top), up - down, 0.0)
        st = self.step_s[i][ext]
        return np.where((s >= st) & (s <= st + 0.02), self.c.step_h, z)

    def _ground_echo(self, idx, rnd):
        """Koninin alt kenarı zemine ya da rampaya değiyorsa oradan dönen yankı; değmiyorsa/duyulmuyorsa inf."""
        rel = self.th[idx][:, None] + self.sens_ang[idx] - self.tan[idx][:, None]          # (m,2)
        ds = np.cos(rel)
        elev = self.pitch[idx][:, None] * np.cos(self.sens_ang[idx]) + self.roll[idx][:, None] * np.sin(self.sens_ang[idx]) \
            - self.cone_half[idx][:, None]
        t = np.arange(0.02, 0.82, 0.02)                                                   # (K,)
        s = self.s[idx][:, None, None] + ds[..., None] * t
        z = self._ground_z(idx, s)
        z_ray = self._ground_z(idx, self.s[idx][:, None])[..., None] + self.sens_h[idx][:, None, None] + np.tan(elev)[..., None] * t
        below = z_ray <= z
        hit = below.any(-1); k = below.argmax(-1)
        d = np.where(hit, t[k], np.inf)
        slope = np.where(k > 0, (np.take_along_axis(z, k[..., None], -1)[..., 0]
                                 - np.take_along_axis(z, np.maximum(k - 1, 0)[..., None], -1)[..., 0]) / 0.02, 0.0)
        graz = np.arctan(slope) - elev                                                   # yüzeye göre geliş açısı
        p = self.p_ground[idx][:, None] * np.clip(np.sin(np.maximum(graz, 0)) / np.sin(np.deg2rad(20)), 0, 1)
        return np.where(rnd < p, d, np.inf)

    def _ultrasonic(self, idx, nz, U):
        c = self.c; m = len(idx); R = c.n_rays
        x, y, th = self.x[idx], self.y[idx], self.th[idx]
        co, si = np.cos(th)[:, None], np.sin(th)[:, None]
        sx, sy = self.sens_xy[idx, :, 0], self.sens_xy[idx, :, 1]
        ox = x[:, None] + sx * co - sy * si; oy = y[:, None] + sx * si + sy * co
        ang = th[:, None, None] + self.sens_ang[idx][:, :, None] + self.cone[idx][:, None, :]     # (m,2,R)
        dx, dy = np.cos(ang)[..., None], np.sin(ang)[..., None]
        OX, OY = ox[:, :, None, None], oy[:, :, None, None]
        S = self.seg[idx][:, None, None]
        ex, ey = S[..., 2] - S[..., 0], S[..., 3] - S[..., 1]
        px, py = S[..., 0] - OX, S[..., 1] - OY
        den = dx * ey - dy * ex
        den = np.where(np.abs(den) < 1e-12, 1e-12, den)
        t = (px * ey - py * ex) / den; u = (px * dy - py * dx) / den
        t_seg = np.where((t > 0) & (u >= 0) & (u <= 1), t, np.inf)
        el = np.sqrt(ex ** 2 + ey ** 2) + 1e-12
        cos_seg = np.abs(dx * (-ey / el) + dy * (ex / el))
        C = self.circ[idx][:, None, None]
        ocx, ocy = OX - C[..., 0], OY - C[..., 1]
        bq = dx * ocx + dy * ocy
        disc = bq ** 2 - (ocx ** 2 + ocy ** 2 - C[..., 2] ** 2)
        tc = -bq - np.sqrt(np.maximum(disc, 0))
        t_c = np.where((disc >= 0) & (tc > 0) & (C[..., 2] > 0), tc, np.inf)
        hx, hy = OX + tc * dx - C[..., 0], OY + tc * dy - C[..., 1]
        cos_c = np.abs(dx * hx + dy * hy) / np.maximum(C[..., 2], 1e-9)
        T = np.concatenate([t_seg, t_c], -1)
        CS = np.concatenate([np.broadcast_to(cos_seg, t_seg.shape), cos_c], -1)
        k = T.argmin(-1)
        t_ray = np.take_along_axis(T, k[..., None], -1)[..., 0]
        if c.randomize:
            cos_inc = np.take_along_axis(CS, k[..., None], -1)[..., 0]
            miss = (cos_inc < self._cos_miss) & (U[:, :2 * R].reshape(m, 2, R) < c.us_miss_prob)
            t_ray = np.where(miss, np.inf, t_ray)
        d = np.minimum(t_ray.min(-1), c.us_max)
        if c.randomize:
            d = np.minimum(d, self._ground_echo(idx, U[:, 2 * R:2 * R + 2]))
            d = d + nz * (c.us_noise_abs + c.us_noise_rel * d)
            d = np.where(U[:, 2 * R + 2:2 * R + 4] < c.us_dropout, c.us_max, d)
            u_sp = U[:, 2 * R + 4:2 * R + 6]; ps = self.p_spur[idx][:, None]
            d = np.where(u_sp < ps, c.us_min + (u_sp / np.maximum(ps, 1e-9)) * (np.clip(d, c.us_min, None) - c.us_min), d)
        return np.clip(d, c.us_min, c.us_max)

    # ------------------------------------------------------------------ konum ve arazi
    def _project(self):
        px, py = self.x[:, None], self.y[:, None]
        a, b = self.cl_a, self.cl_b
        ex, ey = b[..., 0] - a[..., 0], b[..., 1] - a[..., 1]
        u = np.clip(((px - a[..., 0]) * ex + (py - a[..., 1]) * ey) / (ex ** 2 + ey ** 2 + 1e-12), 0, 1)
        d2 = (a[..., 0] + u * ex - px) ** 2 + (a[..., 1] + u * ey - py) ** 2
        sc = self.cl_s + u * self.cl_len
        d2 = np.where(np.abs(sc - self.s[:, None]) < 0.6, d2, np.inf)
        k = d2.argmin(1); r = np.arange(self.n)
        ok = np.isfinite(d2[r, k])
        self.s = np.where(ok, sc[r, k], self.s)
        self.tan = np.where(ok, np.arctan2(ey[r, k], ex[r, k]), self.tan)

    def _terrain(self):
        """Mevcut s ve yön için: bölge, gövde eğimi (burun yukarı +), yanal eğim (sol yukarı +), eğim, yokuş yönü."""
        Z = self.zones
        inz = (Z[..., 1] <= self.s[:, None]) & (self.s[:, None] <= Z[..., 2])
        typ = np.where(inz, Z[..., 0], 0).max(1).astype(np.int64)
        par = np.where(inz, Z[..., 3], 0).sum(1)
        alpha = np.where(np.isin(typ, [Z_RCIK, Z_RIN, Z_YAN]), np.deg2rad(np.abs(par)), 0.0)
        gang = np.where(typ == Z_RCIK, self.tan, np.where(typ == Z_RIN, self.tan + np.pi,
               np.where(typ == Z_YAN, self.tan + np.sign(par) * np.pi / 2, 0.0)))
        rel = gang - self.th
        return typ, alpha * np.cos(rel), alpha * np.sin(rel), alpha, gang

    def _pack(self, us, imu):
        o = np.empty((len(us), OBS_DIM), dtype=np.float32)
        o[:, 0:2] = us / US_MAX
        if self.c.imu_kapali:
            o[:, 2:8] = (0, 0, 1, 0, 0, 0)
        else:
            o[:, 2:5] = imu[:, 0:3] / G
            o[:, 5:8] = imu[:, 3:6] / W_TURN
        return o

    def tut(self, idx):
        """Test kipinde yalnız bu bölümlerle devam et (bitenler atılır, kalanların sonucu değişmez)."""
        assert self.episode_seeds is not None
        n = self.n
        for k, v in vars(self).items():
            if isinstance(v, np.ndarray) and k not in ("_acts", "_unit", "_tn", "_tu"):
                assert len(v) == n, k
                setattr(self, k, v[idx])
        self._tn, self._tu = self._tn[:, idx], self._tu[:, idx]
        self.draw = [self.draw[i] for i in idx]; self.episode_seeds = [self.episode_seeds[i] for i in idx]
        self.n = len(idx)

    # ------------------------------------------------------------------ adım
    def step(self, a):
        c, r, n = self.c, self.r, self.n
        a = np.asarray(a)
        self.t += 1
        N, U = self._noise()
        v_cmd, w_cmd = self._acts[a, 0], self._acts[a, 1]
        if c.randomize:
            v = v_cmd * self.spd * (1 + c.act_noise * N[:, 0])
            w = w_cmd * self.trn + self.drift + c.act_noise * N[:, 1]
        else:
            v, w = v_cmd.copy(), w_cmd.copy()
        typ, pitch, roll, alpha, gang = self._terrain()
        v = v * np.clip(1 - c.slope_speed_k * np.sin(pitch), 0.3, 1.5)
        rough = typ == Z_ENGEBE
        v = np.where(rough, v * c.rough_speed, v)
        w = np.where(rough, w + c.rough_head * N[:, 2], w)
        x0, y0, s0 = self.x.copy(), self.y.copy(), self.s.copy()
        self.th = self.th + w * c.dt
        self.x = self.x + (v * np.cos(self.th) - np.cos(gang) * c.slope_drift * np.sin(alpha)) * c.dt
        self.y = self.y + (v * np.sin(self.th) - np.sin(gang) * c.slope_drift * np.sin(alpha)) * c.dt
        self._project()

        # 1 cm basamak: düz ve ileri giderek geçilir, aksi halde takılır
        crossed = (s0 < self.step_s) & (self.s >= self.step_s)
        head_ok = np.abs(_wrap(self.th - self.tan)) < np.deg2rad(c.step_max_head_deg)
        blocked = crossed & ~((a == 0) & head_ok)
        self.x = np.where(blocked, x0, self.x); self.y = np.where(blocked, y0, self.y); self.s = np.where(blocked, s0, self.s)

        dmin = self._min_dist()
        col = dmin <= 0
        succ = (~col) & (self.s >= self.s_total - self.goal_margin)
        tout = (~col) & (~succ) & (self.t >= c.max_steps)
        done = col | succ | tout

        prog = np.clip((self.s - s0) / (c.arac.v_ileri * c.dt), -1.5, 1.5)
        prox = np.clip((r.d_safe - dmin) / r.d_safe, 0, 1)
        rew = r.w_prog * prog - r.step_cost - r.w_prox * prox
        rew = np.where(col, -r.w_col, rew)
        rew = np.where(succ, rew + r.w_goal, rew)

        # IMU: yerçekimi bileşenleri + hareket ivmeleri + arazi ve titreşim
        typ2, pitch2, roll2, _, _ = self._terrain()
        imu = np.zeros((n, 6))
        imu[:, 0] = G * np.sin(pitch2) + (v - self.v_prev) / c.dt
        imu[:, 1] = G * np.sin(roll2) + v * w
        imu[:, 2] = G * np.cos(pitch2) * np.cos(roll2)
        imu[:, 3] = (roll2 - self.roll) / c.dt
        imu[:, 4] = (pitch2 - self.pitch) / c.dt
        imu[:, 5] = w
        rough2 = (typ2 == Z_ENGEBE)[:, None]
        imu[:, 0:3] += rough2 * c.rough_acc * np.array([0.5, 0.5, 1.0]) * N[:, 11:14]
        imu[:, 3:5] += rough2 * c.rough_gyro * N[:, 14:16]
        jz, jg = U[:, -2], U[:, -1]
        imu[:, 2] += crossed * (2 + 3 * jz)
        imu[:, 4] += crossed * (1.5 + 1.5 * jg) * np.where(blocked, -1, 1)
        if c.randomize:
            moving = (np.abs(v) > 1e-6)[:, None]
            imu[:, 0:3] += self.acc_b + N[:, 5:8] * np.sqrt(c.acc_noise ** 2 + (moving * self.vib_a[:, None]) ** 2)
            imu[:, 3:6] += self.gyro_b + N[:, 8:11] * np.sqrt(c.gyro_noise ** 2 + (moving * self.vib_g[:, None]) ** 2)
        self.pitch, self.roll, self.v_prev, self.zone_now = pitch2, roll2, v, typ2
        us = self._ultrasonic(np.arange(n), N[:, 3:5], U)
        cur = self._pack(us, imu)
        obs = np.where(self.latency[:, None], self.last_obs, cur)
        self.last_obs = cur; self.last_us = us

        info = {"success": succ, "collision": col, "timeout": tout, "steps": self.t.copy(), "dmin": dmin,
                "x": self.x.copy(), "y": self.y.copy(), "th": self.th.copy(),
                "progress": self.s / self.s_total, "zone": typ2.copy(), "blocked": blocked}
        if self.episode_seeds is None and done.any():
            d_idx = np.flatnonzero(done)
            obs = obs.copy()
            obs[d_idx] = self._reset_idx(d_idx)
        return obs, rew.astype(np.float32), done, info

    def snapshot(self, i=0):
        return dict(x=float(self.x[i]), y=float(self.y[i]), th=float(self.th[i]), draw=self.draw[i],
                    sens_ang=self.sens_ang[i].copy(), sens_xy=self.sens_xy[i].copy(), us=self.last_us[i].copy(),
                    cone_half=float(self.cone_half[i]), zone=ZONE_NAMES[int(self.zone_now[i])],
                    pitch=float(np.rad2deg(self.pitch[i])), roll=float(np.rad2deg(self.roll[i])),
                    progress=float(self.s[i] / self.s_total[i]))


ENV_KINDS = ["pist", "koridor"]


def make_env(kind, n, profile="dengeli", seed=0, test=False, arac=None, episode_seeds=None, **ek):
    """test=True ve episode_seeds verilirse her ortam kendi tohumuyla tek bölüm oynar (eşleştirilmiş test)."""
    return ParkurEnv(n, ortam_config(kind, arac, test=test, **ek), PROFILES[profile], seed=seed, episode_seeds=episode_seeds)


def config_dict(cfg):
    return asdict(cfg)
