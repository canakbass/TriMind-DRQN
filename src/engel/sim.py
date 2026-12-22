"""Hafif, vektörlü 2B simülatör: 10 cm'lik iki tekerli araç, koridor, kutu engeller.

Gözlem (8): [us_sol, us_sag, ax, ay, az, gx, gy, gz]  (rapordaki 2 ultrasonik + 6 eksen IMU)
Eylem (3): 0 ileri, 1 sol, 2 sag
Bütün ortamlar NumPy dizileriyle aynı anda ilerler; biten ortam kendiliğinden yeniden başlar.
"""
from dataclasses import dataclass, asdict
import numpy as np

G = 9.81
OBS_DIM = 8
N_ACT = 3


@dataclass
class SimConfig:
    dt: float = 0.1                 # 10 Hz kontrol
    max_steps: int = 300            # 30 s
    corridor_len: float = 3.0
    width_min: float = 0.5
    width_max: float = 0.8
    n_obst_min: int = 2
    n_obst_max: int = 5
    obst_min: float = 0.06
    obst_max: float = 0.15
    min_gap: float = 0.20           # engelin yanında en az bu kadar boşluk kalır
    obst_spacing: float = 0.35
    goal_margin: float = 0.15
    robot_r: float = 0.055
    v_fwd: float = 0.20
    v_turn: float = 0.06
    w_turn: float = 1.8
    sensor_angle_deg: float = 30.0   # ±30 ölçümde ±45'ten iyi çıktı (tests/sensor_acisi.py)
    sensor_offset: float = 0.045
    cone_half_deg: float = 7.5      # rastgeleleştirme kapalıyken koni yarı açısı
    cone_half_min: float = 7.5      # HC-SR04 koni genişliği belirsiz: her bölümde bu aralıktan
    cone_half_max: float = 15.0
    n_rays: int = 3
    us_min: float = 0.02
    us_max: float = 2.0
    # alan rastgeleleştirme (domain randomization)
    randomize: bool = True
    speed_scale_min: float = 0.8
    speed_scale_max: float = 1.2
    turn_scale_min: float = 0.8
    turn_scale_max: float = 1.2
    drift_std: float = 0.10         # motor asimetrisi (rad/s)
    act_noise: float = 0.05
    sensor_jitter_deg: float = 5.0
    us_noise_abs: float = 0.005
    us_noise_rel: float = 0.01
    us_dropout: float = 0.05        # yankı gelmezse sensör azami mesafe döner
    us_miss_incidence_deg: float = 65.0
    us_miss_prob: float = 0.7       # yüzeye çok yatık gelen ışın yankı vermez
    latency_prob: float = 0.5       # bölümlerin yarısında gözlem 1 adım gecikmeli
    acc_noise: float = 0.05
    gyro_noise: float = 0.02
    acc_bias: float = 0.05
    gyro_bias: float = 0.02


@dataclass
class RewardConfig:
    w_prog: float = 1.0     # koridor boyunca ilerleme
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


class VecEnv:
    def __init__(self, n, cfg=None, rcfg=None, seed=0):
        self.n = n
        self.c = cfg or SimConfig()
        self.r = rcfg or RewardConfig()
        self.rng = np.random.default_rng(seed)
        c = self.c
        self.K = c.n_obst_max + 3
        self.boxes = np.zeros((n, self.K, 4))
        self.width = np.zeros(n)
        self.x = np.zeros(n); self.y = np.zeros(n); self.th = np.zeros(n)
        self.v_prev = np.zeros(n); self.t = np.zeros(n, dtype=np.int64)
        self.spd = np.ones(n); self.trn = np.ones(n); self.drift = np.zeros(n)
        self.sens_ang = np.zeros((n, 2))
        self.cone = np.zeros((n, cfg.n_rays if cfg else SimConfig().n_rays))
        self.acc_b = np.zeros((n, 3)); self.gyro_b = np.zeros((n, 3))
        self.latency = np.zeros(n, dtype=bool)
        self.last_obs = np.zeros((n, OBS_DIM), dtype=np.float32)
        self.last_us = np.zeros((n, 2))
        sa = np.deg2rad(c.sensor_angle_deg)
        self._sa_nom = np.array([sa, -sa])
        self._unit = np.linspace(-1, 1, c.n_rays)
        self._cos_miss = np.cos(np.deg2rad(c.us_miss_incidence_deg))
        self._acts = np.array([[c.v_fwd, 0.0], [c.v_turn, c.w_turn], [c.v_turn, -c.w_turn]])

    # ---------- kurulum ----------
    def _make_world(self, i):
        c, rng = self.c, self.rng
        W = rng.uniform(c.width_min, c.width_max)
        L = c.corridor_len
        b = np.full((self.K, 4), [1e6, 1e6, 1e6 + 1, 1e6 + 1], dtype=float)
        b[0] = [-0.1, -W / 2 - 0.05, L + 0.3, -W / 2]   # sağ duvar
        b[1] = [-0.1, W / 2, L + 0.3, W / 2 + 0.05]     # sol duvar
        b[2] = [-0.05, -W / 2 - 0.05, 0.0, W / 2 + 0.05]  # arka duvar
        k, xs = 3, 0.45
        n_obs = rng.integers(c.n_obst_min, c.n_obst_max + 1)
        for _ in range(n_obs):
            sx, sy = rng.uniform(c.obst_min, c.obst_max, size=2)
            if xs + sx > L - 0.3:
                break
            for _try in range(10):
                yc = rng.uniform(-W / 2 + sy / 2, W / 2 - sy / 2)
                gaps = ((yc - sy / 2) + W / 2, W / 2 - (yc + sy / 2))
                if max(gaps) >= c.min_gap:
                    break
            else:
                yc = (W / 2 - sy / 2) * rng.choice([-1, 1])   # duvara yasla
            b[k] = [xs, yc - sy / 2, xs + sx, yc + sy / 2]
            k += 1
            xs = xs + sx + c.obst_spacing + rng.uniform(0, 0.3)
        self.boxes[i] = b
        self.width[i] = W
        return W

    def _reset_idx(self, idx):
        c, rng = self.c, self.rng
        for i in idx:
            W = self._make_world(i)
            self.x[i] = 0.15
            self.y[i] = rng.uniform(-W / 2 + 0.12, W / 2 - 0.12)
            self.th[i] = np.clip(rng.normal(0, 0.35), -0.8, 0.8)
        m = len(idx)
        self.v_prev[idx] = 0.0
        self.t[idx] = 0
        if c.randomize:
            self.spd[idx] = rng.uniform(c.speed_scale_min, c.speed_scale_max, m)
            self.trn[idx] = rng.uniform(c.turn_scale_min, c.turn_scale_max, m)
            self.drift[idx] = rng.normal(0, c.drift_std, m)
            self.sens_ang[idx] = self._sa_nom + np.deg2rad(rng.uniform(-c.sensor_jitter_deg, c.sensor_jitter_deg, (m, 2)))
            self.acc_b[idx] = rng.normal(0, c.acc_bias, (m, 3))
            self.gyro_b[idx] = rng.normal(0, c.gyro_bias, (m, 3))
            self.latency[idx] = rng.random(m) < c.latency_prob
            self.cone[idx] = np.deg2rad(rng.uniform(c.cone_half_min, c.cone_half_max, (m, 1))) * self._unit
        else:
            self.spd[idx] = 1; self.trn[idx] = 1; self.drift[idx] = 0
            self.sens_ang[idx] = self._sa_nom
            self.acc_b[idx] = 0; self.gyro_b[idx] = 0; self.latency[idx] = False
            self.cone[idx] = np.deg2rad(c.cone_half_deg) * self._unit
        us = self._ultrasonic(idx)
        imu = np.zeros((m, 6)); imu[:, 2] = G
        obs = self._pack(idx, us, imu, np.zeros(m))
        self.last_obs[idx] = obs
        self.last_us[idx] = us
        return obs

    def reset(self):
        return self._reset_idx(np.arange(self.n)).copy()

    # ---------- sensörler ----------
    def _ultrasonic(self, idx, true_only=False):
        c, rng = self.c, self.rng
        x, y, th = self.x[idx], self.y[idx], self.th[idx]
        sa = self.sens_ang[idx]                                    # (m,2)
        ox = x[:, None] + c.sensor_offset * np.cos(th[:, None] + sa)
        oy = y[:, None] + c.sensor_offset * np.sin(th[:, None] + sa)
        ang = th[:, None, None] + sa[:, :, None] + self.cone[idx][:, None, :]   # (m,2,R)
        dx, dy = np.cos(ang), np.sin(ang)
        dx = np.where(np.abs(dx) < 1e-9, 1e-9, dx); dy = np.where(np.abs(dy) < 1e-9, 1e-9, dy)
        B = self.boxes[idx][:, None, None, :, :]                   # (m,1,1,K,4)
        OX = ox[:, :, None, None]; OY = oy[:, :, None, None]
        DX = dx[..., None]; DY = dy[..., None]
        t1x = (B[..., 0] - OX) / DX; t2x = (B[..., 2] - OX) / DX
        t1y = (B[..., 1] - OY) / DY; t2y = (B[..., 3] - OY) / DY
        tminx, tmaxx = np.minimum(t1x, t2x), np.maximum(t1x, t2x)
        tminy, tmaxy = np.minimum(t1y, t2y), np.maximum(t1y, t2y)
        tnear = np.maximum(tminx, tminy); tfar = np.minimum(tmaxx, tmaxy)
        hit = (tfar >= tnear) & (tfar > 0)
        t = np.where(hit, np.maximum(tnear, 0.0), np.inf)          # (m,2,R,K)
        k = np.argmin(t, axis=-1)
        t_ray = np.take_along_axis(t, k[..., None], -1)[..., 0]
        xaxis = np.take_along_axis(tminx > tminy, k[..., None], -1)[..., 0]
        cos_inc = np.where(xaxis, np.abs(dx), np.abs(dy))
        if true_only:
            return np.minimum(t_ray.min(-1), c.us_max)
        if c.randomize:
            miss = (cos_inc < self._cos_miss) & (rng.random(cos_inc.shape) < c.us_miss_prob)
            t_ray = np.where(miss, np.inf, t_ray)
        d = np.minimum(t_ray.min(-1), c.us_max)
        if c.randomize:
            d = d + rng.normal(0, 1, d.shape) * (c.us_noise_abs + c.us_noise_rel * d)
            d = np.where(rng.random(d.shape) < c.us_dropout, c.us_max, d)
        return np.clip(d, c.us_min, c.us_max)

    def _min_dist(self):
        b = self.boxes
        px, py = self.x[:, None], self.y[:, None]
        ddx = np.maximum(np.maximum(b[..., 0] - px, 0), px - b[..., 2])
        ddy = np.maximum(np.maximum(b[..., 1] - py, 0), py - b[..., 3])
        return np.sqrt(ddx ** 2 + ddy ** 2).min(-1) - self.c.robot_r

    def _pack(self, idx, us, imu, _):
        c = self.c
        o = np.empty((len(idx), OBS_DIM), dtype=np.float32)
        o[:, 0:2] = us / c.us_max
        o[:, 2:5] = imu[:, 0:3] / G
        o[:, 5:8] = imu[:, 3:6] / c.w_turn
        return o

    # ---------- adım ----------
    def step(self, a):
        c, r, rng, n = self.c, self.r, self.rng, self.n
        a = np.asarray(a)
        v_cmd, w_cmd = self._acts[a, 0], self._acts[a, 1]
        if c.randomize:
            v = v_cmd * self.spd * (1 + c.act_noise * rng.normal(size=n))
            w = w_cmd * self.trn + self.drift + c.act_noise * rng.normal(size=n)
        else:
            v, w = v_cmd.copy(), w_cmd.copy()
        x_prev = self.x.copy()
        self.th = self.th + w * c.dt
        self.x = self.x + v * np.cos(self.th) * c.dt
        self.y = self.y + v * np.sin(self.th) * c.dt
        self.t += 1

        dmin = self._min_dist()
        col = dmin < 0
        succ = (~col) & (self.x >= c.corridor_len - c.goal_margin)
        tout = (~col) & (~succ) & (self.t >= c.max_steps)
        done = col | succ | tout

        prog = np.clip((self.x - x_prev) / (c.v_fwd * c.dt), -1.5, 1.5)
        prox = np.clip((r.d_safe - dmin) / r.d_safe, 0, 1)
        rew = r.w_prog * prog - r.step_cost - r.w_prox * prox
        rew = np.where(col, -r.w_col, rew)
        rew = np.where(succ, rew + r.w_goal, rew)

        idx = np.arange(n)
        us = self._ultrasonic(idx)
        imu = np.zeros((n, 6))
        imu[:, 0] = (v - self.v_prev) / c.dt
        imu[:, 1] = v * w
        imu[:, 2] = G
        imu[:, 5] = w
        if c.randomize:
            imu[:, 0:3] += self.acc_b + rng.normal(0, c.acc_noise, (n, 3))
            imu[:, 3:6] += self.gyro_b + rng.normal(0, c.gyro_noise, (n, 3))
        self.v_prev = v
        cur = self._pack(idx, us, imu, None)
        obs = np.where(self.latency[:, None], self.last_obs, cur)
        self.last_obs = cur
        self.last_us = us

        info = {"success": succ, "collision": col, "timeout": tout, "steps": self.t.copy(),
                "dmin": dmin, "x": self.x.copy(), "y": self.y.copy(), "th": self.th.copy()}
        if done.any():
            d_idx = np.flatnonzero(done)
            obs = obs.copy()
            obs[d_idx] = self._reset_idx(d_idx)
        return obs, rew.astype(np.float32), done, info

    def snapshot(self, i=0):
        """Video için tek ortamın gerçek durumu."""
        return dict(x=float(self.x[i]), y=float(self.y[i]), th=float(self.th[i]),
                    boxes=self.boxes[i].copy(), width=float(self.width[i]),
                    sens_ang=self.sens_ang[i].copy(), us=self.last_us[i].copy(),
                    cone_half=float(self.cone[i, -1]))


def config_dict(cfg, rcfg):
    return {"sim": asdict(cfg), "reward": asdict(rcfg)}
