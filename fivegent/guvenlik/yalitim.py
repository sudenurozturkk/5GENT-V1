"""Yalıtılmış yürütme: modelin ÜRETTİĞİ kod (harness, yama, Go fuzz testi) ve onu derleyen araçlar bu katmandan geçer.

Neden (öz denetim, 27 Kasım 2026): hedef kaynak kod güvenilmez veridir; içindeki bir yorumla yapılan istem enjeksiyonu
modele zararlı bir harness yazdırabilir. Yalıtım öncesinde böyle bir harness (sahte anahtarla ölçüldü) ortamdaki model
anahtarını okuyabiliyor, dış ağa bağlanabiliyor ve kum havuzu dışına yazabiliyordu.

Katmanlar:
  1. Temiz ortam: yalnız beyaz listedeki değişkenler; adı gizli bir şeye benzeyen (ANAHTAR, KEY, TOKEN, SECRET…) her
     değişken ve FIVEGENT_ önekli her değişken atılır.
  2. bubblewrap (varsa): kök dosya sistemi SALT OKUNUR; /tmp, /root, /home, /run boş tmpfs; yalnız çalışma dizini yazılabilir;
     hedef kaynak ve derleme ağacı salt okunur bağlanır; ağ, süreç, IPC ve UTS ad alanları ayrı (dış ağ yok, başka süreçlerin
     /proc/<pid>/environ'u görünmez); ebeveyn ölürse ölür.
  3. bubblewrap yoksa: `unshare -n` (ağsız) + temiz ortam — "kısmi" yalıtım; dosya sistemi yalıtımı YOK (açıkça raporlanır).
  4. Kaynak sınırı: çekirdek dökümü yok, tek dosya boyutu sınırlı.
  5. Çıktı maskeleme (ikinci savunma hattı): araç çıktısı modele ya da kayda gitmeden önce ortamdaki gizli değerler
     "[GİZLİ]" ile değiştirilir.
Seviye: "tam" (bwrap) | "kismi" (unshare) | "yok".

Politika (fail-closed, 8 Aralık 2026): varsayılan olarak yalnız "tam" yalıtımda çalışılır. Makinede bubblewrap yoksa ya da
kullanıcı ad alanı açılamıyorsa model üretimli kod ÇALIŞTIRILMAZ (YalitimYok). Daha zayıf seviye yalnız açık izinle:
  FIVEGENT_YALITIM=kismi   → "kismi" kabul edilir (ağ yok, dosya sistemi yalıtımı YOK); her çalıştırmada uyarı basılır.
  FIVEGENT_YALITIM=kapali  → yalıtımsız çalışılır; yalnız güvenilen hedefle ve bilerek. Uyarı basılır.
İzin, makinenin sağlayabildiğinden güçlü yalıtımı ASLA düşürmez: bwrap varsa yine "tam" kullanılır.
"""
import os
import re
import resource
import shutil
import subprocess
import sys

GIZLI_AD = re.compile(r"(ANAHTAR|SIFRE|KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH|COOKIE|SESSION)", re.I)
IZINLI = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ", "ASAN_OPTIONS", "UBSAN_OPTIONS", "LSAN_OPTIONS", "MSAN_OPTIONS",
          "LD_LIBRARY_PATH", "CC", "CXX", "GOROOT", "GOPATH", "GOMODCACHE", "GOCACHE", "GOFLAGS", "CGO_ENABLED", "GOTOOLCHAIN",
          "GOPROXY", "GONOSUMDB", "GONOSUMCHECK", "GOOS", "GOARCH", "GOTMPDIR"}
ONEKLER = ("FIVEGENT_",)
DOSYA_SINIRI = 2 * 1024 ** 3


def gizli_mi(ad):
    return bool(GIZLI_AD.search(ad)) or ad.startswith(ONEKLER) and not ad.endswith(("_AD", "_UC"))


def temiz_ortam(ek=None, ev=None):
    """Beyaz listeli ortam + ek. Ek içinde bile gizli görünen ad varsa atılır."""
    env = {k: v for k, v in os.environ.items() if k in IZINLI and not gizli_mi(k)}
    for k, v in (ek or {}).items():
        if not gizli_mi(k) and not k.startswith(ONEKLER):
            env[k] = str(v)
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    if ev:
        env["HOME"] = ev
        env.setdefault("TMPDIR", ev)
    return env


def gizli_degerler():
    """Maskelenecek değerler: adı gizli görünen ve en az 8 karakter olan ortam değerleri."""
    return sorted({v for k, v in os.environ.items() if v and len(v) >= 8 and (GIZLI_AD.search(k) or
                   (k.startswith(ONEKLER) and "ANAHTAR" in k))}, key=len, reverse=True)


def maskele(metin):
    if not isinstance(metin, str) or not metin:
        return metin
    for v in gizli_degerler():
        if v in metin:
            metin = metin.replace(v, "[GİZLİ]")
    return metin


def _sinirlar():
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (DOSYA_SINIRI, DOSYA_SINIRI))
    except (ValueError, OSError):
        pass


class YalitimYok(RuntimeError):
    pass


_SEVIYE = None
SIRA = {"yok": 0, "kismi": 1, "tam": 2}
_UYARILDI: set[str] = set()


def gerekli_seviye():
    """Politikanın kabul ettiği en düşük seviye. Varsayılan "tam"; yalnız FIVEGENT_YALITIM ile açıkça düşürülür."""
    v = os.environ.get("FIVEGENT_YALITIM", "").strip().lower()
    if v == "kapali":
        return "yok"
    if v == "kismi":
        return "kismi"
    if v not in ("", "tam"):
        raise ValueError("FIVEGENT_YALITIM yalnız tam, kismi ya da kapali olabilir: %r" % v[:20])
    return "tam"


def _uyar(seviye):
    if seviye != "tam" and seviye not in _UYARILDI:
        _UYARILDI.add(seviye)
        print("UYARI: model üretimli kod '%s' yalıtımla çalışıyor (FIVEGENT_YALITIM=%s). %s" % (
            seviye, os.environ.get("FIVEGENT_YALITIM", ""),
            "Dosya sistemi yalıtımı YOK." if seviye == "kismi" else "Hiçbir yalıtım YOK."), file=sys.stderr)


def politika_denetle(seviye):
    """Seviye politikanın altındaysa YalitimYok fırlatır; izinli düşük seviyede bir kez uyarır."""
    gerekli = gerekli_seviye()
    if SIRA[seviye] < SIRA[gerekli]:
        raise YalitimYok(
            "model üretimli kod çalıştırılmadı: bu makinede yalıtım seviyesi '%s', gereken '%s'. "
            "Tam yalıtım için bubblewrap kurun (apt-get install -y bubblewrap) ve kullanıcı ad alanlarına izin verin "
            "(Docker'da: --security-opt seccomp=unconfined --security-opt apparmor=unconfined). Bilerek daha zayıf "
            "yalıtım için: FIVEGENT_YALITIM=kismi (ağsız, dosya sistemi açık) ya da FIVEGENT_YALITIM=kapali." % (seviye, gerekli))
    _uyar(seviye)


_AGSIZ = False


def agsiz_onek():
    """Ağsız ad alanı için önek. root'ta `unshare -n`; root olmayan kullanıcıda kullanıcı ad alanıyla `unshare -rn`
    (ikisi de olmazsa None). Bir kez sınanır."""
    global _AGSIZ
    if _AGSIZ is not False:
        return _AGSIZ
    _AGSIZ = None
    if shutil.which("unshare"):
        for onek in (["unshare", "-n", "--"], ["unshare", "-rn", "--"]):
            if subprocess.run(onek + ["true"], capture_output=True).returncode == 0:
                _AGSIZ = onek
                break
    return _AGSIZ


def kullanilabilir_seviye():
    """Bu makinede kurulabilen en güçlü yalıtım (bir kez sınanır)."""
    global _SEVIYE
    if _SEVIYE is not None:
        return _SEVIYE
    if shutil.which("bwrap"):
        r = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-net",
                            "--unshare-pid", "--die-with-parent", "--", "true"], capture_output=True)
        if r.returncode == 0:
            _SEVIYE = "tam"
            return _SEVIYE
    if agsiz_onek():
        _SEVIYE = "kismi"
        return _SEVIYE
    _SEVIYE = "yok"
    return _SEVIYE


class Yalitim:
    """yazilabilir: yazılabilir bağlanacak dizinler (çalışma dizini); okunur: /tmp, /root, /home altında olup salt okunur
    görünmesi gereken dizinler (hedef kaynak, derleme ağacı, Go modül önbelleği)."""

    def __init__(self, yazilabilir, okunur=(), ag=False):
        self.yazilabilir = [os.path.realpath(p) for p in yazilabilir if p]
        self.okunur = [os.path.realpath(p) for p in okunur if p and os.path.exists(p)]
        self.ag = ag
        self.seviye = kullanilabilir_seviye()
        politika_denetle(self.seviye)

    def sar(self, komut, cwd=None, yazilabilir=None):
        """yazilabilir verilirse bu çağrıda yalnız o dizinler yazılabilir; varsayılan yazılabilirler SALT OKUNUR bağlanır
        (ör. harness çalışırken yalnız kendi derlemi yazılabilir: başka harness/yama ikililerine dokunamaz)."""
        if self.seviye == "tam":
            a = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
            for t in ("/tmp", "/root", "/home", "/run", "/var/tmp"):
                if os.path.isdir(t):
                    a += ["--tmpfs", t]
            for p in sorted(self.okunur, key=len):
                a += ["--ro-bind", p, p]
            if yazilabilir is None:
                for p in sorted(self.yazilabilir, key=len):
                    os.makedirs(p, exist_ok=True)
                    a += ["--bind", p, p]
            else:
                for p in sorted(self.yazilabilir, key=len):
                    a += ["--ro-bind", p, p]
                for p in sorted((os.path.realpath(x) for x in yazilabilir), key=len):
                    os.makedirs(p, exist_ok=True)
                    a += ["--bind", p, p]
            a += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--die-with-parent", "--new-session"]
            if not self.ag:
                a += ["--unshare-net"]
            if cwd:
                a += ["--chdir", os.path.realpath(cwd)]
            return a + ["--"] + list(komut)
        if self.seviye == "kismi" and not self.ag:
            return list(agsiz_onek() or []) + list(komut)
        return list(komut)

    def popen(self, komut, env_ek=None, cwd=None, yazilabilir=None, **kw):
        ev = (yazilabilir or self.yazilabilir or [None])[0]
        return subprocess.Popen(self.sar(komut, cwd, yazilabilir), env=temiz_ortam(env_ek, ev), cwd=cwd, preexec_fn=_sinirlar, **kw)

    def run(self, komut, env_ek=None, cwd=None, **kw):
        ev = self.yazilabilir[0] if self.yazilabilir else None
        return subprocess.run(self.sar(komut, cwd), env=temiz_ortam(env_ek, ev), cwd=cwd, preexec_fn=_sinirlar, **kw)


def kismi_run(komut, **kw):
    """Eski deney betikleri için: temiz ortam + ağsız ad alanı (dosya sistemi yalıtımı yok). subprocess.run ile aynı imza."""
    env_ek = kw.pop("env", None)
    # Bu yol yalnız ağsız ad alanı sağlar; tam yalıtımlı makinede de dosya sistemi açıktır. Ağ bile kurulamıyorsa
    # yalnız FIVEGENT_YALITIM=kapali ile çalışılır.
    onek = agsiz_onek()
    if onek is None and gerekli_seviye() != "yok":
        politika_denetle("yok")
    k = list(onek) + list(komut) if onek else list(komut)
    if kw.get("shell"):
        k = list(onek) + ["sh", "-c", komut] if onek else komut
        kw.pop("shell")
        if not onek:
            kw["shell"] = True
    return subprocess.run(k, env=temiz_ortam(env_ek), preexec_fn=_sinirlar, **kw)


def ozet(yol):
    """Dosyanın SHA-256 özeti (bütünlük denetimi için)."""
    import hashlib
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def uc_dogrula(uc):
    """Model uç noktası politikası (geriye uyum için burada; asıl denetim model_uc.uc_dogrula'da): yalnız https, şifresiz http
    yalnız yerel; FIVEGENT_MODEL_IZINLI_UCLAR ayarlıysa yalnız o ana makineler. file://, ftp:// vb. reddedilir (bandit B310)."""
    import importlib
    try:
        model_uc = importlib.import_module("model_uc")
    except ImportError:
        model_uc = importlib.import_module("fivegent.guvenlik.model_uc")
    return model_uc.uc_dogrula(uc)
