"""Bir bölümü kuşbakışı video yap (torch gerekmez):

python -m engel.render --npz-dir modeller/robot_modeli --out video.mp4
"""
import argparse, shutil
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import animation
from matplotlib.patches import Rectangle, Circle, Wedge

from .degerlendir import politika_kur, PROFIL, TOPLULUK
from .politika import EnsemblePolicy
from .sim import make_env, ENV_KINDS, ARACLAR

ACT_NAMES = ["ileri", "sol", "sag"]
ZONE_STYLE = {  # renk, etiket
    "rampa_cikis": ("#e9a03b", "rampa ↑"), "rampa_inis": ("#f3c77a", "rampa ↓"),
    "yan_egim": ("#9b7fd1", "yan eğim"), "engebe": ("#8c6d46", "engebe"),
    "dik_engel": ("#d62728", "1 cm basamak"), "hizlanma": ("#7fc97f", "hızlanma"),
    "koniler": ("#ff7f0e", "koniler"), "kutular": ("#bbbbbb", "kutular"),
}


def rollout(policy, seed, env_kind="pist", arac=None, **ek):
    """Bir politikayla (degerlendir.politika_kur) tek bölüm; kare listesi ve sonuç."""
    env = make_env(env_kind, 0, test=True, arac=arac, episode_seeds=[seed], **ek)
    obs = env.reset(); policy.reset(1)
    frames = []
    while True:
        s = env.snapshot(0); s["arac"] = env.c.arac
        a, info = policy.act(obs)
        s["a"] = int(a[0])
        if info.get("w") is not None:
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


def draw(frames, path, fps=10, title="", dt=0.1, atla=1):
    d = frames[0]["draw"]; A = frames[0]["arac"]
    w_m = d["Lx"] + 2.2 * d["W"]; h_m = d["n"] * d["W"] + 0.17
    fig, ax = plt.subplots(figsize=(10, 10 * h_m / w_m + 0.6), dpi=110)
    draw_track(ax, d)
    ax.set_aspect("equal"); ax.set_xlabel("x (m)"); ax.set_ylabel("y (m)"); ax.tick_params(labelsize=7)
    trail, = ax.plot([], [], color="#1f77b4", lw=1.2, alpha=.7)
    daire = A.sekil == "daire"; on = A.merkez_x + (A.yaricap if daire else A.boy / 2)
    body = Circle((0, 0), A.yaricap, color="#1f77b4", zorder=5) if daire else Rectangle((0, 0), A.boy, A.en, color="#1f77b4", zorder=5)
    ax.add_patch(body)
    head, = ax.plot([], [], color="w", lw=2, zorder=6)
    cones = [Wedge((0, 0), 0.1, 0, 1, color="#1f77b4", alpha=.18, zorder=4) for _ in range(2)]
    for c in cones:
        ax.add_patch(c)
    txt = ax.text(0.005, 1.005, "", transform=ax.transAxes, va="bottom", fontsize=8, family="monospace")
    ax.set_title(title, fontsize=10, pad=18)

    def upd(k):
        s = frames[k]
        trail.set_data([f["x"] for f in frames[:k + 1]], [f["y"] for f in frames[:k + 1]])
        co, si = np.cos(s["th"]), np.sin(s["th"])
        dunya = lambda bx, by: (s["x"] + bx * co - by * si, s["y"] + bx * si + by * co)      # gövde -> dünya
        if daire:
            body.center = dunya(A.merkez_x, 0)
        else:
            body.set_xy(dunya(A.merkez_x - A.boy / 2, -A.en / 2)); body.set_angle(np.rad2deg(s["th"]))
        head.set_data([s["x"], dunya(on, 0)[0]], [s["y"], dunya(on, 0)[1]])
        for j, c in enumerate(cones):
            ang = s["th"] + s["sens_ang"][j]
            c.set_center(dunya(*s["sens_xy"][j]))
            c.set_radius(float(s["us"][j]))
            hd = np.rad2deg(s["cone_half"]); c.set_theta1(np.rad2deg(ang) - hd); c.set_theta2(np.rad2deg(ang) + hd)
        extra = (f"  bölge={s['zone']:<11} eğim={s['pitch']:+5.1f}° yatış={s['roll']:+5.1f}°  %{100 * s['progress']:.0f}"
)
        if "w_kons" in s:
            extra += f"  temkinli ağırlığı={s['w_kons']:.2f}"
        txt.set_text(f"t={k * dt:5.1f}s eylem={ACT_NAMES[s['a']]:<5}{extra}  {s.get('end', '')}")
        return [trail, body, head, txt, *cones]

    idx = list(range(0, len(frames), atla)) + [len(frames) - 1] * fps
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
    p.add_argument("--npz-dir", default="modeller/robot_modeli", help="agresif.npz, dengeli.npz, konservatif.npz klasörü")
    p.add_argument("--politika", default="dinamik", choices=["kural"] + PROFIL + TOPLULUK)
    p.add_argument("--env", default="pist", choices=ENV_KINDS)
    p.add_argument("--arac", default="yuvarlak11", choices=list(ARACLAR))
    p.add_argument("--out", default="video.mp4")
    p.add_argument("--atla", type=int, default=1, help="her kaçıncı kare çizilsin (3 = 3 kat hızlı video)")
    p.add_argument("--seed", type=int, default=2_900_000, help="doğrulama aralığından")
    p.add_argument("--tries", type=int, default=20, help="istenen sonuç çıkana kadar denenecek pist sayısı")
    p.add_argument("--want", default="HERHANGI", help="BASARI, CARPISMA ya da HERHANGI (ilk pist)")
    a = p.parse_args()
    pol = politika_kur(None, 0, "kural") if a.politika == "kural" else EnsemblePolicy.from_dir(a.npz_dir, a.politika)
    for s in range(a.seed, a.seed + a.tries):
        frames, end = rollout(pol, s, a.env, a.arac)
        if a.want == "HERHANGI" or end == a.want:
            break
    path = draw(frames, a.out, atla=a.atla, title=f"{a.politika}  (pist {s}, sonuç: {end})")
    print("video:", path, "sonuc:", end, "kare:", len(frames))


if __name__ == "__main__":
    main()
