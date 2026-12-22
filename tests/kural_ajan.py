import numpy as np
from engel.sim import VecEnv, SimConfig, PROFILES
def kural(obs, esik):
    L, R = obs[:, 0] * 2.0, obs[:, 1] * 2.0
    a = np.zeros(len(obs), int)
    yakin = np.minimum(L, R) < esik
    a[yakin & (L > R)] = 1   # sol daha açık -> sola dön
    a[yakin & (L <= R)] = 2
    return a
for rnd in [False, True]:
    for esik in [0.15, 0.2, 0.25, 0.3]:
        env = VecEnv(256, SimConfig(randomize=rnd), PROFILES["dengeli"], seed=2); o = env.reset()
        S = C = T = 0
        while S + C + T < 2000:
            o, _, d, inf = env.step(kural(o, esik))
            S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum()
        n = S + C + T
        print(f"gurultu={rnd!s:5} esik {esik:.2f}: basari {S/n:.2f} carpisma {C/n:.2f} sure {T/n:.2f}")
