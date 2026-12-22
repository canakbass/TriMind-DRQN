import numpy as np
from engel.sim import VecEnv, SimConfig, PROFILES
def kural(obs, esik=0.2):
    L, R = obs[:, 0] * 2.0, obs[:, 1] * 2.0
    a = np.zeros(len(obs), int); y = np.minimum(L, R) < esik
    a[y & (L > R)] = 1; a[y & (L <= R)] = 2; return a
for aci in [15, 20, 30, 45]:
    for kon in [7.5, 15.0]:
        env = VecEnv(256, SimConfig(sensor_angle_deg=aci, cone_half_deg=kon), PROFILES["dengeli"], seed=3); o = env.reset()
        S = C = T = 0; onden = 0
        while S + C + T < 3000:
            th_once, x_once = env.th.copy(), env.x.copy()
            o, _, d, inf = env.step(kural(o))
            S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum()
        n = S + C + T
        print(f"aci ±{aci:>2} koni ±{kon:>4}: basari {S/n:.2f} carpisma {C/n:.2f} sure {T/n:.2f}")
