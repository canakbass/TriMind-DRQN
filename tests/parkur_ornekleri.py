import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from engel.sim import VecEnv, SimConfig
c = SimConfig(); env = VecEnv(6, c, seed=42); env.reset()
fig, axs = plt.subplots(6, 1, figsize=(10, 12), dpi=110)
for i, ax in enumerate(axs):
    W = env.width[i]
    for b in env.boxes[i]:
        if b[0] < 1e5:
            ax.add_patch(Rectangle((b[0], b[1]), b[2]-b[0], b[3]-b[1], color="#555"))
    ax.add_patch(plt.Circle((env.x[i], env.y[i]), c.robot_r, color="#1f77b4"))
    ax.arrow(env.x[i], env.y[i], 0.12*np.cos(env.th[i]), 0.12*np.sin(env.th[i]), width=0.008, color="#1f77b4")
    ax.axvline(c.corridor_len - c.goal_margin, color="#2a2", ls="--", lw=1)
    ax.set_xlim(-0.1, c.corridor_len + 0.1); ax.set_ylim(-0.45, 0.45); ax.set_aspect("equal")
    ax.set_title(f"Parkur {i+1}: genişlik {W*100:.0f} cm, {int((env.boxes[i][3:,0] < 1e5).sum())} engel", fontsize=9, loc="left")
    ax.tick_params(labelsize=7)
axs[-1].set_xlabel("x (m) — mavi: araç başlangıcı, yeşil kesik çizgi: bitiş")
fig.tight_layout(); fig.savefig("sonuclar/parkur_ornekleri.png")
