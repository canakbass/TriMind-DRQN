"""Dört tekerlekli mini gövde: 3 baskı parçası + ölçü deneme parçası. Birim mm; x ileri, y sol, z yukarı, z=0 zemin.

uv run --no-project --with cadquery python montaj/govde/govde.py     -> *.stl, govde.step, gorunum.png + çakışma denetimi

Katlar (alttan üste):
  alt_plaka   motor yatakları; motorlar buraya oturur
  orta_plaka  motorları üstten sıkıştırır; üstünde 2x18650 pil yuvası (kablo bağıyla)
  ust_plaka   ESP32, TB6612, MP1584, MPU6050; önden sarkan yüzlere iki HC-SR04 takılır (±15°). Ters çevrilip basılır.
Vidalar (havşa başlı): 4 adet M3x20 alttan, alt+orta plakadan geçip M3x35 dişi-dişi aralayıcıya; 4 adet M3x8 üstten; önde 2 adet M3x20 + somun.
Kartlar üst plakaya çift taraflı köpük bantla; önce vidalar sıkılır (ESP32 bir vidanın üstüne gelir).
Parçalar gelince önce deneme_parcasi.stl basılıp motor ve sensör oturuyor mu bakılmalı; gerekirse aşağıdaki BOSLUK değiştirilir.
"""
import os
from math import cos, sin, radians
import cadquery as cq

# ---- satın alınan parçalar (gelince kumpasla ölç)
TEKER_D, TEKER_W = 43.0, 19.0
MOTOR_W, MOTOR_H, MOTOR_L, MIL_L = 12.0, 10.0, 24.0, 10.0      # N20; L: redüktör + motor (mil hariç)
PIL = (77.0, 41.0, 21.0)                                        # 2'li 18650 yuvası
HC = (45.0, 20.0, 1.6); HC_GOZ_D, HC_GOZ_ARA, HC_GOZ_H = 16.0, 26.0, 12.0
BOSLUK = 0.3                                                    # baskı payı (toplam)
# ---- yerleşim
AKS = 48.0                  # aks arası
PL = 3.0                    # plaka kalınlığı
Y_MOTOR = 27.0              # redüktör yüzü
Y_IC = 29.0                 # plakaların yarı genişliği
SENSOR_X, SENSOR_Y, SENSOR_ACI = 50.0, 25.8, 15.0               # verici yüzünün ortası
ARALAYICI = 35.0
R = TEKER_D / 2
Z1 = R - MOTOR_H / 2 - PL                                       # alt plakanın altı
Z2 = R + MOTOR_H / 2                                            # orta plakanın altı
Z3 = Z2 + PL + ARALAYICI                                        # üst plakanın altı
SENSOR_Z = Z3 - 0.4 - HC[1] / 2
PIL_X = -7.0
DIREK = [(-38, 25), (-38, -25), (10, 25), (10, -25)]            # aralayıcılı vidalar
ON_VIDA = [(44, 22), (44, -22)]
BURADA = os.path.dirname(os.path.abspath(__file__))

kutu = lambda x0, x1, y0, y1, z0, z1: cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
silindir = lambda x, y, z0, z1, d: cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def delik(p, noktalar, z0, z1, d=3.4):
    for x, y in noktalar:
        p = p.cut(silindir(x, y, z0 - 1, z1 + 1, d))
    return p


def havsa(p, noktalar, z, yon, d=6.6, h=1.7):
    """M3 havşa başı yuvası; z: yüzey, yon=+1 üst yüzden aşağı, -1 alt yüzden yukarı."""
    for x, y in noktalar:
        k = cq.Workplane("XY").circle(d / 2).workplane(offset=h).circle(1.7).loft()
        p = p.cut((k if yon < 0 else k.mirror("XY")).translate((x, y, z)))
    return p


def alt_plaka():
    zt = Z1 + PL
    p = kutu(-50, 50, -Y_IC, Y_IC, Z1, zt).edges("|Z").fillet(4)
    for x, y in DIREK + ON_VIDA:
        p = p.union(silindir(x, y, zt - 0.5, Z2, 7.5).intersect(kutu(-60, 60, -Y_IC, Y_IC, 0, 99)))
    g = MOTOR_W + BOSLUK
    for sx in (-1, 1):
        for sy in (-1, 1):
            xc = sx * AKS / 2
            y = lambda a, b: sorted((sy * a, sy * b))
            for k in (-1, 1):                                   # yan duvarlar
                xa, xb = sorted((xc + k * g / 2, xc + k * (g / 2 + 2.4)))
                p = p.union(kutu(xa, xb, *y(3, Y_IC), zt - 0.5, Z2 - 1))
                xa, xb = sorted((xc + k * 3.6, xc + k * (g / 2 + 2.4)))   # arka dayama: köşelerde, kablo uçları ortadan çıkar
                p = p.union(kutu(xa, xb, *y(1, Y_MOTOR - MOTOR_L - BOSLUK), zt - 0.5, Z2 - 1))
            on = kutu(xc - g / 2, xc + g / 2, *y(Y_MOTOR + BOSLUK / 2, Y_IC), zt - 0.5, Z2 - 1)    # ön yüz, mil yarığı
            p = p.union(on.cut(kutu(xc - 2.6, xc + 2.6, *y(Y_MOTOR - 1, Y_IC + 1), R - 2.6, 99)))
    p = p.cut(kutu(-9, 5, -12, 12, 0, 99).edges("|Z").fillet(3))          # kablo ve hafifletme
    return havsa(delik(p, DIREK + ON_VIDA, Z1, Z2), DIREK + ON_VIDA, Z1, -1)


def orta_plaka():
    p = kutu(-50, 50, -Y_IC, Y_IC, Z2, Z2 + PL).edges("|Z").fillet(4)
    for x in (-24, 14 - 24 + 20):                                         # pil için kablo bağı yarıkları
        for s in (-1, 1):
            p = p.cut(kutu(x - 3, x + 3, *sorted((s * 21.5, s * 24.0)), 0, 99)) if x < 0 else p
    for s in (-1, 1):
        p = p.cut(kutu(22, 28, *sorted((s * 21.5, s * 24.0)), 0, 99))
    p = p.cut(kutu(-6, 2, -10, 10, 0, 99).edges("|Z").fillet(3))          # motor kabloları
    p = p.cut(kutu(35, 41, -9, 9, 0, 99).edges("|Z").fillet(2.5))
    return delik(p, DIREK + ON_VIDA, Z2, Z2 + PL)


def sensor_cercevesi(s, w):
    """Sensörün kendi çerçevesindeki cisim (x: bakış, 0 = verici yüzü) -> araç çerçevesi. s=+1 sol."""
    return w.rotate((0, 0, 0), (0, 0, 1), s * SENSOR_ACI).translate((SENSOR_X, s * SENSOR_Y, SENSOR_Z))


def ust_plaka():
    a = radians(SENSOR_ACI)                                     # ön kenar sensör yüzünün içine 1,5 mm girer (boydan boya birleşsin)
    on = lambda y: SENSOR_X - (HC_GOZ_H - 1.5) / cos(a) + (SENSOR_Y - y) * sin(a) / cos(a)
    kenar = [(-50, -48), (-50, 48), (on(48), 48), (on(0), 0), (on(48), -48)]
    p = cq.Workplane("XY").polyline(kenar).close().extrude(PL).translate((0, 0, Z3)).edges("|Z and <X").fillet(6)
    for s in (-1, 1):
        x0 = -HC_GOZ_H
        yuz = kutu(x0, x0 + PL, -23, 23, -HC[1] / 2, Z3 - SENSOR_Z + PL)
        for k in (-1, 1):
            yuz = yuz.cut(cq.Workplane("YZ").circle((HC_GOZ_D + BOSLUK + 0.1) / 2).extrude(20).translate((x0 - 5, k * HC_GOZ_ARA / 2, 0)))
        yan = kutu(-200, 200, 0, 200, -200, 200) if s > 0 else kutu(-200, 200, -200, 0, -200, 200)
        p = p.union(sensor_cercevesi(s, yuz).intersect(yan))
    p = p.cut(kutu(-6, 2, -10, 10, 0, 99).edges("|Z").fillet(3)).cut(kutu(18, 26, -14, 14, 0, 99).edges("|Z").fillet(3))
    return havsa(delik(p, DIREK, Z3, Z3 + PL), DIREK, Z3 + PL, 1)


def deneme_parcasi():
    """Motor yatağı + tek sensör deliği: birkaç gram, büyük parçalardan önce basılır."""
    m = alt_plaka().intersect(kutu(AKS / 2 - 11, AKS / 2 + 11, 0.5, 40, 0, 99)).translate((-AKS / 2, 0, -Z1))
    s = kutu(14, 38, 0.5, 24, 0, PL).cut(silindir(26, 12, 0, PL, HC_GOZ_D + BOSLUK + 0.1))
    return m.union(kutu(10, 15, 3, 10, 0, PL)).union(s)


def bilesenler():
    b = {}
    for i, sx in enumerate((1, -1)):
        for sy in (1, -1):
            ad = ("ön" if sx > 0 else "arka") + (" sol" if sy > 0 else " sağ"); xc = sx * AKS / 2
            y = lambda a, c: sorted((sy * a, sy * c))
            m = kutu(xc - MOTOR_W / 2, xc + MOTOR_W / 2, *y(Y_MOTOR - MOTOR_L, Y_MOTOR), R - MOTOR_H / 2, R + MOTOR_H / 2)
            mil = cq.Workplane("XZ").circle(1.5).extrude(-MIL_L if sy > 0 else MIL_L).translate((xc, sy * Y_MOTOR, R))
            b["motor " + ad] = m.union(mil)
            a = Y_IC + 1.0
            b["teker " + ad] = (cq.Workplane("XZ").circle(R).circle(1.6).extrude(-TEKER_W if sy > 0 else TEKER_W).translate((xc, sy * a, R)))
    b["pil"] = kutu(PIL_X - PIL[0] / 2, PIL_X + PIL[0] / 2, -PIL[1] / 2, PIL[1] / 2, Z2 + PL, Z2 + PL + PIL[2])
    for x, y in DIREK:
        b[f"aralayıcı {x},{y}"] = silindir(x, y, Z2 + PL, Z3, 5.5)
    for s, ad in ((1, "sol"), (-1, "sağ")):
        w = kutu(-HC_GOZ_H - HC[2], -HC_GOZ_H, -HC[0] / 2, HC[0] / 2, -HC[1] / 2, HC[1] / 2)
        for k in (-1, 1):
            w = w.union(cq.Workplane("YZ").circle(HC_GOZ_D / 2).extrude(HC_GOZ_H).translate((-HC_GOZ_H, k * HC_GOZ_ARA / 2, 0)))
        w = w.union(kutu(-HC_GOZ_H - 4.5, -HC_GOZ_H - HC[2], -5.2, 5.2, -HC[1] / 2 - 14, -HC[1] / 2 + 3))      # pinler + jumper ucu (aşağı)
        b["HC-SR04 " + ad] = sensor_cercevesi(s, w)
    zt = Z3 + PL
    b["ESP32"] = kutu(-47, 6, -46.5, -17.5, zt, zt + 14)
    b["TB6612"] = kutu(-35, -14, 14, 35, zt, zt + 12)
    b["MP1584"] = kutu(-9, 14, 15, 33, zt, zt + 6)
    b["MPU6050"] = kutu(-34, -13, -9, 7, zt, zt + 4)
    return b


def main():
    P = dict(alt_plaka=alt_plaka(), orta_plaka=orta_plaka(), ust_plaka=ust_plaka()); B = bilesenler()
    H = {**P, **B}; ad = list(H); kotu = 0
    for i, a in enumerate(ad):
        assert len(H[a].solids().vals()) == 1, f"{a} tek parça değil: {len(H[a].solids().vals())}"
        for c in ad[i + 1:]:
            v = H[a].intersect(H[c]).val().Volume() if H[a].intersect(H[c]).solids().size() else 0
            if v > 0.05:
                kotu += 1; print(f"ÇAKIŞMA {a} / {c}: {v:.1f} mm3")
    bb = [h.val().BoundingBox() for h in H.values()]
    x0, x1 = min(b.xmin for b in bb), max(b.xmax for b in bb); y1 = max(b.ymax for b in bb); z1 = max(b.zmax for b in bb)
    print(f"dış ölçü: x {x0:.1f}..{x1:.1f}, y ±{y1:.1f}, yükseklik {z1:.1f} mm; yerden yükseklik {Z1:.1f}; sensör yüksekliği {SENSOR_Z:.1f}; iz {2 * (Y_IC + 1 + TEKER_W / 2):.0f}")
    print("PLA (dolu, 1,24 g/cm3):", {k: f"{v.val().Volume() * 1.24e-3:.0f} g" for k, v in P.items()})
    dok = dict(alt_plaka=P["alt_plaka"].translate((0, 0, -Z1)), orta_plaka=P["orta_plaka"].translate((0, 0, -Z2)),
               ust_plaka=P["ust_plaka"].rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, Z3 + PL)), deneme_parcasi=deneme_parcasi())
    for k, v in dok.items():
        bb = v.val().BoundingBox(); assert abs(bb.zmin) < 1e-6 and len(v.solids().vals()) == 1, k
        cq.exporters.export(v, os.path.join(BURADA, k + ".stl"), tolerance=0.05, angularTolerance=0.2)
        print(f"{k}.stl  {bb.xlen:.0f} x {bb.ylen:.0f} x {bb.zlen:.0f} mm")
    m = cq.Assembly()
    for k, v in H.items():
        m.add(v, name=k.replace(" ", "_").replace(",", "_"), color=cq.Color(0.95, 0.6, 0.2) if k in P else cq.Color(0.5, 0.55, 0.6))
    m.export(os.path.join(BURADA, "govde.step")); gorunum(P, B)
    if kotu:
        raise SystemExit(f"{kotu} çakışma var")
    print("çakışma yok")


def gorunum(P, B):
    import vtk
    hx = lambda c: tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    renk = lambda k: "#f0a040" if k in P else "#3a3a3a" if k.startswith("teker") else "#b4bcc4" if k.startswith(("motor", "aral")) else \
        "#3a8f5a" if k in ("ESP32", "TB6612", "MP1584", "MPU6050") else "#2f6fb0" if k == "pil" else "#58a0d8"
    pen = vtk.vtkRenderWindow(); pen.SetOffScreenRendering(1); pen.SetSize(1500, 1100); pen.SetMultiSamples(8)
    bak = [((1, -.75, .55), (0, 0, 1)), ((-1, .75, .55), (0, 0, 1)), ((0, 0, 1), (1, 0, 0)), ((0, -1, 0), (0, 0, 1))]
    for i, (yon, ust) in enumerate(bak):
        ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1); ren.SetViewport((i % 2) / 2, .5 - (i // 2) / 2, (i % 2 + 1) / 2, 1 - (i // 2) / 2)
        for k, w in {**P, **B}.items():
            v, f = w.val().tessellate(0.1, 0.2); pts = vtk.vtkPoints(); hu = vtk.vtkCellArray()
            for q in v:
                pts.InsertNextPoint(*q.toTuple())
            for t in f:
                hu.InsertNextCell(3, t)
            pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(hu)
            kenar = vtk.vtkFeatureEdges(); kenar.SetInputData(pd); kenar.BoundaryEdgesOff(); kenar.ManifoldEdgesOff(); kenar.NonManifoldEdgesOff(); kenar.SetFeatureAngle(35); kenar.ColoringOff()
            tem = vtk.vtkCleanPolyData(); tem.SetInputData(pd); kenar.SetInputConnection(tem.GetOutputPort())
            for kaynak, c, kal in ((pd, renk(k), 1), (kenar, "#202020", 1.2)):
                m = vtk.vtkPolyDataMapper(); m.SetInputData(kaynak) if kaynak is pd else m.SetInputConnection(kaynak.GetOutputPort())
                a = vtk.vtkActor(); a.SetMapper(m); a.GetProperty().SetColor(hx(c)); a.GetProperty().SetLineWidth(kal); a.GetProperty().SetAmbient(.35); a.GetProperty().SetDiffuse(.7); ren.AddActor(a)
        kam = ren.GetActiveCamera(); kam.ParallelProjectionOn(); kam.SetFocalPoint(0, 0, 40); kam.SetPosition(*(500 * y + o for y, o in zip(yon, (0, 0, 40)))); kam.SetViewUp(*ust)
        ren.ResetCamera(); kam.Zoom(1.3); pen.AddRenderer(ren)
    pen.Render()
    g = vtk.vtkWindowToImageFilter(); g.SetInput(pen); g.ReadFrontBufferOff(); g.Update()
    y = vtk.vtkPNGWriter(); y.SetFileName(os.path.join(BURADA, "gorunum.png")); y.SetInputConnection(g.GetOutputPort()); y.Write()


if __name__ == "__main__":
    main()
