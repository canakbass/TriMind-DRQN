"""src/ ve tests/ klasörlerini tek bir Kaggle betiğine gömüp çalıştırır.

Örnek:
  python3 tools/kaggle_job.py deneme --cmd "python -m engel.train --steps 60000 --out out/d" --push --wait
  python3 tools/kaggle_job.py egitim1 --parallel --cmd "..." --cmd "..." --push
  python3 tools/kaggle_job.py egitim1 --wait     # sonradan bekle + çıktıyı indir
Çıktı: kaggle/jobs/<ad>/cikti/
"""
import argparse, base64, io, json, os, subprocess, sys, tarfile, time, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def _kaggle_user():
    """Kaggle kullanıcı adı: KAGGLE_USERNAME ya da ~/.kaggle/kaggle.json."""
    u = os.environ.get("KAGGLE_USERNAME")
    if not u:
        try:
            u = json.load(open(os.path.expanduser("~/.kaggle/kaggle.json")))["username"]
        except (OSError, KeyError, ValueError):
            u = None
    return u


USER = _kaggle_user()

RUNNER = r'''# Otomatik üretildi: tools/kaggle_job.py
import base64, io, os, subprocess, sys, tarfile, time
B64 = "{b64}"
CMDS = {cmds!r}
PARALLEL = {parallel!r}
W = "/kaggle/working"
tarfile.open(fileobj=io.BytesIO(base64.b64decode(B64))).extractall(W + "/kod")
env = dict(os.environ, PYTHONPATH=W + "/kod", PYTHONUNBUFFERED="1")
os.chdir(W)
t0 = time.time()
if PARALLEL:
    procs = [subprocess.Popen(c, shell=True, env=env) for c in CMDS]
    codes = [p.wait() for p in procs]
else:
    codes = []
    for c in CMDS:
        print("$", c, flush=True)
        codes.append(subprocess.run(c, shell=True, env=env).returncode)
print("CIKIS KODLARI", codes, f"toplam {{time.time()-t0:.0f}} sn", flush=True)
import shutil; shutil.rmtree(W + "/kod", ignore_errors=True)
if any(codes):
    sys.exit(1)
'''


def bundle():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        temiz = lambda ti: None if "__pycache__" in ti.name else ti
        tf.add(os.path.join(ROOT, "src", "engel"), arcname="engel", filter=temiz)
        tf.add(os.path.join(ROOT, "tests"), arcname="tests", filter=temiz)
    return base64.b64encode(buf.getvalue()).decode()


def sh(args, timeout=300):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "zaman asimi")


def indir(slug, out, desen, deneme=8):
    """Çıktıyı indir; bağlantı koparsa kaldığı yerden yeniden dene. Tamamlanamazsa hata ver."""
    os.makedirs(out, exist_ok=True)
    for k in range(deneme):
        r = sh(["kaggle", "kernels", "output", slug, "-p", out, "--page-size", "200", "--file-pattern", desen], timeout=600)
        if r.returncode == 0:
            return
        print(f"indirme koptu ({k + 1}/{deneme}):", (r.stdout + r.stderr).strip().splitlines()[-1][:200], flush=True)
        time.sleep(5 * (k + 1))
    raise SystemExit(f"{slug}: çıktı eksik indi")


def wait_and_fetch(slug, d, desen=".*"):
    while True:
        r = sh(["kaggle", "kernels", "status", slug])
        s = r.stdout.strip().splitlines()
        s = s[-1] if s else ("HATA: " + (r.stderr.strip().splitlines() or ["?"])[-1])[:200]
        if any(k in s for k in ("COMPLETE", "ERROR", "CANCEL")):
            print(s, flush=True); break
        print(time.strftime("%H:%M:%S"), s or "(durum alinamadi)", flush=True)
        time.sleep(30)
    out = os.path.join(d, "cikti")
    indir(slug, out, desen)
    for f in glob.glob(os.path.join(out, "*.log")):
        try:
            text = "".join(e.get("data", "") for e in json.load(open(f)))
        except Exception:
            text = open(f).read()
        open(os.path.join(out, "log.txt"), "w").write(text)
        lines = [l for l in text.splitlines() if "SyntaxWarning" not in l and "re.sub(" not in l
                 and "NbConvertApp" not in l and "\\_" not in l]
        print("\n".join(lines[-60:]))
    print("çıktı klasörü:", out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--cmd", action="append", default=[])
    p.add_argument("--parallel", action="store_true")
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--push", action="store_true")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--source", action="append", default=[], help="girdi olarak bağlanacak kernel (kullanici/slug)")
    p.add_argument("--desen", default=".*", help="yalnız bu düzenli ifadeye uyan çıktılar insin")
    a = p.parse_args()
    if not USER:
        raise SystemExit("Kaggle kullanıcı adı yok: KAGGLE_USERNAME ayarla ya da ~/.kaggle/kaggle.json oluştur")
    title = f"engel-{a.name.replace('_', '-')}"
    slug = f"{USER}/{title}"
    d = os.path.join(ROOT, "kaggle", "jobs", a.name)
    if a.cmd:
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "run.py"), "w").write(RUNNER.format(b64=bundle(), cmds=a.cmd, parallel=a.parallel))
        json.dump({"id": slug, "title": title, "code_file": "run.py", "language": "python",
                   "kernel_type": "script", "is_private": True, "enable_gpu": a.gpu,
                   "enable_internet": False, "dataset_sources": [], "competition_sources": [],
                   "kernel_sources": a.source}, open(os.path.join(d, "kernel-metadata.json"), "w"), indent=1)
        open(os.path.join(d, "komutlar.txt"), "w").write("\n".join(a.cmd) + "\n")
    if a.push:
        r = sh(["kaggle", "kernels", "push", "-p", d])
        print((r.stdout + r.stderr).strip().splitlines()[-1])
        time.sleep(15)
    if a.wait:
        wait_and_fetch(slug, d, a.desen)


if __name__ == "__main__":
    main()
