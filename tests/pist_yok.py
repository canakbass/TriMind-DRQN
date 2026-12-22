import numpy as np
from engel.pist import PistEnv, PistConfig, ZONE_NAMES, _wrap, FAR
from engel.sim import PROFILES
def kahin(env):
    a = np.zeros(env.n, int)
    for i in range(env.n):
        p, _ = env._point_at(i, min(env.s[i] + 0.2, env.s_total[i]))
        e = _wrap(np.arctan2(p[1] - env.y[i], p[0] - env.x[i]) - env.th[i])
        a[i] = 0 if abs(e) < 0.25 else (1 if e > 0 else 2)
    return a
env = PistEnv(64, PistConfig(start_mode="start", max_steps=1500), PROFILES["dengeli"], seed=9); env.reset()
n = 0; out = []
while n < 200:
    s_prev = env.s.copy(); Z = env.zones.copy()
    _, _, d, inf = env.step(kahin(env)); n += d.sum()
    for i in np.flatnonzero(inf["collision"] & (inf["zone"] == 0)):
        z = Z[i]; valid = z[:, 2] > 0
        nxt = z[valid & (z[:, 1] >= s_prev[i])]
        k = nxt[:, 1].argmin() if len(nxt) else None
        prv = z[valid & (z[:, 2] <= s_prev[i])]
        kp = prv[:, 2].argmax() if len(prv) else None
        out.append(dict(s=round(s_prev[i], 2),
                        sonraki=(ZONE_NAMES[int(nxt[k, 0])], round(nxt[k, 1] - s_prev[i], 3)) if k is not None else None,
                        onceki=(ZONE_NAMES[int(prv[kp, 0])], round(s_prev[i] - prv[kp, 2], 3)) if kp is not None else None))
for o in out: print(o)
