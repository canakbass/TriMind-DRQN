"""Simülatör testleri: doğru cevabı elle hesaplanabilen durumlar.  .venv/bin/python -m pytest tests -q"""
import numpy as np, pytest
from engel.sim import (ParkurEnv, AracConfig, ARACLAR, ortam_config, make_env, PROFILES, G, FAR, ZONE_NAMES, OGELER,
                       Z_RCIK, Z_RIN, Z_DIK, _wrap)


def bos_ortam(arac=None, **ek):
    """Duvarsız, öğesiz, rastgelelik kapalı 1 ortam; araç başlangıçta (0,0), yön +x."""
    env = ParkurEnv(1, ortam_config("koridor", arac, randomize=False, **ek)); env.reset()
    env.seg[:] = FAR; env.circ[:] = 0; env.circ[..., :2] = FAR
    env.x[:] = 0; env.y[:] = 0; env.th[:] = 0
    return env


DIK = AracConfig(sekil="dikdortgen", boy=0.16, en=0.10, sensor_x=0.07, sensor_y=0.02, sensor_aci_derece=0)


@pytest.mark.parametrize("th,duvar_x,beklenen", [(0, 0.30, 0.22), (np.pi / 2, 0.30, 0.25)])
def test_dikdortgen_duvar_mesafesi(th, duvar_x, beklenen):
    e = bos_ortam(DIK); e.th[:] = th; e.seg[0, 0] = (duvar_x, -5, duvar_x, 5)
    assert e._min_dist()[0] == pytest.approx(beklenen, abs=1e-9)


def test_dikdortgen_kosesi_ve_45_derece():
    e = bos_ortam(DIK); e.th[:] = np.pi / 4; e.seg[0, 0] = (0.5, -5, 0.5, 5)
    kose = (0.08 + 0.05) * np.cos(np.pi / 4)
    assert e._min_dist()[0] == pytest.approx(0.5 - kose, abs=1e-9)


def test_duvar_govdenin_icinden_gecerse_carpisma():
    e = bos_ortam(DIK); e.seg[0, 0] = (0.0, -5, 0.0, 5)                  # uçları da köşeleri de gövdenin dışında
    assert e._min_dist()[0] <= 0
    e.seg[0, 0] = (0.03, 0.01, 0.05, 0.02)                               # tamamen gövdenin içinde küçük parça
    assert e._min_dist()[0] <= 0


def test_govde_mesafesi_ornekleme_ile_ayni():
    """Kesin formül, gövde kenarının sık örneklenmesiyle bulunan mesafeyle aynı olmalı."""
    rng = np.random.default_rng(0); e = bos_ortam(DIK)
    k = np.linspace(-1, 1, 401)
    kenar = np.concatenate([np.stack([0.08 * k, 0 * k + s * 0.05], 1) for s in (-1, 1)]
                           + [np.stack([0 * k + s * 0.08, 0.05 * k], 1) for s in (-1, 1)])
    for _ in range(200):
        e.th[:] = rng.uniform(-np.pi, np.pi); p, q = rng.uniform(-0.4, 0.4, (2, 2))
        e.seg[0, 0] = (*p, *q); e.circ[0, 0] = (*rng.uniform(-0.5, 0.5, 2), 0.035)
        co, si = np.cos(e.th[0]), np.sin(e.th[0]); K = kenar @ np.array([[co, si], [-si, co]])
        u = np.clip(((K - p) @ (q - p)) / ((q - p) @ (q - p)), 0, 1)
        ds = np.linalg.norm(p + u[:, None] * (q - p) - K, axis=1).min()
        dc = np.linalg.norm(K - e.circ[0, 0, :2], axis=1).min() - 0.035
        d = e._min_dist()[0]
        if d > 0:
            assert d == pytest.approx(min(ds, dc), abs=1e-3)


def test_ultrasonik_duvar_ve_koni():
    e = bos_ortam(DIK, n_rays=1); e.cone[:] = 0; e.seg[0, 0] = (1.0, -5, 1.0, 5)
    z = np.zeros((1, 2)); U = np.ones((1, 40))
    assert e._ultrasonic(np.array([0]), z, U)[0] == pytest.approx([0.93, 0.93], abs=1e-9)
    e.seg[:] = FAR; e.circ[0, 0] = (0.5, 0.02, 0.035)                    # sol sensörün tam önünde
    us = e._ultrasonic(np.array([0]), z, U)[0]
    assert us[0] == pytest.approx(0.5 - 0.035 - 0.07, abs=1e-9) and us[1] == 2.0


def test_zemin_yankisi_mesafesi():
    """Düz zeminde alt koni kenarı h/tan(yarı açı) uzaklıkta zemine değer; 15°, 4 cm -> ~15 cm."""
    e = bos_ortam(); e.cone_half[:] = np.deg2rad(15); e.p_ground[:] = 1; e.sens_h[:] = 0.04
    d = e._ground_echo(np.array([0]), np.zeros((1, 2)))
    assert d[0] == pytest.approx([0.04 / np.tan(np.deg2rad(15))] * 2, abs=0.021)
    e.p_ground[:] = 0
    assert np.isinf(e._ground_echo(np.array([0]), np.zeros((1, 2)))).all()


def test_rampa_profili():
    e = bos_ortam(); e.ramp[0] = (1.0, 0.3, 0.1, np.tan(np.deg2rad(20))); i = np.array([0])
    z = e._ground_z(i, np.array([[0.9, 1.15, 1.3, 1.35, 1.55, 1.7, 2.0]]))[0]
    h = 0.3 * np.tan(np.deg2rad(20))
    assert z == pytest.approx([0, h / 2, h, h, h / 2, 0, 0], abs=1e-9)


def test_imu_isaretleri():
    """Dururken az=+g; rampada burun yukarı ax>0; sola dönüşte gz>0."""
    e = bos_ortam(); o = e._pack(np.ones((1, 2)), np.array([[0, 0, G, 0, 0, 0]]))
    assert o[0, 2:5] == pytest.approx([0, 0, 1])
    o, *_ = e.step(np.array([1])); assert o[0, 7] == pytest.approx(1.0)
    o, *_ = e.step(np.array([2])); assert o[0, 7] == pytest.approx(-1.0)
    p = ParkurEnv(200, ortam_config("pist", randomize=False), seed=1); p.reset()
    idx = np.flatnonzero((p.zones[..., 0] == Z_RCIK).any(1))
    r = p.zones[idx, (p.zones[idx, :, 0] == Z_RCIK).argmax(1)]
    for i, z in zip(idx, r):
        q, tang = p._point_at(i, (z[1] + z[2]) / 2); p.x[i], p.y[i] = q; p.th[i] = p.tan[i] = tang; p.s[i] = (z[1] + z[2]) / 2
    _, pitch, roll, _, _ = p._terrain()
    assert (pitch[idx] > np.deg2rad(9.9)).all() and np.abs(roll[idx]).max() < 1e-6


def test_imu_kapali():
    o = make_env("pist", 8, imu_kapali=True).reset()
    assert (o[:, 2:] == [0, 0, 1, 0, 0, 0]).all()


@pytest.mark.parametrize("arac", list(ARACLAR))
@pytest.mark.parametrize("kind", ["pist", "koridor"])
def test_pist_gecilebilir(kind, arac):
    """Sensörsüz 'kâhin' sürücü: kutu ve koniler kaldırılınca pist her araçla hatasız bitmeli (viraj ve arazi geçilebilir)."""
    e = make_env(kind, 0, test=True, arac=arac, episode_seeds=range(40)); e.reset()
    e.circ[:] = 0; e.circ[..., :2] = FAR
    for i in range(e.n):
        ns = len(e.draw[i]["segs"]); nb = 4 * sum(1 for z in e.zones[i] if z[0] == 8 and z[2] > 0)
        S = e.seg[i]; kutu = np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1]) < 0.35 * max(1, e.c.lane_w_min / 0.5)
        ic = kutu & (np.abs(S[:, 0]) < FAR / 2) & (S[:, 0] > 0.3) & (S[:, 0] < e.draw[i]["Lx"] - 0.3) & (np.arange(S_MAX_()) < ns)
        S[ic] = FAR
    bitti = np.zeros(e.n, int)
    for _ in range(e.c.max_steps):
        hedef = np.array([e._point_at(i, min(e.s[i] + 0.25, e.s_total[i] - 1e-6))[0] for i in range(e.n)])
        err = _wrap(np.arctan2(hedef[:, 1] - e.y, hedef[:, 0] - e.x) - e.th)
        a = np.where(err > 0.12, 1, np.where(err < -0.12, 2, 0))
        _, _, d, inf = e.step(a)
        bitti = np.where((bitti == 0) & d, np.where(inf["success"], 1, np.where(inf["collision"], 2, 3)), bitti)
        if bitti.all():
            break
    assert (bitti == 1).mean() >= 0.95, np.bincount(bitti)


def S_MAX_():
    from engel.sim import S_MAX
    return S_MAX


def test_her_ogeden_bir_tane():
    e = make_env("pist", 50, seed=3); e.reset()
    for i in range(50):
        ad = [ZONE_NAMES[int(z[0])] for z in e.zones[i] if z[2] > 0]
        for o in OGELER:
            assert ad.count("rampa_cikis" if o == "rampa" else o) == 1


def test_eslestirilmis_test_birebir_tekrarlanir():
    """Aynı tohumla aynı eylemler aynı sonucu verir; grup boyutundan bağımsızdır."""
    A = np.random.default_rng(0).integers(0, 3, (60, 5))
    def kos(tohumlar, sut):
        e = make_env("pist", 0, test=True, episode_seeds=tohumlar); o = [e.reset()]
        for t in range(60):
            o.append(e.step(A[t, sut])[0])
        return np.stack(o)
    hepsi = kos([10, 11, 12, 13, 14], [0, 1, 2, 3, 4])
    tek = kos([12], [2])
    assert np.array_equal(hepsi[:, 2], tek[:, 0])


def test_basamak_yatik_yaklasinca_takilir():
    e = bos_ortam(); e.s_total[:] = 10; e.step_s[:] = 0.02; e.s[:] = 0.01; e.tan[:] = 0
    e._project = lambda: setattr(e, "s", e.x + 0.01)
    e.th[:] = np.deg2rad(50); x = e.x[0]; *_, inf = e.step(np.array([0]))
    assert inf["blocked"][0] and e.x[0] == x
    e.th[:] = 0; *_, inf = e.step(np.array([0])); assert not inf["blocked"][0] and e.x[0] > x
