#!/usr/bin/env python3
"""5GENT arayüz sunucusu: koşumları başlatma, izleme ve kanıt zincirini inceleme.

Yalnız Python standart kütüphanesi; dış CDN yok (operatörün kapalı ağında çalışır).
Güvenlik:
  * Varsayılan bağlama 127.0.0.1. İlk giriş, açılışta basılan tek seferlik ERİŞİM ANAHTARI ister;
    sonra HttpOnly/SameSite=Strict çerez. Değişiklik yapan istekler (POST) ayrıca X-5gent-Istek başlığı ister.
  * Model anahtarı (FIVEGENT_MODEL_ANAHTAR) tarayıcıya ASLA gitmez; model listesini sunucu çeker.
  * Dosya erişimi yalnız kayıtlı koşum dizininde, yalnız harness/ ve yama/ altındaki metin dosyaları.
    Çökme girdileri (cokme/, girdiler/) arayüzden sunulmaz.
Kullanım:
  python3 fivegent/arayuz/sunucu.py [--port 8790] [--kok /tmp] [--bagla 127.0.0.1]
"""
import argparse
import glob
import hashlib
import hmac
import http.server
import json
import os
import sys as _sys_u
_sys_u.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
from yalitim import uc_dogrula  # noqa: E402
import model_uc  # noqa: E402
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

DEPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STATIK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "statik")
PROFILLER = os.path.join(DEPO, "fivegent", "ajan", "profiller")
KIYAS_TABLO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kiyas", "sonuclar.json")
TIPLER = os.path.join(DEPO, "fivegent", "ajan", "tipler")
ISARETLER = ("kapsam.json", "pano.jsonl", "durum.json", "kayit.jsonl", "varyant.json", "canli.json")
BILINEN_MODELLER = ["glm-5.3", "deepseek-v4.1-flash", "qwen3.8-flash-next", "gemma-4-31b", "qwen3-vl-30b"]


class Durum:
    def __init__(self, kok, veri):
        self.kok = [os.path.realpath(k) for k in kok]
        self.veri = veri
        os.makedirs(veri, exist_ok=True)
        self.kayit_yolu = os.path.join(veri, "kosumlar.json")
        self.kilit = threading.Lock()
        self.anahtar = secrets.token_urlsafe(18)
        self.oturum = secrets.token_urlsafe(32)
        self.model_onbellek = (0, None)
        self.surecler = {}

    # ---------------------------------------------------------------- koşum kaydı
    def _kayit(self):
        try:
            return json.load(open(self.kayit_yolu))
        except (OSError, ValueError):
            return {}

    def _kayit_yaz(self, k):
        json.dump(k, open(self.kayit_yolu, "w"), ensure_ascii=False, indent=1)

    @staticmethod
    def kimlik(dizin):
        return hashlib.sha1(os.path.realpath(dizin).encode()).hexdigest()[:10]

    def kosum_dizinleri(self):
        """Arayüzden başlatılanlar + kök dizinlerde bulunan (en çok 1 düzey) koşum dizinleri."""
        dz = {}
        for kid, m in self._kayit().items():
            if os.path.isdir(m["dizin"]):
                dz[kid] = m
        for kok in self.kok:
            for d in glob.glob(os.path.join(kok, "*")):
                if os.path.isdir(d) and any(os.path.exists(os.path.join(d, i)) for i in ISARETLER):
                    kid = self.kimlik(d)
                    if kid not in dz:
                        dz[kid] = {"dizin": os.path.realpath(d), "kaynak": "kesif"}
        return dz

    def dizin(self, kid):
        m = self.kosum_dizinleri().get(kid)
        if not m:
            raise KeyError(kid)
        return m["dizin"], m

    # ---------------------------------------------------------------- süreç durumu
    @staticmethod
    def calisiyor_mu(dizin, pid=None):
        if pid:
            try:
                os.kill(pid, 0)
                durum = open("/proc/%d/stat" % pid).read().split()[2]
                return durum != "Z"
            except (OSError, IndexError):
                return False
        for p in glob.glob("/proc/[0-9]*/cmdline"):
            try:
                c = open(p, "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
            except OSError:
                continue
            if ("fivegent/ajan/" in c or "fivegent/lab/" in c) and (" " + dizin + " ") in (" " + c + " "):
                return True
        return False

    # ---------------------------------------------------------------- okuma yardımcıları
    @staticmethod
    def _json(yol, varsayilan=None):
        try:
            return json.load(open(yol))
        except (OSError, ValueError):
            return varsayilan

    @staticmethod
    def _jsonl(yol, en_cok=None):
        if not os.path.exists(yol):
            return []
        satirlar = open(yol, errors="replace").read().splitlines()
        if en_cok:
            satirlar = satirlar[-en_cok:]
        out = []
        for l in satirlar:
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
        return out

    def tur(self, d, kayit=None):
        if os.path.exists(os.path.join(d, "varyant.json")) or os.path.exists(os.path.join(d, "yamalar.json")):
            return "varyant"
        if os.path.exists(os.path.join(d, "canli.json")):
            return "canli-lab"
        if os.path.exists(os.path.join(d, "kapsam.json")) or os.path.exists(os.path.join(d, "envanter.json")):
            return "tarama"
        if kayit and any(e.get("rol") == "triajci" for e in kayit[:400]):
            return "tarama"
        if os.path.exists(os.path.join(d, "pano.jsonl")):
            return "operasyon"
        return "ajan"

    def bulgular(self, d):
        """Tüm koşum türlerinden bulguları ortak biçimde toplar."""
        out = []
        ds = self._json(os.path.join(d, "durum.json"), {}) or {}
        for islev, k in (ds.get("islevler") or {}).items():
            for b in k.get("bulgular", []) or []:
                out.append(dict(b, islev=b.get("islev", islev)))
        # varyant analizi: kanıt hattına giren adaylar (kardeş desen) birer bulgu kartıdır
        for y in self._json(os.path.join(d, "varyant.json"), []) or []:
            for a in y.get("adaylar") or []:
                k = a.get("kanit")
                if not k:
                    continue
                out.append({"islev": a.get("islev"), "sonuc": k.get("sonuc") or "sonucsuz", "tesadufi": k.get("tesadufi"),
                            "hipotez": {"aciklama": a.get("benzerlik"), "satir": a.get("satir"), "tur": a.get("tur"),
                                        "guven": a.get("guven")},
                            "asamalar": k.get("kapilar") or [], "kaynak_yama": (y.get("yama") or {}).get("hash"),
                            "yama": {"fark": k["yama"], "Y1": True, "Y2": True} if k.get("yama") else None})
        # canlı lab: kapılara giren diziler
        cl = self._json(os.path.join(d, "canli.json"), {}) or {}
        for b in cl.get("bulgular") or []:
            s = b.get("siniflandirma") or {}
            out.append({"islev": s.get("suclu_cerceve") or b.get("dizi_id"), "sonuc": b.get("sonuc"),
                        "hipotez": {"aciklama": "Canlı dizi %s (%s) — %s" % (b.get("dizi_id"), b.get("odak"), s.get("kaynak_konum") or b.get("durum")),
                                    "tur": b.get("sinif")},
                        "asamalar": b.get("asamalar") or [], "kanit": {"asan_ozeti": "\n".join(s.get("cerceveler") or [])}})
        op = self._json(os.path.join(d, "operasyon.json"), {}) or {}
        gorulen = {(b.get("islev"), json.dumps(b.get("hipotez"), sort_keys=True)) for b in out}
        for b in op.get("bulgular", []) or []:
            if (b.get("islev"), json.dumps(b.get("hipotez"), sort_keys=True)) not in gorulen:
                out.append(b)
        return out

    @staticmethod
    def sonuc_sinifi(s):
        s = str(s or "")
        if s == "dogrulandi-yamalandi":
            return "yamalandi"
        if s.startswith("dogrulandi"):
            return "dogrulandi"
        if "yanlis-alarm" in s or s in ("harness-hatasi", "kanitsiz-iddia"):
            return "elendi"
        if "belirsiz" in s:
            return "belirsiz"
        return "kanitlanamadi"

    def ozet(self, kid, d, m):
        meta = self._json(os.path.join(d, "arayuz_meta.json"), {}) or {}
        kayit = self._jsonl(os.path.join(d, "kayit.jsonl"))
        bas = next((e for e in kayit if e.get("olay") in ("kosum_basla", "operasyon_basla")), None)
        bulgu = self.bulgular(d)
        say = {}
        for b in bulgu:
            c = self.sonuc_sinifi(b.get("sonuc"))
            say[c] = say.get(c, 0) + 1
        kul = self._json(os.path.join(d, "kullanim.json"), {}) or {}
        token = sum((u.get("girdi", 0) + u.get("cikti", 0)) for u in kul.values() if isinstance(u, dict))
        kapsam = self._json(os.path.join(d, "kapsam.json"), {}) or {}
        return {"id": kid, "dizin": d, "ad": os.path.basename(d), "tur": meta.get("tur") or (bas or {}).get("tur") or self.tur(d, kayit),
                "profil": meta.get("profil") or (bas or {}).get("profil"),
                "calisiyor": self.calisiyor_mu(d, m.get("pid")),
                "baslangic": meta.get("baslangic") or (kayit[0]["zaman"] if kayit else os.path.getmtime(d)),
                "son_olay": kayit[-1]["zaman"] if kayit else os.path.getmtime(d),
                "olay_sayisi": len(kayit), "bulgu": say, "bulgu_toplam": len(bulgu), "token": token,
                "kapsam_islev": len(kapsam), "kaynak": m.get("kaynak", "arayuz")}

    # ---------------------------------------------------------------- modeller
    def modeller(self):
        t, liste = self.model_onbellek
        if liste and time.time() - t < 600:
            return liste
        uc = os.environ.get("FIVEGENT_MODEL_UC", "")
        anahtar = os.environ.get("FIVEGENT_MODEL_ANAHTAR", "")
        liste = None
        if uc and anahtar:
            try:
                r = urllib.request.Request(uc_dogrula(uc.rsplit("/chat/completions", 1)[0] + "/models"))
                r.add_header("Authorization", "Bearer " + anahtar)
                d = json.loads(model_uc.ACICI.open(r, timeout=8).read(model_uc.YANIT_SINIRI))
                liste = [{"id": x["id"], "gorev": x.get("task")} for x in d.get("data", [])
                         if x.get("task") in (None, "chat")]
            except Exception:
                liste = None
        if not liste:
            liste = [{"id": m, "gorev": "chat", "not": "çevrimdışı liste"} for m in BILINEN_MODELLER]
        self.model_onbellek = (time.time(), liste)
        return liste

    # ---------------------------------------------------------------- başlatma
    def baslat(self, istek):
        tur = istek.get("tur")
        profil = os.path.basename(istek.get("profil") or "open5gs.json")
        profil_yolu = os.path.join(PROFILLER, profil)
        if not os.path.exists(profil_yolu):
            raise ValueError("profil yok")
        ad = re.sub(r"[^\w-]", "_", istek.get("ad") or "")[:40] or time.strftime("%m%d_%H%M%S")
        d = os.path.join(self.veri, "kosumlar", "%s_%s" % (tur, ad))
        if os.path.exists(d):
            raise ValueError("bu adla koşum var: %s" % ad)
        os.makedirs(d)

        def say(k, vars_, en_az=0, en_cok=10 ** 9):
            v = int(istek.get(k, vars_))
            return str(max(en_az, min(en_cok, v)))

        def model(k):
            v = (istek.get(k) or "").strip()
            if v and not re.fullmatch(r"[\w.\-/]{1,80}", v):
                raise ValueError("geçersiz model adı")
            return v

        py = sys.executable
        ortak = ["--profil", profil_yolu, "--calisma", d, "--butce-token", say("butce_token", 3000000, 0, 50000000)]
        yedek = model("yedek_model")
        if yedek:
            ortak += ["--yedek-model", yedek]
        if tur == "tarama":
            komut = [py, os.path.join(DEPO, "fivegent/ajan/tarama.py")] + ortak + [
                "--triaj", say("triaj", 20, 1, 500), "--derin", say("derin", 3, 0, 50), "--hipotez", say("hipotez", 3, 1, 10),
                "--derin-en-az", say("derin_en_az", 1, 0, 50)]
            esik = istek.get("derin_esik")
            if esik not in (None, ""):
                komut += ["--derin-esik", str(max(0.0, min(1.0, float(esik))))]
            for k, b in (("model", "--model"), ("model_triaj", "--model-triaj")):
                if model(k):
                    komut += [b, model(k)]
        elif tur == "operasyon":
            kapsam = (istek.get("kapsam") or "").strip()
            if not kapsam or len(kapsam) > 2000:
                raise ValueError("kapsam metni gerekli (en çok 2000 karakter)")
            komut = [py, os.path.join(DEPO, "fivegent/ajan/operasyon.py")] + ortak + [
                "--kapsam", kapsam, "--senaryo", say("senaryo", 3, 1, 8), "--kanit", say("kanit", 3, 1, 10)]
            for rol in ("lider", "kanitci", "denetci", "yamaci", "uzman_protokol", "uzman_bellek", "uzman_tamsayi", "uzman_durum"):
                if model("model_" + rol):
                    komut += ["--model-" + rol.replace("_", "-"), model("model_" + rol)]
        elif tur == "ajan":
            islevler = (istek.get("islevler") or "").strip()
            if not re.fullmatch(r"[\w.]+(,[\w.]+)*", islevler or "-"):
                raise ValueError("işlev listesi: virgülle ayrılmış adlar")
            komut = [py, os.path.join(DEPO, "fivegent/ajan/calistir.py")] + ortak + ["--islevler", islevler,
                                                                                   "--hipotez", say("hipotez", 3, 1, 10)]
            for rol in ("avci", "kanitci", "denetci", "yamaci"):
                if model("model_" + rol):
                    komut += ["--model-" + rol, model("model_" + rol)]
        elif tur == "varyant":
            since = (istek.get("since") or "2025-01-01").strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
                raise ValueError("since: YYYY-AA-GG")
            komut = [py, os.path.join(DEPO, "fivegent/ajan/varyant.py")] + ortak + [
                "--since", since, "--yama", say("yama", 8, 1, 60), "--kanit", say("kanit", 4, 0, 20)]
            for k, b in (("model", "--model"), ("model_denetci", "--model-denetci")):
                if model(k):
                    komut += [b, model(k)]
        elif tur == "canli":
            odak = ",".join(x for x in (istek.get("odak") or "kimlik,sinir,sira,ie").split(",")
                            if x in ("kimlik", "sinir", "sira", "ie", "assert"))
            if not odak:
                raise ValueError("odak: kimlik, sinir, sira, ie, assert")
            # her arayüz koşumu kendi yerel adres çiftini alır (aynı anda iki UPF çakışmasın)
            n = 100 + (int(hashlib.sha1(d.encode(), usedforsecurity=False).hexdigest(), 16) % 100)
            komut = [py, os.path.join(DEPO, "fivegent/lab/canli_operasyon.py")] + ortak + [
                "--odak", odak, "--adim-butcesi", say("adim_butcesi", 18, 6, 40),
                "--adres", "127.0.%d.7" % n, "--cp-adres", "127.0.%d.8" % n, "--metrik", str(20000 + n), "--tun", "ogstun%d" % (n % 100 + 10)]
            if model("model_denetci"):
                komut += ["--model-denetci", model("model_denetci")]
        else:
            raise ValueError("bilinmeyen koşum türü")
        ortam = dict(os.environ)
        if model("model_varsayilan"):
            ortam["FIVEGENT_MODEL_AD"] = model("model_varsayilan")
        log = open(os.path.join(d, "kosum.log"), "w")
        p = subprocess.Popen(komut, cwd=DEPO, stdout=log, stderr=subprocess.STDOUT, env=ortam, start_new_session=True)
        kid = self.kimlik(d)
        meta = {"tur": tur, "profil": profil.replace(".json", ""), "baslangic": time.time(), "pid": p.pid,
                "parametreler": {k: v for k, v in istek.items() if k != "kapsam"}, "kapsam": istek.get("kapsam")}
        json.dump(meta, open(os.path.join(d, "arayuz_meta.json"), "w"), ensure_ascii=False, indent=1)
        with self.kilit:
            k = self._kayit(); k[kid] = {"dizin": d, "pid": p.pid, "kaynak": "arayuz"}; self._kayit_yaz(k)
        self.surecler[kid] = p
        return kid

    def durdur(self, kid):
        d, m = self.dizin(kid)
        pid = m.get("pid")
        if not pid or not self.calisiyor_mu(d, pid):
            raise ValueError("çalışan arayüz süreci yok (yalnız arayüzden başlatılanlar durdurulabilir)")
        os.killpg(os.getpgid(pid), signal.SIGTERM)
        return True


DURUM = None


class Isleyici(http.server.BaseHTTPRequestHandler):
    server_version = "5GENT"

    def log_message(self, f, *a):
        pass

    # ---------------------------------------------------------------- yanıt yardımcıları
    def _gonder(self, kod, govde, tur="application/json; charset=utf-8", ek=None):
        if isinstance(govde, (dict, list)):
            govde = json.dumps(govde, ensure_ascii=False, default=str)
        if isinstance(govde, str):
            govde = govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        for k, v in (ek or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(govde)

    def _yetkili(self):
        c = self.headers.get("Cookie", "")
        m = re.search(r"fivegent_oturum=([\w-]+)", c)
        return bool(m) and hmac.compare_digest(m.group(1), DURUM.oturum)

    def _statik(self, ad):
        yol = os.path.realpath(os.path.join(STATIK, ad))
        if not yol.startswith(STATIK + os.sep) or not os.path.isfile(yol):
            return self._gonder(404, {"hata": "yok"})
        tur = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
               "css": "text/css; charset=utf-8", "svg": "image/svg+xml"}.get(yol.rsplit(".", 1)[-1], "application/octet-stream")
        return self._gonder(200, open(yol, "rb").read(), tur)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/giris":
            return self._statik("giris.html")
        if u.path.startswith("/statik/"):
            return self._statik(u.path[len("/statik/"):])
        if not self._yetkili():
            if u.path.startswith("/api/"):
                return self._gonder(401, {"hata": "oturum gerekli"})
            return self._gonder(302, b"", ek={"Location": "/giris"})
        if u.path in ("/", "/index.html"):
            return self._statik("index.html")
        try:
            return self._api_get(u.path, q)
        except KeyError:
            return self._gonder(404, {"hata": "koşum bulunamadı"})
        except Exception as e:     # beklenmeyen hata: ayrıntıyı sızdırma
            return self._gonder(500, {"hata": "sunucu hatası: %s" % type(e).__name__})

    def _api_get(self, yol, q):
        D = DURUM
        if yol == "/api/kosumlar":
            ks = [D.ozet(kid, m["dizin"], m) for kid, m in D.kosum_dizinleri().items()]
            return self._gonder(200, sorted(ks, key=lambda x: -float(x["son_olay"] or 0)))
        if yol == "/api/ozet":
            ks = [D.ozet(kid, m["dizin"], m) for kid, m in D.kosum_dizinleri().items()]
            top = {"kosum": len(ks), "calisan": sum(k["calisiyor"] for k in ks), "token": sum(k["token"] for k in ks),
                   "bulgu": {}, "tur": {}}
            for k in ks:
                top["tur"][k["tur"]] = top["tur"].get(k["tur"], 0) + 1
                for c, n in k["bulgu"].items():
                    top["bulgu"][c] = top["bulgu"].get(c, 0) + n
            return self._gonder(200, top)
        if yol == "/api/profiller":
            out = []
            for f in sorted(glob.glob(os.path.join(PROFILLER, "*.json"))):
                p = D._json(f, {}) or {}
                out.append({"dosya": os.path.basename(f), "ad": p.get("ad"), "dil": p.get("dil", "c"),
                            "aciklama": p.get("aciklama"), "giris_noktalari": p.get("giris_noktalari"),
                            "tipler": p.get("tipler", []), "hedef_dizinler": p.get("hedef_dizinler"),
                            "hazir": os.path.isdir(p.get("kaynak", "")) and os.path.isdir(p.get("insa", "")),
                            "derleme_tarifi": p.get("derleme_tarifi")})
            return self._gonder(200, out)
        if yol == "/api/tipler":
            return self._gonder(200, [D._json(f, {}) for f in sorted(glob.glob(os.path.join(TIPLER, "*.json")))])
        if yol == "/api/modeller":
            return self._gonder(200, D.modeller())
        if yol == "/api/kiyas":                    # 5GENT-Bench sonuç tablosu (PoC içermez; kiyas/tablo.py üretir)
            t = D._json(os.path.join(KIYAS_TABLO), None)
            return self._gonder(200, t or {"yok": True})
        m = re.fullmatch(r"/api/kosum/([0-9a-f]{10})(/[a-z]+)?", yol)
        if not m:
            return self._gonder(404, {"hata": "yok"})
        kid, alt = m.group(1), (m.group(2) or "")
        d, meta = D.dizin(kid)
        if alt == "":
            o = D.ozet(kid, d, meta)
            o["meta"] = D._json(os.path.join(d, "arayuz_meta.json"), {})
            o["kullanim"] = D._json(os.path.join(d, "kullanim.json"), {})
            o["operasyon"] = {k: v for k, v in (D._json(os.path.join(d, "operasyon.json"), {}) or {}).items() if k != "bulgular"}
            o["kapsam_md_var"] = os.path.exists(os.path.join(d, "kapsam.md"))
            return self._gonder(200, o)
        if alt == "/bulgular":
            return self._gonder(200, D.bulgular(d))
        if alt == "/kapsam":
            k = D._json(os.path.join(d, "kapsam.json"), None)
            if k is None:
                env = D._json(os.path.join(d, "envanter.json"), []) or []
                k = {a["islev"]: dict(a, asama="E: envanterde") for a in env}
            return self._gonder(200, list(k.values()))
        if alt == "/varyant":
            v = D._json(os.path.join(d, "varyant.json"), None)
            if v is None:
                v = [{"yama": y, "adaylar": [], "elenen": [], "bekliyor": True} for y in (D._json(os.path.join(d, "yamalar.json"), []) or [])]
            return self._gonder(200, v)
        if alt == "/canli":
            return self._gonder(200, D._json(os.path.join(d, "canli.json"), {}) or {})
        if alt == "/pano":
            return self._gonder(200, D._jsonl(os.path.join(d, "pano.jsonl")))
        if alt == "/kayit":
            olaylar = D._jsonl(os.path.join(d, "kayit.jsonl"), en_cok=int((q.get("son") or ["600"])[0]))
            return self._gonder(200, olaylar)
        if alt == "/gunluk":
            yol_ = os.path.join(d, "kosum.log")
            if not os.path.exists(yol_):
                return self._gonder(200, {"metin": "(bu koşum arayüzden başlatılmadı; günlük dosyası yok)"})
            with open(yol_, "rb") as f:
                f.seek(0, 2); boy = f.tell(); f.seek(max(0, boy - 60000))
                return self._gonder(200, {"metin": f.read().decode("utf-8", "replace")})
        if alt == "/dosya":
            goreli = (q.get("yol") or [""])[0]
            if not re.fullmatch(r"(harness/h\d{2}[\w]*(\.c|_test\.go)|yama/y\d{2}/[\w.\-]+\.(c|go))", goreli):
                return self._gonder(403, {"hata": "yalnız harness/ ve yama/ kaynak dosyaları"})
            tam = os.path.realpath(os.path.join(d, goreli))
            if not tam.startswith(os.path.realpath(d) + os.sep) or not os.path.isfile(tam):
                return self._gonder(404, {"hata": "yok"})
            return self._gonder(200, {"yol": goreli, "metin": open(tam, errors="replace").read()[:200000]})
        if alt == "/harnessler":
            hs = sorted(os.path.basename(x) for x in glob.glob(os.path.join(d, "harness", "h*")) if x.endswith((".c", "_test.go")))
            return self._gonder(200, hs)
        return self._gonder(404, {"hata": "yok"})

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 100000:
            return self._gonder(413, {"hata": "istek çok büyük"})
        try:
            govde = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._gonder(400, {"hata": "JSON değil"})
        if u.path == "/api/giris":
            if hmac.compare_digest(str(govde.get("anahtar", "")), DURUM.anahtar):
                return self._gonder(200, {"tamam": True}, ek={
                    "Set-Cookie": "fivegent_oturum=%s; HttpOnly; SameSite=Strict; Path=/" % DURUM.oturum})
            time.sleep(1)
            return self._gonder(403, {"hata": "erişim anahtarı yanlış"})
        if not self._yetkili() or self.headers.get("X-5gent-Istek") != "1":
            return self._gonder(401, {"hata": "oturum gerekli"})
        try:
            if u.path == "/api/kosum":
                return self._gonder(200, {"id": DURUM.baslat(govde)})
            m = re.fullmatch(r"/api/kosum/([0-9a-f]{10})/durdur", u.path)
            if m:
                return self._gonder(200, {"tamam": DURUM.durdur(m.group(1))})
        except (ValueError, KeyError) as e:
            return self._gonder(400, {"hata": str(e)})
        return self._gonder(404, {"hata": "yok"})


def main():
    global DURUM
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--bagla", default="127.0.0.1")
    p.add_argument("--kok", action="append", default=None, help="koşum dizinlerinin aranacağı kök (tekrarlanabilir)")
    p.add_argument("--veri", default=os.path.expanduser("~/.5gent"))
    p.add_argument("--anahtar", default=None, help="erişim anahtarını sabitle (test için)")
    a = p.parse_args()
    DURUM = Durum(a.kok or ["/tmp"], a.veri)
    if a.anahtar:
        DURUM.anahtar = a.anahtar
    DURUM.kok.append(os.path.realpath(os.path.join(a.veri, "kosumlar")))
    srv = http.server.ThreadingHTTPServer((a.bagla, a.port), Isleyici)
    print("5GENT arayüzü: http://%s:%d" % (a.bagla, a.port))
    print("Erişim anahtarı: %s" % DURUM.anahtar, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
