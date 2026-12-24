"""Değerlendirme, politika ve istatistik testleri (torch gerekmez)."""
import os
import numpy as np, pytest
from scipy import stats
from engel.analiz import esli_test, holm, onyukleme, tekrarli_anova
from engel.degerlendir import KuralPolitikasi, bolumleri_oyna, tohum_listesi
from engel.politika import EnsemblePolicy, NumpyDRQN, combine, dynamic_weights, normalize_raw, obs_to_raw, W_TURN, US_MAX
from engel.sim import ARACLAR, SimConfig, make_env

ADLAR = ["agresif", "dengeli", "konservatif"]


def rastgele_model(seed, hid=16):
    r = np.random.default_rng(seed); f = lambda *s: r.normal(0, .5, s)
    return NumpyDRQN({"enc.0.weight": f(hid, 8), "enc.0.bias": f(hid), "lstm.weight_ih_l0": f(4 * hid, hid), "lstm.weight_hh_l0": f(4 * hid, hid),
                      "lstm.bias_ih_l0": f(4 * hid), "lstm.bias_hh_l0": f(4 * hid), "head.0.weight": f(hid, hid), "head.0.bias": f(hid),
                      "head.2.weight": f(3, hid), "head.2.bias": f(3)})


def tek_tek(pol, seeds, **k):
    """Referans: her bölüm tek başına, biten bölümleri atma hızlandırması olmadan."""
    out = []
    for s in seeds:
        e = make_env("pist", 0, test=True, episode_seeds=[s], **k); o = e.reset(); pol.reset(1)
        while True:
            o, _, d, i = e.step(pol.act(o)[0])
            if d[0]:
                out.append((0 if i["success"][0] else 1 if i["collision"][0] else 2, i["steps"][0])); break
    return np.array(out)


@pytest.mark.parametrize("yontem", ["kural", "dinamik_suzgec"])
def test_toplu_degerlendirme_tek_tekle_ayni(yontem):
    pol = KuralPolitikasi() if yontem == "kural" else EnsemblePolicy([rastgele_model(i) for i in range(3)], ADLAR, yontem)
    seeds = range(2_000_000, 2_000_016); r = bolumleri_oyna(pol, seeds); t = tek_tek(pol, seeds)
    assert (r["sonuc"] == t[:, 0]).all() and (r["adim"] == t[:, 1]).all()


def test_dinamik_agirliklar():
    w = dynamic_weights(np.array([2.0, 0.5, 0.325, 0.15, 0.02]), ADLAR)
    assert w.sum(0) == pytest.approx(np.ones(5))
    assert w[:, 0] == pytest.approx([2 / 3, 1 / 3, 0]) and w[:, 2] == pytest.approx([1 / 3] * 3) and w[:, 4] == pytest.approx([0, 1 / 3, 2 / 3])


def test_kapi_ikili_dengeliyi_kullanmaz():
    q = np.random.default_rng(0).normal(size=(3, 5, 3)); u = np.linspace(0, 1, 5); q2 = q.copy(); q2[1] += 100 * np.arange(3)
    assert (combine("kapi_ikili", q, u, ADLAR, True)[1] == combine("kapi_ikili", q2, u, ADLAR, True)[1]).all()


def test_suzgec_yanki_kaybinda_temkinli_kalir():
    o = np.zeros((1, 8), np.float32); o[0, 4] = 1; yakin, kayip = o.copy(), o.copy(); yakin[0, :2] = .2 / US_MAX; kayip[0, :2] = 1
    for yontem, beklenen in (("dinamik", 0.0), ("dinamik_suzgec", (.5 - .2) / .35 * 2 / 3)):
        p = EnsemblePolicy([rastgele_model(i) for i in range(3)], ADLAR, yontem); p.act(yakin)
        assert p.act(kayip)[1]["w"][2, 0] == pytest.approx(beklenen, abs=1e-6)


def test_gozlem_donusumu_tersi():
    o = make_env("pist", 32, seed=0).reset()
    for x in o:
        l, r, a, g = obs_to_raw(x); assert normalize_raw(l, r, *a, *g) == pytest.approx(x, abs=1e-6)


def test_olcek_sabitleri_araclarla_uyumlu():
    assert SimConfig().us_max == US_MAX and all(a.w_donus == W_TURN for a in ARACLAR.values())


def test_istatistik():
    a, b = np.array([.80, .82, .78, .85]), np.array([.75, .76, .77, .78]); r = esli_test(a, b); s = stats.ttest_rel(a, b)
    assert r["p"] == pytest.approx(s.pvalue) and r["t"] == pytest.approx(s.statistic)
    ci = s.confidence_interval(); assert r["ga95"] == pytest.approx([ci.low, ci.high])
    assert holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])


def test_tekrarli_anova():
    """İki koşulda F = t^2; bilinen örnekte kareler toplamı elle hesapla aynı."""
    r = np.random.default_rng(1); X = r.normal(size=(10, 2)); a = tekrarli_anova(X); t = stats.ttest_rel(X[:, 0], X[:, 1])
    assert a["F"] == pytest.approx(t.statistic ** 2) and a["p_gg"] == pytest.approx(t.pvalue) and a["epsilon"] == pytest.approx(1)
    a = tekrarli_anova([[1, 2, 4], [2, 3, 3], [3, 3, 5]])                  # elle: KT_politika = 56/9, KT_hata = 16/9
    assert a["F"] == pytest.approx(7) and a["sd"] == [2, 4]


def test_onyukleme_ortak_pist_etkisini_saymaz():
    """İki politika aynıysa aralık sıfır; fark sabitse aralık o farkı içerir."""
    r = np.random.default_rng(0); A = r.random((10, 500)) < .8
    assert onyukleme(A, A, 500) == [0, 0]
    B = A & (r.random(A.shape) < .9); lo, hi = onyukleme(A, B, 2000)
    assert lo < A.mean() - B.mean() < hi and lo > 0


def test_tohum_listesi():
    assert tohum_listesi("0-3") == [0, 1, 2, 3] and tohum_listesi("2,5") == [2, 5]
