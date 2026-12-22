"""Öğrenme kodu testleri (torch gerekir; yerelde yoksa atlanır, Kaggle'da çalışır)."""
import numpy as np, pytest
torch = pytest.importorskip("torch")
from engel.drqn import DRQN, SeqReplay, EpisodeChunker, td_loss
from engel.politika import NumpyDRQN


def _doldur(T_bolum, L=8, stride=4):
    """Gözlemi adım numarası olan tek ortam; T_bolum: bölüm uzunlukları."""
    rep = SeqReplay(100, L, 2, obs_dim=1); ch = EpisodeChunker(1, L, stride, 2)
    for T in T_bolum:
        for t in range(T):
            z = np.full((1, 2), t, np.float32)
            ch.push(rep, np.array([[t]], np.float32), np.array([t % 3]), np.array([t + .5]), np.array([t == T - 1]), z, z,
                    np.array([[t + 1]], np.float32), term=np.array([t == T - 1]))
    return rep


def test_diziler_bolumu_eksiksiz_kapsar():
    rep = _doldur([20, 5, 13]); n = rep.size
    assert rep.bas[:n].sum() == 3                                       # her bölümün tek başlangıç dizisi var
    for j in range(n):
        m = rep.mask[j] > 0; ilk = rep.h0[j, 0]
        assert (rep.obs[j, :-1, 0][m] == ilk + np.arange(m.sum())).all()  # adımlar ardışık, saklanan durum doğru adıma ait
        assert rep.bas[j] == (ilk == 0)
        k = int(m.sum())
        if not rep.done[j].any():
            assert rep.obs[j, k, 0] == ilk + k                           # önyükleme gözlemi bir sonraki adım


def _yigin(bas, B=1, L=12, seed=0):
    g = torch.Generator().manual_seed(seed)
    return [torch.randn(B, L + 1, 8, generator=g), torch.randint(0, 3, (B, L), generator=g), torch.randn(B, L, generator=g), torch.zeros(B, L),
            torch.ones(B, L), torch.zeros(1, B, 64), torch.zeros(1, B, 64), torch.full((B,), float(bas))]


def test_isinma_yalniz_bolum_ortasinda_maskelenir():
    torch.manual_seed(0); on, tg = DRQN(), DRQN()
    for bas, degismeli in ((1, True), (0, False)):
        b = _yigin(bas); k1, _ = td_loss(on, tg, b, .97, 5)
        b[2] = b[2].clone(); b[2][:, 2] += 10                            # yalnız ısınma içindeki bir ödül değişti
        k2, _ = td_loss(on, tg, b, .97, 5)
        assert (abs(k1.item() - k2.item()) > 1e-4) == degismeli


def test_isinmasiz_kayip_elle_hesapla_ayni():
    torch.manual_seed(1); on, tg = DRQN(), DRQN(); b = _yigin(1, B=3)
    o, a, r, d, *_ = b
    q, _ = on(o); qt, _ = tg(o)
    hedef = torch.stack([torch.stack([r[i, t] + .97 * qt[i, t + 1, q[i, t + 1].argmax()] for t in range(12)]) for i in range(3)])
    elle = torch.nn.functional.smooth_l1_loss(q[:, :-1].gather(-1, a[..., None])[..., 0], hedef.detach())
    assert td_loss(on, tg, b, .97, 5)[0].item() == pytest.approx(elle.item(), abs=1e-5)


def test_numpy_pytorch_birebir():
    torch.manual_seed(2); m = DRQN(); o = torch.randn(4, 200, 8)
    q = m(o)[0].detach().numpy(); nm = NumpyDRQN({k: v.numpy() for k, v in m.state_dict().items()}); st = nm.zero_state(4)
    for t in range(200):
        qn, st = nm.step(o[:, t].numpy(), st)
        assert np.abs(qn - q[:, t]).max() < 1e-4
