import numpy as np
from engel.pist import PistEnv, PistConfig, ZONE_NAMES, _wrap, FAR
from engel.sim import PROFILES
def kahin(env, la):
    a = np.zeros(env.n, int)
    for i in range(env.n):
        p, _ = env._point_at(i, min(env.s[i] + la, env.s_total[i]))
        e = _wrap(np.arctan2(p[1] - env.y[i], p[0] - env.x[i]) - env.th[i])
        a[i] = 0 if abs(e) < 0.25 else (1 if e > 0 else 2)
    return a
for la in [0.15, 0.25]:
    env = PistEnv(64, PistConfig(start_mode="start", max_steps=1500, randomize=True), PROFILES["dengeli"], seed=9)
    orig = env._build
    def build_bos(i, orig=orig, env=env):       # kutu ve konileri kaldır
        orig(i); d = env.draw[i]
        nwall = len(d["segs"]) - 4 * sum(1 for z in d["zones"] if z[0] == "kutular") * 0  # yer tutucu
        env.circ[i, :, :2] = FAR; env.circ[i, :, 2] = 0
    env._build = build_bos; env.reset()
    S = C = T = 0; zc = {}; pts = []
    while S + C + T < 128:
        _, _, d, inf = env.step(kahin(env, la))
        S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum()
        for i in np.flatnonzero(inf["collision"]):
            zc[ZONE_NAMES[inf["zone"][i]]] = zc.get(ZONE_NAMES[inf["zone"][i]], 0) + 1
            pts.append((round(inf["x"][i], 2), round(inf["y"][i], 2)))
    n = S + C + T
    print(f"kahin(koniler yok) bakis {la}: basari {S/n:.2f} carpisma {C/n:.2f} sure {T/n:.2f} yerler {zc} ornek konumlar {pts[:6]}")
