import numpy as np
from engel.pist import PistEnv, PistConfig, ZONE_NAMES
from engel.sim import PROFILES
def kural(obs, th=0.2):
    L, R = obs[:, 0] * 2.0, obs[:, 1] * 2.0
    a = np.zeros(len(obs), int); y = np.minimum(L, R) < th
    a[y & (L > R)] = 1; a[y & (L <= R)] = 2; return a
for aci in [10, 15, 20, 25, 30]:
    env = PistEnv(64, PistConfig(start_mode="start", max_steps=1500, sensor_angle_deg=aci), PROFILES["dengeli"], seed=3); o = env.reset()
    S = C = T = 0; zc = {}; prog = []
    while S + C + T < 400:
        o, _, d, inf = env.step(kural(o))
        S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum(); prog += inf["progress"][d].tolist()
        for i in np.flatnonzero(inf["collision"]):
            zc[ZONE_NAMES[inf["zone"][i]]] = zc.get(ZONE_NAMES[inf["zone"][i]], 0) + 1
    n = S + C + T
    print(f"±{aci:>2}°: basari {S/n:.2f} carpisma {C/n:.2f} sure {T/n:.2f} tamamlanan {np.mean(prog):.2f} yerler {dict(sorted(zc.items(), key=lambda x: -x[1]))}", flush=True)
