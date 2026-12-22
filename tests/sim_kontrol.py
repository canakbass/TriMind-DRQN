import time, numpy as np
from engel.sim import VecEnv, SimConfig, PROFILES
# 1) geometri: duvarsız düz bir kutuya bakan sensör
c = SimConfig(randomize=False)
e = VecEnv(1, c, seed=0); e.reset()
e.boxes[0][:] = [1e6, 1e6, 1e6 + 1, 1e6 + 1]
e.boxes[0][0] = [1.0, -1, 1.1, 1]          # x=1.0'da dik duvar
e.x[:] = 0; e.y[:] = 0; e.th[:] = 0
us = e._ultrasonic(np.array([0]))[0]
A = np.deg2rad(c.sensor_angle_deg); beklenen = (1.0 - c.sensor_offset * np.cos(A)) / np.cos(A - np.deg2rad(c.cone_half_deg))
print(f"{c.sensor_angle_deg:.0f} derece sensör okuması", us.round(3), "beklenen ~", round(beklenen, 3))
# 2) politikalar
for ad, pol in [("rastgele", lambda n, r: r.integers(0, 3, n)), ("hep_ileri", lambda n, r: np.zeros(n, int))]:
    env = VecEnv(256, SimConfig(), PROFILES["dengeli"], seed=1); env.reset(); r = np.random.default_rng(0)
    S = C = T = 0; t0 = time.time(); adim = 0
    while S + C + T < 2000:
        _, _, d, inf = env.step(pol(256, r)); adim += 256
        S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum()
    n = S + C + T
    print(f"{ad:10s} başarı {S/n:.2f} çarpışma {C/n:.2f} süre {T/n:.2f} | {adim/(time.time()-t0):,.0f} adım/sn")
