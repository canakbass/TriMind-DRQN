"""Bir ajanın bölümünü kuşbakışı video yap: python -m engel.render --model out/x/model.pt --out out/x/video.mp4"""
import argparse, shutil
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import animation
from matplotlib.patches import Rectangle, Circle, Wedge

from .sim import SimConfig

ACT_NAMES = ["ileri", "sol", "sag"]
ZONE_STYLE = {  # renk, etiket
    "rampa_cikis": ("#e9a03b", "rampa ↑"), "rampa_inis": ("#f3c77a", "rampa ↓"),
    "yan_egim": ("#9b7fd1", "yan eğim"), "engebe": ("#8c6d46", "engebe"),
    "dik_engel": ("#d62728", "1 cm basamak"), "hizlanma": ("#7fc97f", "hızlanma"),
    "koniler": ("#ff7f0e", "koniler"), "kutular": ("#bbbbbb", "kutular"),
}


def rollout(model, seed, profile="dengeli", env_kind="pist", randomize=True):
    import torch
    from .envs import make_env
    env = make_env(env_kind, 1, profile, seed, test=True, randomize=randomize)
    obs = env.reset(); hc = model.zero_state(1)
    frames = []
    with torch.no_grad():
        while True:
            s = env.snapshot(0)
            q, hc = model(torch.from_numpy(obs)[:, None], hc)
            a = int(q[0, 0].argmax())
            s["a"] = a
            frames.append(s)
            obs, _, done, info = env.step(np.array([a]))
            if done[0]:
                last = dict(frames[-1]); last.update(x=float(info["x"][0]), y=float(info["y"][0]), th=float(info["th"][0]))
                last["end"] = "BASARI" if info["success"][0] else ("CARPISMA" if info["collision"][0] else "SURE DOLDU")
                frames.append(last)
                return frames, last["end"]


def rollout_ens(policy, seed, env_kind="pist", randomize=True):
    """NumPy topluluk politikasıyla (politika.EnsemblePolicy) bir bölüm."""
    from .envs import make_env
    env = make_env(env_kind, 1, "dengeli", seed, test=True, randomize=randomize)
    obs = env.reset(); policy.reset(1)
    frames = []
    while True:
        s = env.snapshot(0)
        a, info = policy.act(obs)
        s["a"] = int(a[0])
        if info["w"] is not None and "konservatif" in policy.names:
            s["w_kons"] = float(info["w"][policy.names.index("konservatif"), 0])
        frames.append(s)
        obs, _, done, inf = env.step(a)
        if done[0]:
            last = dict(frames[-1]); last.update(x=float(inf["x"][0]), y=float(inf["y"][0]), th=float(inf["th"][0]))
            last["end"] = "BASARI" if inf["success"][0] else ("CARPISMA" if inf["collision"][0] else "SURE DOLDU")
            frames.append(last)
            return frames, last["end"]


def draw_track(ax, d):
    """Pist çizimi (snapshot['draw'])."""
    for (name, x, y, w, h, par) in d["zones"]:
        col, lab = ZONE_STYLE[name]
        if name in ("koniler", "kutular"):
            continue
        ww = max(w, 0.03)
        ax.add_patch(Rectangle((x - (ww - w) / 2, y), ww, h, color=col, alpha=.45, lw=0))
        if name == "rampa_inis":
            continue
        txt = ("rampa ↑↓" if name == "rampa_cikis" else lab) + (f" {abs(par):.0f}°" if name in ("rampa_cikis", "yan_egim") else "")
        ax.text(x + w / 2, y + h + 0.015, txt, ha="center", va="bottom", fontsize=6.5, color="#333")
    for s in d["segs"]:
        ax.plot([s[0], s[2]], [s[1], s[3]], color="#444", lw=2.2, solid_capstyle="round")
    for (cx, cy, r) in d["circles"]:
        ax.add_patch(Circle((cx, cy), r, color="#ff7f0e"))
    P = d["centerline"]
    ax.plot(P[:, 0], P[:, 1], color="#999", lw=.6, ls=":")
    ax.plot(*P[-1], marker="*", ms=10, color="#2a2")
    W = d["W"]
    ax.set_xlim(P[:, 0].min() - W * 1.1, P[:, 0].max() + W * 1.1)
    ax.set_ylim(-0.05, d["n"] * W + 0.12)


def draw(frames, path, fps=10, title="", robot_r=0.055, sensor_offset=0.045, dt=0.1):
    f0 = frames[0]
    pist = "draw" in f0
    if pist:
        d = f0["draw"]
        w_m = d["Lx"] + 2.2 * d["W"]; h_m = d["n"] * d["W"] + 0.17
        fig, ax = plt.subplots(figsize=(10, 10 * h_m / w_m + 0.6), dpi=110)
        draw_track(ax, d)
    else:
        cfg = SimConfig(); W = f0["width"]
        fig, ax = plt.subplots(figsize=(10, 3.2), dpi=110)
        ax.set_xlim(-0.1, cfg.corridor_len + 0.1); ax.set_ylim(-W / 2 - 0.08, W / 2 + 0.08)
        for b in f0["boxes"]:
            if b[0] < 1e5:
                ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], color="#555"))
        ax.axvline(cfg.corridor_len - cfg.goal_margin, color="#2a2", ls="--", lw=1)
    ax.set_aspect("equal"); ax.set_xlabel("x (m)"); ax.set_ylabel("y (m)"); ax.tick_params(labelsize=7)
    trail, = ax.plot([], [], color="#1f77b4", lw=1.2, alpha=.7)
    body = Circle((0, 0), robot_r, color="#1f77b4", zorder=5); ax.add_patch(body)
    head, = ax.plot([], [], color="w", lw=2, zorder=6)
    cones = [Wedge((0, 0), 0.1, 0, 1, color="#1f77b4", alpha=.18, zorder=4) for _ in range(2)]
    for c in cones:
        ax.add_patch(c)
    txt = ax.text(0.005, 1.005, "", transform=ax.transAxes, va="bottom", fontsize=8, family="monospace")
    ax.set_title(title, fontsize=10, pad=18)
    xs, ys = [], []

    def upd(k):
        s = frames[k]
        if k == 0:
            xs.clear(); ys.clear()
        xs.append(s["x"]); ys.append(s["y"]); trail.set_data(xs, ys)
        body.center = (s["x"], s["y"])
        head.set_data([s["x"], s["x"] + robot_r * np.cos(s["th"])], [s["y"], s["y"] + robot_r * np.sin(s["th"])])
        for j, c in enumerate(cones):
            ang = s["th"] + s["sens_ang"][j]
            c.set_center((s["x"] + sensor_offset * np.cos(ang), s["y"] + sensor_offset * np.sin(ang)))
            c.set_radius(float(s["us"][j]))
            hd = np.rad2deg(s["cone_half"]); c.set_theta1(np.rad2deg(ang) - hd); c.set_theta2(np.rad2deg(ang) + hd)
        extra = (f"  bölge={s['zone']:<11} eğim={s['pitch']:+5.1f}° yatış={s['roll']:+5.1f}°  %{100 * s['progress']:.0f}"
                 if pist else "")
        if "w_kons" in s:
            extra += f"  temkinli ağırlığı={s['w_kons']:.2f}"
        txt.set_text(f"t={k * dt:5.1f}s eylem={ACT_NAMES[s['a']]:<5}{extra}  {s.get('end', '')}")
        return [trail, body, head, txt, *cones]

    idx = list(range(len(frames))) + [len(frames) - 1] * fps
    ani = animation.FuncAnimation(fig, upd, frames=idx, blit=False)
    if path.endswith(".mp4") and shutil.which("ffmpeg"):
        ani.save(path, writer=animation.FFMpegWriter(fps=fps, bitrate=2400))
    else:
        path = path.rsplit(".", 1)[0] + ".gif"
        ani.save(path, writer=animation.PillowWriter(fps=fps))
    fig.savefig(path.rsplit(".", 1)[0] + "_son_kare.png", bbox_inches="tight")
    plt.close(fig)
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", help="tek model (model.pt)")
    p.add_argument("--npz-dir", help="topluluk: agresif.npz, dengeli.npz, konservatif.npz klasörü")
    p.add_argument("--method", default="dinamik")
    p.add_argument("--hid", type=int, default=64)
    p.add_argument("--profile", default="dengeli")
    p.add_argument("--env", default="pist")
    p.add_argument("--out", default="video.mp4")
    p.add_argument("--seed", type=int, default=777)
    p.add_argument("--tries", type=int, default=20, help="istenen sonucu bulana kadar denenecek tohum sayısı")
    p.add_argument("--want", default="BASARI", help="BASARI, CARPISMA ya da HERHANGI")
    a = p.parse_args()
    if a.npz_dir:
        from .politika import EnsemblePolicy
        pol = EnsemblePolicy.from_dir(a.npz_dir, a.method)
        run = lambda s: rollout_ens(pol, s, a.env)
        label = {"dinamik": "Topluluk: dinamik güvenlik"}.get(a.method, f"Topluluk: {a.method}")
    else:
        import torch
        from .drqn import DRQN
        m = DRQN(hid=a.hid); m.load_state_dict(torch.load(a.model, map_location="cpu")); m.eval()
        run = lambda s: rollout(m, s, a.profile, a.env)
        label = f"{a.profile} DRQN"
    for s in range(a.seed, a.seed + a.tries):
        frames, end = run(s)
        if a.want == "HERHANGI" or end == a.want:
            break
    path = draw(frames, a.out, title=f"{label}  (tohum {s}, sonuç: {end})")
    print("video:", path, "sonuc:", end, "kare:", len(frames))


if __name__ == "__main__":
    main()
