"""Virajlı pist: başvurudaki Unity parkurunun 10 cm'lik araca ölçeklenmiş (~1/10) 2.5B karşılığı.

Pist: U dönüşlerle bağlanan 3-4 şerit (başvuru görselindeki kıvrımlı yapı).
Rapordaki altı öğe her pistte bir kez, rastgele sırayla şeritlere yerleşir:
  dik_engel (1 cm basamak), yan_egim, hizlanma (engelsiz düzlük), koniler (slalom), engebe, rampa (çıkış + iniş)
Boş kalan yuvalara kutu engeller konur.
Basamak/rampa/engebe ultrasonik sensörlerin altında kalır: araç bunları yalnız IMU ile hisseder.

Gözlem ve eylemler sim.VecEnv ile aynıdır (8 gözlem, 3 eylem); API da aynıdır (reset/step/snapshot).
"""
from dataclasses import dataclass
import numpy as np

from .sim import SimConfig, RewardConfig, G, OBS_DIM

Z_YOK, Z_ENGEBE, Z_YAN, Z_RCIK, Z_RIN, Z_DIK, Z_HIZ, Z_KONI, Z_KUTU = range(9)
ZONE_NAMES = ["yok", "engebe", "yan_egim", "rampa_cikis", "rampa_inis", "dik_engel", "hizlanma", "koniler", "kutular"]
FEATURES = ["dik_engel", "yan_egim", "hizlanma", "koniler", "engebe", "rampa"]   # rapordaki altı öğe

S_MAX, C_MAX, P_MAX, Z_MAX = 96, 16, 64, 12
FAR = 1e6


@dataclass
class PistConfig(SimConfig):
    max_steps: int = 400                # eğitimde rastgele noktadan başlanan bölüm (~8 m)
    sensor_angle_deg: float = 15.0      # pistte ±15° en iyi (kural ajanı: ±15 %58, ±30 %25; tests/pist_sensor_acisi.py)
    n_lanes_min: int = 3
    n_lanes_max: int = 4
    lane_len_min: float = 2.4
    lane_len_max: float = 2.8
    lane_w_min: float = 0.5
    lane_w_max: float = 0.7
    n_arc: int = 8
    start_mode: str = "random"          # "random": eğitim; "start": test (pistin başından)
    start_frac_max: float = 0.85
    goal_margin: float = 0.15
    ramp_deg_min: float = 10.0
    ramp_deg_max: float = 20.0
    ramp_len: float = 0.3
    ramp_top: float = 0.1
    side_deg_min: float = 8.0
    side_deg_max: float = 15.0
    side_len: float = 0.6
    rough_len: float = 0.6
    step_h: float = 0.01                # bilgi amaçlı: 10 cm basamağın 1/10'u
    step_max_head_deg: float = 35.0
    slope_speed_k: float = 1.2          # 20° yokuşta hız ~%60
    slope_drift: float = 0.15           # eğimde aşağı kayma (m/s, sin(eğim) ile çarpılır)
    rough_speed: float = 0.7
    rough_acc: float = 2.0
    rough_gyro: float = 0.8
    rough_head: float = 0.15
    cone_r: float = 0.035               # gerçek testte ~7 cm çaplı karton bardak
    cone_spacing: float = 0.45
    cone_offset: float = 0.1            # orta çizgiden yanal kayma (şerit genişliğinin oranı); araç koninin etrafından dolaşır


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


class PistEnv:
    def __init__(self, n, cfg=None, rcfg=None, seed=0):
        self.n = n
        self.c = cfg or PistConfig()
        self.r = rcfg or RewardConfig()
        self.rng = np.random.default_rng(seed)
        c = self.c
        self.seg = np.full((n, S_MAX, 4), FAR)
        self.circ = np.zeros((n, C_MAX, 3)); self.circ[..., :2] = FAR
        self.cl_a = np.full((n, P_MAX, 2), FAR); self.cl_b = np.full((n, P_MAX, 2), FAR)
        self.cl_s = np.full((n, P_MAX), FAR); self.cl_len = np.ones((n, P_MAX))
        self.zones = np.zeros((n, Z_MAX, 4)); self.zones[..., 1:3] = -1
        self.s_total = np.ones(n)
        self.draw = [None] * n
        for k in ("x", "y", "th", "s", "tan", "v_prev", "pitch", "roll"):
            setattr(self, k, np.zeros(n))
        self.t = np.zeros(n, dtype=np.int64)
        self.spd = np.ones(n); self.trn = np.ones(n); self.drift = np.zeros(n)
        self.sens_ang = np.zeros((n, 2)); self.cone = np.zeros((n, c.n_rays))
        self.acc_b = np.zeros((n, 3)); self.gyro_b = np.zeros((n, 3))
        self.latency = np.zeros(n, dtype=bool)
        self.last_obs = np.zeros((n, OBS_DIM), dtype=np.float32); self.last_us = np.zeros((n, 2))
        self.zone_now = np.zeros(n, dtype=np.int64)
        sa = np.deg2rad(c.sensor_angle_deg)
        self._sa_nom = np.array([sa, -sa])
        self._unit = np.linspace(-1, 1, c.n_rays)
        self._cos_miss = np.cos(np.deg2rad(c.us_miss_incidence_deg))
        self._acts = np.array([[c.v_fwd, 0.0], [c.v_turn, c.w_turn], [c.v_turn, -c.w_turn]])

    # ------------------------------------------------------------------ pist üretimi
    def _build(self, i):
        c, rng = self.c, self.rng
        n = int(rng.integers(c.n_lanes_min, c.n_lanes_max + 1))
        Lx = rng.uniform(c.lane_len_min, c.lane_len_max)
        W = rng.uniform(c.lane_w_min, c.lane_w_max)
        b = np.arange(n + 1) * W
        yc = (b[:-1] + b[1:]) / 2
        segs = [(0, b[0], Lx, b[0]), (0, b[n], Lx, b[n])] + [(0, b[k], Lx, b[k]) for k in range(1, n)]
        covered = {True: set(), False: set()}
        for p in range(n - 1):
            right = p % 2 == 0
            cx, cy = (Lx if right else 0.0), b[p + 1]
            angs = np.linspace(-np.pi / 2, np.pi / 2, c.n_arc + 1) if right else np.linspace(-np.pi / 2, -1.5 * np.pi, c.n_arc + 1)
            pts = np.stack([cx + W * np.cos(angs), cy + W * np.sin(angs)], 1)
            segs += [(*u, *v) for u, v in zip(pts[:-1], pts[1:])]
            covered[right] |= {p, p + 1}
        for right in (True, False):
            xe = Lx if right else 0.0
            segs += [(xe, b[l], xe, b[l + 1]) for l in range(n) if l not in covered[right]]

        # orta çizgi
        pts = [(0.0, yc[0])]
        lane_s = []
        for l in range(n):
            xe = Lx if l % 2 == 0 else 0.0
            pts.append((xe, yc[l]))
            if l < n - 1:
                right = l % 2 == 0
                cx, cy = (Lx if right else 0.0), b[l + 1]
                angs = (np.linspace(-np.pi / 2, np.pi / 2, c.n_arc + 1) if right
                        else np.linspace(-np.pi / 2, -1.5 * np.pi, c.n_arc + 1))[1:-1]
                pts += [(cx + W / 2 * np.cos(a), cy + W / 2 * np.sin(a)) for a in angs]
                pts.append((xe, yc[l + 1]))
        P = np.array(pts)
        L = np.linalg.norm(P[1:] - P[:-1], axis=1)
        S0 = np.concatenate([[0], np.cumsum(L)[:-1]])
        # her şeridin düz kısmının s aralığı
        k = 0
        for l in range(n):
            while not (abs(P[k, 1] - yc[l]) < 1e-9 and abs(P[k + 1, 1] - yc[l]) < 1e-9 and L[k] > Lx * 0.9):
                k += 1
            lane_s.append((S0[k], S0[k] + L[k], 1.0 if l % 2 == 0 else -1.0, P[k, 0], yc[l]))
            k += 1

        # öğeleri yuvalara yerleştir
        slots = []
        for (s0, s1, d, x0, y0) in lane_s:
            mid = (s0 + s1) / 2
            slots += [(s0 + 0.35, mid - 0.1, d, x0, y0, s0), (mid + 0.1, s1 - 0.35, d, x0, y0, s0)]
        feats = list(FEATURES) + ["kutular"] * (len(slots) - len(FEATURES))
        rng.shuffle(feats)
        zones, circles, draw = [], [], dict(zones=[], W=W, n=n, Lx=Lx)
        xs = lambda s, d, x0, s0: x0 + d * (s - s0)
        for f, (a, e, d, x0, y0, s0) in zip(feats, slots):
            if f == "koniler":
                kk = max(2, int((e - a) / c.cone_spacing))
                sign = rng.choice([-1, 1])
                for j in range(kk):
                    sj = a + (j + 0.5) * (e - a) / kk
                    circles.append((xs(sj, d, x0, s0), y0 + sign * (-1) ** j * c.cone_offset * W, c.cone_r))
                zones.append((Z_KONI, a - 0.08, e, 0))   # burnu değen çarpışma da bu öğeye yazılsın
            elif f == "kutular":
                for sj in np.sort(rng.uniform(a, e - 0.12, rng.integers(1, 3)))[:: 1]:
                    sx, sy = rng.uniform(0.06, 0.12, 2)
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
                zones.append((Z_YAN, a, min(e, a + c.side_len), rng.uniform(c.side_deg_min, c.side_deg_max) * rng.choice([-1, 1])))
            elif f == "rampa":
                deg = rng.uniform(c.ramp_deg_min, c.ramp_deg_max)
                zones.append((Z_RCIK, a, a + c.ramp_len, deg))
                zones.append((Z_RIN, a + c.ramp_len + c.ramp_top, min(e, a + 2 * c.ramp_len + c.ramp_top), deg))
            elif f == "dik_engel":
                m = (a + e) / 2
                zones.append((Z_DIK, m, m + 0.02, 0))
            elif f == "hizlanma":
                zones.append((Z_HIZ, a, e, 0))
            for z in zones[-2 if f == "rampa" else -1:]:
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
        self.zones[i, :len(zones)] = zones
        self.s_total[i] = S0[-1] + L[-1]
        draw["segs"] = np.array(segs); draw["circles"] = np.array(circles).reshape(-1, 3); draw["centerline"] = P
        self.draw[i] = draw

    def _point_at(self, i, s):
        k = int(np.searchsorted(self.cl_s[i], s, side="right") - 1)
        k = max(0, min(k, int((self.cl_s[i] < FAR).sum()) - 1))
        a, bb = self.cl_a[i, k], self.cl_b[i, k]
        u = (s - self.cl_s[i, k]) / self.cl_len[i, k]
        p = a + u * (bb - a)
        return p, np.arctan2(bb[1] - a[1], bb[0] - a[0])

    def _reset_idx(self, idx):
        c, rng = self.c, self.rng
        for i in idx:
            self._build(i)
            for _ in range(30):
                s0 = 0.15 if c.start_mode == "start" else rng.uniform(0.15, c.start_frac_max * self.s_total[i])
                p, tang = self._point_at(i, s0)
                lat = rng.uniform(-0.08, 0.08)
                self.x[i] = p[0] - lat * np.sin(tang); self.y[i] = p[1] + lat * np.cos(tang)
                self.th[i] = tang + np.clip(rng.normal(0, 0.3), -0.7, 0.7)
                self.s[i] = s0; self.tan[i] = tang
                if self._min_dist(np.array([i]))[0] > 0.06:
                    break
        m = len(idx)
        self.v_prev[idx] = 0; self.t[idx] = 0; self.pitch[idx] = 0; self.roll[idx] = 0
        if c.randomize:
            self.spd[idx] = rng.uniform(c.speed_scale_min, c.speed_scale_max, m)
            self.trn[idx] = rng.uniform(c.turn_scale_min, c.turn_scale_max, m)
            self.drift[idx] = rng.normal(0, c.drift_std, m)
            self.sens_ang[idx] = self._sa_nom + np.deg2rad(rng.uniform(-c.sensor_jitter_deg, c.sensor_jitter_deg, (m, 2)))
            self.acc_b[idx] = rng.normal(0, c.acc_bias, (m, 3)); self.gyro_b[idx] = rng.normal(0, c.gyro_bias, (m, 3))
            self.latency[idx] = rng.random(m) < c.latency_prob
            self.cone[idx] = np.deg2rad(rng.uniform(c.cone_half_min, c.cone_half_max, (m, 1))) * self._unit
        else:
            self.spd[idx] = 1; self.trn[idx] = 1; self.drift[idx] = 0; self.sens_ang[idx] = self._sa_nom
            self.acc_b[idx] = 0; self.gyro_b[idx] = 0; self.latency[idx] = False
            self.cone[idx] = np.deg2rad(c.cone_half_deg) * self._unit
        us = self._ultrasonic(idx)
        imu = np.zeros((m, 6)); imu[:, 2] = G
        obs = self._pack(us, imu)
        self.last_obs[idx] = obs; self.last_us[idx] = us
        return obs

    def reset(self):
        return self._reset_idx(np.arange(self.n)).copy()

    # ------------------------------------------------------------------ geometri
    def _ultrasonic(self, idx):
        c, rng = self.c, self.rng
        x, y, th = self.x[idx], self.y[idx], self.th[idx]
        sa = self.sens_ang[idx]
        ox = x[:, None] + c.sensor_offset * np.cos(th[:, None] + sa)
        oy = y[:, None] + c.sensor_offset * np.sin(th[:, None] + sa)
        ang = th[:, None, None] + sa[:, :, None] + self.cone[idx][:, None, :]          # (m,2,R)
        dx, dy = np.cos(ang)[..., None], np.sin(ang)[..., None]
        OX, OY = ox[:, :, None, None], oy[:, :, None, None]
        # doğru parçaları
        S = self.seg[idx][:, None, None]                                               # (m,1,1,S,4)
        ex, ey = S[..., 2] - S[..., 0], S[..., 3] - S[..., 1]
        px, py = S[..., 0] - OX, S[..., 1] - OY
        den = dx * ey - dy * ex
        den = np.where(np.abs(den) < 1e-12, 1e-12, den)
        t = (px * ey - py * ex) / den
        u = (px * dy - py * dx) / den
        hit = (t > 0) & (u >= 0) & (u <= 1)
        t_seg = np.where(hit, t, np.inf)
        el = np.sqrt(ex ** 2 + ey ** 2) + 1e-12
        cos_seg = np.abs(dx * (-ey / el) + dy * (ex / el))
        # daireler (koniler)
        C = self.circ[idx][:, None, None]                                              # (m,1,1,C,3)
        ocx, ocy = OX - C[..., 0], OY - C[..., 1]
        bq = dx * ocx + dy * ocy
        cq = ocx ** 2 + ocy ** 2 - C[..., 2] ** 2
        disc = bq ** 2 - cq
        tc = -bq - np.sqrt(np.maximum(disc, 0))
        hitc = (disc >= 0) & (tc > 0) & (C[..., 2] > 0)
        t_c = np.where(hitc, tc, np.inf)
        hx, hy = OX + tc * dx - C[..., 0], OY + tc * dy - C[..., 1]
        cos_c = np.abs(dx * hx + dy * hy) / np.maximum(C[..., 2], 1e-9)
        T = np.concatenate([t_seg, t_c], -1); CS = np.concatenate([np.broadcast_to(cos_seg, t_seg.shape), cos_c], -1)
        k = T.argmin(-1)
        t_ray = np.take_along_axis(T, k[..., None], -1)[..., 0]
        cos_inc = np.take_along_axis(CS, k[..., None], -1)[..., 0]
        if c.randomize:
            miss = (cos_inc < self._cos_miss) & (rng.random(cos_inc.shape) < c.us_miss_prob)
            t_ray = np.where(miss, np.inf, t_ray)
        d = np.minimum(t_ray.min(-1), c.us_max)
        if c.randomize:
            d = d + rng.normal(0, 1, d.shape) * (c.us_noise_abs + c.us_noise_rel * d)
            d = np.where(rng.random(d.shape) < c.us_dropout, c.us_max, d)
        return np.clip(d, c.us_min, c.us_max)

    def _min_dist(self, idx=None):
        idx = np.arange(self.n) if idx is None else idx
        px, py = self.x[idx][:, None], self.y[idx][:, None]
        S = self.seg[idx]
        ex, ey = S[..., 2] - S[..., 0], S[..., 3] - S[..., 1]
        u = np.clip(((px - S[..., 0]) * ex + (py - S[..., 1]) * ey) / (ex ** 2 + ey ** 2 + 1e-12), 0, 1)
        ds = np.hypot(S[..., 0] + u * ex - px, S[..., 1] + u * ey - py).min(-1)
        C = self.circ[idx]
        dc = (np.hypot(C[..., 0] - px, C[..., 1] - py) - C[..., 2]).min(-1)
        return np.minimum(ds, dc) - self.c.robot_r

    def _project(self):
        px, py = self.x[:, None], self.y[:, None]
        a, b = self.cl_a, self.cl_b
        ex, ey = b[..., 0] - a[..., 0], b[..., 1] - a[..., 1]
        u = np.clip(((px - a[..., 0]) * ex + (py - a[..., 1]) * ey) / (ex ** 2 + ey ** 2 + 1e-12), 0, 1)
        d2 = (a[..., 0] + u * ex - px) ** 2 + (a[..., 1] + u * ey - py) ** 2
        sc = self.cl_s + u * self.cl_len
        d2 = np.where(np.abs(sc - self.s[:, None]) < 0.6, d2, np.inf)
        k = d2.argmin(1)
        r = np.arange(self.n)
        s_new = sc[r, k]
        ok = np.isfinite(d2[r, k])
        self.s = np.where(ok, s_new, self.s)
        self.tan = np.where(ok, np.arctan2(ey[r, k], ex[r, k]), self.tan)

    def _terrain(self):
        """Mevcut s ve yön için: gövde eğimi (pitch), yanal eğim (roll), engebe, eğim büyüklüğü ve yokuş yönü."""
        Z = self.zones
        inz = (Z[..., 1] <= self.s[:, None]) & (self.s[:, None] <= Z[..., 2])
        typ = np.where(inz, Z[..., 0], 0).max(1).astype(np.int64)
        par = np.where(inz, Z[..., 3], 0).sum(1)
        alpha = np.where(np.isin(typ, [Z_RCIK, Z_RIN, Z_YAN]), np.deg2rad(np.abs(par)), 0.0)
        gang = np.where(typ == Z_RCIK, self.tan,
               np.where(typ == Z_RIN, self.tan + np.pi,
               np.where(typ == Z_YAN, self.tan + np.sign(par) * np.pi / 2, 0.0)))
        rel = gang - self.th
        return typ, alpha * np.cos(rel), alpha * np.sin(rel), alpha, gang

    def _pack(self, us, imu):
        c = self.c
        o = np.empty((len(us), OBS_DIM), dtype=np.float32)
        o[:, 0:2] = us / c.us_max
        o[:, 2:5] = imu[:, 0:3] / G
        o[:, 5:8] = imu[:, 3:6] / c.w_turn
        return o

    # ------------------------------------------------------------------ adım
    def step(self, a):
        c, r, rng, n = self.c, self.r, self.rng, self.n
        a = np.asarray(a)
        v_cmd, w_cmd = self._acts[a, 0], self._acts[a, 1]
        if c.randomize:
            v = v_cmd * self.spd * (1 + c.act_noise * rng.normal(size=n))
            w = w_cmd * self.trn + self.drift + c.act_noise * rng.normal(size=n)
        else:
            v, w = v_cmd.copy(), w_cmd.copy()
        typ, pitch, roll, alpha, gang = self._terrain()
        v = v * np.clip(1 - c.slope_speed_k * np.sin(pitch), 0.3, 1.5)
        rough = typ == Z_ENGEBE
        v = np.where(rough, v * c.rough_speed, v)
        w = np.where(rough, w + rng.normal(0, c.rough_head, n) / c.dt * 0.1, w)
        x0, y0, s0 = self.x.copy(), self.y.copy(), self.s.copy()
        self.th = self.th + w * c.dt
        dvx = -np.cos(gang) * c.slope_drift * np.sin(alpha)
        dvy = -np.sin(gang) * c.slope_drift * np.sin(alpha)
        self.x = self.x + (v * np.cos(self.th) + dvx) * c.dt
        self.y = self.y + (v * np.sin(self.th) + dvy) * c.dt
        self.t += 1
        self._project()

        # 1 cm basamak: düz ve ileri giderek geçilir, aksi halde takılır
        Z = self.zones
        is_step = Z[..., 0] == Z_DIK
        crossed = (is_step & (s0[:, None] < Z[..., 1]) & (self.s[:, None] >= Z[..., 1])).any(1)
        head_ok = np.abs(_wrap(self.th - self.tan)) < np.deg2rad(c.step_max_head_deg)
        blocked = crossed & ~((a == 0) & head_ok)
        self.x = np.where(blocked, x0, self.x); self.y = np.where(blocked, y0, self.y); self.s = np.where(blocked, s0, self.s)

        dmin = self._min_dist()
        col = dmin < 0
        succ = (~col) & (self.s >= self.s_total - c.goal_margin)
        tout = (~col) & (~succ) & (self.t >= c.max_steps)
        done = col | succ | tout

        prog = np.clip((self.s - s0) / (c.v_fwd * c.dt), -1.5, 1.5)
        prox = np.clip((r.d_safe - dmin) / r.d_safe, 0, 1)
        rew = r.w_prog * prog - r.step_cost - r.w_prox * prox
        rew = np.where(col, -r.w_col, rew)
        rew = np.where(succ, rew + r.w_goal, rew)

        # IMU: yerçekimi bileşenleri + hareket ivmeleri + arazi etkileri
        typ2, pitch2, roll2, _, _ = self._terrain()
        imu = np.zeros((n, 6))
        imu[:, 0] = G * np.sin(pitch2) + (v - self.v_prev) / c.dt
        imu[:, 1] = G * np.sin(roll2) + v * w
        imu[:, 2] = G * np.cos(pitch2) * np.cos(roll2)
        imu[:, 3] = (roll2 - self.roll) / c.dt
        imu[:, 4] = (pitch2 - self.pitch) / c.dt
        imu[:, 5] = w
        rough2 = typ2 == Z_ENGEBE
        if rough2.any():
            k = rough2.sum()
            imu[rough2, 0:3] += rng.normal(0, c.rough_acc, (k, 3)) * np.array([0.5, 0.5, 1.0])
            imu[rough2, 3:5] += rng.normal(0, c.rough_gyro, (k, 2))
        jolt = crossed
        if jolt.any():
            k = jolt.sum()
            imu[jolt, 2] += rng.uniform(2, 5, k); imu[jolt, 4] += rng.uniform(1.5, 3.0, k) * np.where(blocked[jolt], -1, 1)
        if c.randomize:
            imu[:, 0:3] += self.acc_b + rng.normal(0, c.acc_noise, (n, 3))
            imu[:, 3:6] += self.gyro_b + rng.normal(0, c.gyro_noise, (n, 3))
        self.pitch, self.roll, self.v_prev, self.zone_now = pitch2, roll2, v, typ2
        us = self._ultrasonic(np.arange(n))
        cur = self._pack(us, imu)
        obs = np.where(self.latency[:, None], self.last_obs, cur)
        self.last_obs = cur; self.last_us = us

        info = {"success": succ, "collision": col, "timeout": tout, "steps": self.t.copy(), "dmin": dmin,
                "x": self.x.copy(), "y": self.y.copy(), "th": self.th.copy(),
                "progress": self.s / self.s_total, "zone": typ2.copy(), "blocked": blocked}
        if done.any():
            d_idx = np.flatnonzero(done)
            obs = obs.copy()
            obs[d_idx] = self._reset_idx(d_idx)
        return obs, rew.astype(np.float32), done, info

    def snapshot(self, i=0):
        return dict(x=float(self.x[i]), y=float(self.y[i]), th=float(self.th[i]), draw=self.draw[i],
                    sens_ang=self.sens_ang[i].copy(), us=self.last_us[i].copy(), cone_half=float(self.cone[i, -1]),
                    zone=ZONE_NAMES[int(self.zone_now[i])], pitch=float(np.rad2deg(self.pitch[i])),
                    roll=float(np.rad2deg(self.roll[i])), progress=float(self.s[i] / self.s_total[i]))
