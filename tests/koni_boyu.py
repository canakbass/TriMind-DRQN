import numpy as np
from engel.pist import PistEnv, PistConfig, ZONE_NAMES
from engel.sim import PROFILES
def rule_policy(obs, us_max, th=0.2):
    L, R = obs[:, 0] * us_max, obs[:, 1] * us_max
    a = np.zeros(len(obs), int); near = np.minimum(L, R) < th
    a[near & (L > R)] = 1; a[near & (L <= R)] = 2
    return a
for r in [0.035]:
    env = PistEnv(64, PistConfig(start_mode="start", max_steps=1500, cone_r=r), PROFILES["dengeli"], seed=3); o = env.reset()
    S = C = T = 0; zc = {}; prog = []
    while S + C + T < 300:
        o, _, d, inf = env.step(rule_policy(o, 2.0))
        S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum(); prog += inf["progress"][d].tolist()
        for i in np.flatnonzero(inf["collision"]):
            zc[ZONE_NAMES[inf["zone"][i]]] = zc.get(ZONE_NAMES[inf["zone"][i]], 0) + 1
    n = S + C + T
    print(f"koni yaricapi {r*100:.1f} cm: kural ajani basari {S/n:.2f} carpisma {C/n:.2f} tamamlanan {np.mean(prog):.2f} yerler {dict(sorted(zc.items(), key=lambda x: -x[1]))}")
