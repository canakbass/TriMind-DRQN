"""Ortam seçici: 'koridor' (ilk düz koridor) veya 'pist' (rapordaki parkurun ölçekli virajlı karşılığı)."""
from .sim import VecEnv, SimConfig, PROFILES
from .pist import PistEnv, PistConfig

ENV_KINDS = ["pist", "koridor"]


def make_env(kind, n, profile, seed, test=False, randomize=True):
    if kind == "koridor":
        return VecEnv(n, SimConfig(randomize=randomize), PROFILES[profile], seed=seed)
    cfg = PistConfig(randomize=randomize, start_mode="start" if test else "random", max_steps=1500 if test else 400)
    return PistEnv(n, cfg, PROFILES[profile], seed=seed)
