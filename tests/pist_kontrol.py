import time, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from engel.pist import PistEnv, PistConfig, ZONE_NAMES, _wrap
from engel.sim import PROFILES
from engel.render import draw_track

# 1) örnek pistler
env = PistEnv(4, PistConfig(start_mode="start"), seed=5); env.reset()
fig, axs = plt.subplots(2, 2, figsize=(14, 9), dpi=100)
for i, ax in enumerate(axs.ravel()):
    draw_track(ax, env.draw[i]); ax.set_aspect("equal")
    ax.add_patch(plt.Circle((env.x[i], env.y[i]), 0.055, color="#1f77b4"))
    ax.set_title(f"Pist {i+1}: {env.draw[i]['n']} şerit, şerit {env.draw[i]['Lx']:.1f} m × {env.draw[i]['W']*100:.0f} cm, toplam {env.s_total[i]:.1f} m", fontsize=9)
fig.tight_layout(); fig.savefig("sonuclar/pist_ornekleri.png")

# 2) kâhin sürücü: orta çizgide 0.25 m ilerideki noktaya yönel (gerçek konumu bilir, sensör kullanmaz)
def kahin(env):
    a = np.zeros(env.n, int)
    for i in range(env.n):
        p, _ = env._point_at(i, min(env.s[i] + 0.25, env.s_total[i]))
        e = _wrap(np.arctan2(p[1] - env.y[i], p[0] - env.x[i]) - env.th[i])
        a[i] = 0 if abs(e) < 0.25 else (1 if e > 0 else 2)
    return a
for rnd in [False, True]:
    env = PistEnv(64, PistConfig(start_mode="start", max_steps=1500, randomize=rnd), PROFILES["dengeli"], seed=9); env.reset()
    S = C = T = 0; zc = {}; blk = 0; t0 = time.time(); adim = 0; prog = []
    while S + C + T < 128:
        _, _, d, inf = env.step(kahin(env)); adim += env.n; blk += inf["blocked"].sum()
        S += inf["success"].sum(); C += inf["collision"].sum(); T += inf["timeout"].sum()
        for i in np.flatnonzero(inf["collision"]):
            zc[ZONE_NAMES[inf["zone"][i]]] = zc.get(ZONE_NAMES[inf["zone"][i]], 0) + 1
        prog += inf["progress"][d].tolist()
    n = S + C + T
    print(f"kahin gurultu={rnd!s:5}: basari {S/n:.2f} carpisma {C/n:.2f} sure {T/n:.2f} ort.tamamlanan {np.mean(prog):.2f} | carpisma yerleri {zc} | basamakta takilma {blk} | {adim/(time.time()-t0):,.0f} adim/sn")

# 3) eğitim kipinde hız (rastgele eylem)
env = PistEnv(64, PistConfig(), PROFILES["dengeli"], seed=1); env.reset(); r = np.random.default_rng(0); t0 = time.time()
for _ in range(300): env.step(r.integers(0, 3, 64))
print(f"egitim kipi rastgele eylem: {300*64/(time.time()-t0):,.0f} adim/sn")
