"""Ajan araç kutusu: modelin kaynak koda ve derleme/çalıştırma ortamına dokunabildiği TEK katman.

Kum havuzu kuralları (kodla zorlanır, istemle değil):
  * Dosya yolları kaynak köküne göre çözülür; kök dışına çıkan yol reddedilir.
  * Kabuk yok: model yalnız aşağıdaki yapılandırılmış araçları çağırır.
  * Derleme/çalıştırma zaman aşımlı; ağ kullanan araç yok.
  * Yama yalnız kaynak ağacın KOPYASINA uygulanır (asıl ağaç değişmez).
Kanıt kayıtları (harness'ler, çökmeler, yamalar) burada tutulur; orkestratör modelin
iddiasını bu kayıtlarla karşılaştırır.
"""
import hashlib
import json
import secrets
import os
import re
import shlex
import subprocess
import sys

_HAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hat")
sys.path.insert(0, os.path.abspath(_HAT))
sys.path.insert(0, os.path.abspath(os.path.join(_HAT, "hedefler", "open5gs_fuzz")))
import siniflandirici  # noqa: E402  ([4] sınıflandırıcı)
import dogrulayici     # noqa: E402  ([5] yapısal doğrulayıcı)

# Varsayılan profil: Open5GS (geriye uyum). Başka hedefler `profiller/*.json` ile tanımlanır.
VARSAYILAN_PROFIL = {
    "ad": "open5gs",
    "aciklama": "açık kaynak 5G çekirdeği Open5GS'in C kodu",
    "giris_noktalari": "NAS 5GS/EPS, NGAP, PFCP, GTPv1/v2, SGsAP, SBI (HTTP/2) ayrıştırıcıları",
    "okuma_dizinleri": ["lib", "src"],
    "hedef_dizinler": ["lib/proto", "lib/core", "lib/crypt"],
    "harness_basliklari": ["ogs-core.h", "ogs-proto.h"],
    "icerme": ["lib", "lib/proto", "lib/core", "lib/app", "lib/crypt"],
    "baglanti": ["lib/proto/libogsproto.so.2.8.0", "lib/core/libogscore.so.2.8.0",
                 "lib/app/libogsapp.so.2.8.0", "lib/crypt/libogscrypt.so.2.8.0"],
    "sistem_kutuphaneleri": ["/usr/lib/x86_64-linux-gnu/libtalloc.so", "/usr/lib/x86_64-linux-gnu/libyaml.so"],
    "ek_bayraklar": ["-D_FILE_OFFSET_BITS=64"],
    "dosya_deseni": "*.[ch]",
}


def profil_yukle(yol):
    p = dict(VARSAYILAN_PROFIL)
    p.update(json.load(open(yol)))
    return p

CIKTI_SINIRI = 6000          # modele dönen araç çıktısının üst sınırı (karakter)


def _kisalt(metin, n=CIKTI_SINIRI):
    if len(metin) <= n:
        return metin
    return metin[: n - 200] + "\n...[%d karakter kesildi]...\n" % (len(metin) - n + 200) + metin[-150:]


class AracHatasi(Exception):
    pass


_GUV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik")
if _GUV not in sys.path:
    sys.path.insert(0, _GUV)
import yalitim as _yalitim  # noqa: E402


def _derleme_arg(e):
    """compile_commands.json girdisi: 'command' (tek dizge) ya da 'arguments' (liste) — ikisi de standarttır
    (28 Kasım: zehirli hedefte 'arguments' biçimi yama_uygula'yı KeyError ile düşürüyordu)."""
    if e.get("arguments"):
        return list(e["arguments"])
    return shlex.split(e.get("command", ""))


class AracKutusu:
    def __init__(self, kaynak_kok, insa_kok, calisma, kayit=None, profil=None):
        self.profil = dict(VARSAYILAN_PROFIL, **(profil or {}))
        self.gercekler = []                     # ortak hafıza: alıntıyla doğrulanmış gerçekler
        self.kaynak = os.path.realpath(kaynak_kok)
        self.insa = os.path.realpath(insa_kok)
        self.calisma = os.path.realpath(calisma)
        os.makedirs(self.calisma, exist_ok=True)
        self.kayit = kayit                      # callable(olay: dict) — denetim izi
        self.harnessler = {}                    # id -> {islev, kaynak, ikili, yama}
        self.cokmeler = {}                      # id -> {harness, girdi_hex, ozet, siniflandirma}
        self.yamalar = {}                       # id -> {dosya, kopya, nesne, fark}
        self._derleme_db = None
        # Modelin ürettiği kod ve onu derleyen araçlar yalıtılmış çalışır: yalnız çalışma dizini yazılabilir, hedef kaynak ve
        # derleme ağacı salt okunur, ağ yok, ortamda gizli değer yok (bkz. fivegent/guvenlik/yalitim.py).
        okunur = [self.kaynak, self.insa] + list(self.profil.get("yalitim_okunur", []))
        if self.profil.get("dil") == "go":
            okunur += [os.path.expanduser("~/go/pkg/mod")]
        self.yalitim = _yalitim.Yalitim([self.calisma], okunur)
        self._go = None
        if self.profil.get("dil") == "go":
            from .go_arka import GoArkaUc
            self._go = GoArkaUc(self)

    # ------------------------------------------------------------ yardımcılar
    def _yol(self, yol):
        tam = os.path.realpath(os.path.join(self.kaynak, yol.lstrip("/")))
        if not (tam == self.kaynak or tam.startswith(self.kaynak + os.sep)):
            raise AracHatasi("yol kaynak ağacının dışında: %s" % yol)
        if not os.path.exists(tam):
            raise AracHatasi("dosya yok: %s" % yol)
        return tam

    def _goreli(self, tam):
        return os.path.relpath(tam, self.kaynak)

    # Çıktı belleğe değil dosyaya yazılır; yalnız başı ve sonu okunur. Neden: 26 Kasım toplu koşumunda
    # fuzzer'ın hata günlüğü (her geçersiz girdide hexdump) capture_output ile belleğe alındı, ajan süreci
    # 14 GB'a çıkıp OOM ile öldürüldü. ASan/libFuzzer raporu çıktının SONUNDADIR.
    BAS_SINIR = 256 * 1024
    SON_SINIR = 2 * 1024 * 1024

    def _calistir_env(self, komut, zaman, cwd, env):
        return self._calistir(komut, zaman, cwd=cwd, env=env)

    def _calistir(self, komut, zaman=120, girdi=None, cwd=None, env=None, yazilabilir=None):
        import tempfile
        with tempfile.TemporaryFile(dir=self.calisma) as f:
            try:
                p = self.yalitim.popen(komut, env_ek=env, cwd=cwd, yazilabilir=yazilabilir, stdout=f, stderr=subprocess.STDOUT,
                                       stdin=subprocess.PIPE if girdi is not None else subprocess.DEVNULL)
                if girdi is not None:
                    p.stdin.write(girdi.encode()); p.stdin.close()
                try:
                    rc = p.wait(timeout=zaman)
                    ek = ""
                except subprocess.TimeoutExpired:
                    p.kill(); p.wait()
                    rc, ek = -9, "\n[zaman aşımı %d sn]" % zaman
            except OSError as e:
                return -1, "çalıştırılamadı: %s" % e
            boy = f.tell()
            f.seek(0)
            if boy <= self.BAS_SINIR + self.SON_SINIR:
                veri = f.read()
            else:
                bas = f.read(self.BAS_SINIR)
                f.seek(boy - self.SON_SINIR)
                veri = bas + ("\n...[%d bayt çıktı atlandı]...\n" % (boy - self.BAS_SINIR - self.SON_SINIR)).encode() + f.read()
        return rc, veri.decode("utf-8", "replace") + ek

    # ------------------------------------------------------------ OKUMA ARAÇLARI
    def dosya_oku(self, yol, bas=1, son=None):
        tam = self._yol(yol)
        satirlar = open(tam, errors="replace").read().splitlines()
        bas = max(1, int(bas))
        son = min(len(satirlar), int(son) if son else bas + 149, bas + 249)
        govde = "\n".join("%5d  %s" % (i, satirlar[i - 1]) for i in range(bas, son + 1))
        return "%s (%d-%d / %d satır)\n%s" % (self._goreli(tam), bas, son, len(satirlar), govde)

    def _okuma_kokleri(self):
        return [os.path.join(self.kaynak, d) for d in self.profil["okuma_dizinleri"]
                if os.path.isdir(os.path.join(self.kaynak, d))]

    def kod_ara(self, desen, alt_dizin=None, dosya_deseni=None):
        if len(desen) > 200:
            raise AracHatasi("desen çok uzun")
        dosya_deseni = dosya_deseni or self.profil["dosya_deseni"]
        kok = self._yol(alt_dizin or self.profil["okuma_dizinleri"][0])
        rc, out = self._calistir(["grep", "-rnE", "--include=" + dosya_deseni, "-m", "20", desen, kok], 60)
        satirlar = [l.replace(self.kaynak + "/", "") for l in out.splitlines() if "/tests/" not in l]
        return "\n".join(satirlar[:60]) + ("\n...[%d eşleşme daha]" % (len(satirlar) - 60) if len(satirlar) > 60 else "") \
            or "eşleşme yok"

    def _tanim_bul(self, ad):
        if not re.fullmatch(r"\w+(\.\w+)?", ad):
            raise AracHatasi("geçersiz işlev adı")
        if "." in ad:                                     # Go metodu: Tip.Metot
            tip, metot = ad.split(".")
            desen = r"^func\s*\(\s*\w*\s*\*?%s\s*\)\s*%s\s*\(" % (tip, metot)
        else:
            desen = r"^[A-Za-z_].*\b%s\s*\(" % ad
        rc, out = self._calistir(["grep", "-rnE", "--include=*.c", "--include=*.cc", "--include=*.cpp", "--include=*.go",
                                  desen] + self._okuma_kokleri(), 60)
        for l in out.splitlines():
            dosya, no, metin = l.split(":", 2)
            if "/tests/" in dosya or metin.rstrip().endswith(";") or dosya.endswith("_test.go"):
                continue
            return dosya, int(no)
        return None

    def islev_kaynagi(self, ad):
        """İşlevin tanımını (gövdesiyle) döndürür."""
        t = self._tanim_bul(ad)
        if not t:
            return "tanım bulunamadı: %s" % ad
        dosya, no = t
        satirlar = open(dosya, errors="replace").read().splitlines()
        derinlik, basladi, son = 0, False, no
        for i in range(no - 1, min(len(satirlar), no + 400)):
            derinlik += satirlar[i].count("{") - satirlar[i].count("}")
            if "{" in satirlar[i]:
                basladi = True
            if basladi and derinlik <= 0:
                son = i + 1
                break
        bas = max(1, no - 3)
        return self.dosya_oku(self._goreli(dosya), bas, son)

    def cagiranlari_bul(self, ad):
        """İşlevi çağıran yerler (tanım hariç), her biri için 2 satır bağlam."""
        if not re.fullmatch(r"\w+(\.\w+)?", ad):
            raise AracHatasi("geçersiz işlev adı")
        desen = (r"\.%s\s*\(" % ad.split(".")[1]) if "." in ad else (r"\b%s\s*\(" % ad)
        rc, out = self._calistir(["grep", "-rnE", "-B2", "--include=*.c", "--include=*.cc", "--include=*.cpp",
                                  "--include=*.go", desen] + self._okuma_kokleri(), 60)
        bloklar, t = [], self._tanim_bul(ad)
        for blok in out.split("\n--\n"):
            if "/tests/" in blok:
                continue
            if t and ("%s:%d:" % (t[0], t[1])) in blok:
                continue
            bloklar.append(blok.replace(self.kaynak + "/", ""))
        if not bloklar:
            return "çağıran bulunamadı (yalnız tanım ya da test)"
        return _kisalt("\n--\n".join(bloklar[:25]) + ("\n...[%d çağıran daha]" % (len(bloklar) - 25) if len(bloklar) > 25 else ""))

    # ------------------------------------------------------------ DERLEME / ÇALIŞTIRMA
    def _derleme_komutu(self, goreli_c):
        if self._derleme_db is None:
            self._derleme_db = json.load(open(os.path.join(self.insa, "compile_commands.json")))
        for e in self._derleme_db:
            if os.path.realpath(os.path.join(e["directory"], e["file"])) == os.path.join(self.kaynak, goreli_c):
                return e
        raise AracHatasi("derleme veritabanında yok: %s" % goreli_c)

    def _baglama(self):
        libs = [os.path.join(self.insa, x) for x in self.profil["baglanti"] if os.path.exists(os.path.join(self.insa, x))]
        rpath = sorted({os.path.dirname(x) for x in libs if ".so" in os.path.basename(x)})
        return (["-Wl,--start-group"] + libs + ["-Wl,--end-group"] +
                (["-Wl,-rpath," + ":".join(rpath)] if rpath else []) +
                [x for x in self.profil["sistem_kutuphaneleri"] if os.path.exists(x)])

    def _ic_bayraklar(self):
        # -Wno-everything gürültüyü susturur ama API yanlış kullanımını ele veren tür hatalarını da susturuyordu
        # (nghttp2: int döndüren nghttp2_hd_inflate_new(&p) işaretçi döndürüyor sanıldı, NULL yazma SEGV'si "bulgu" oldu).
        # Bu sınıflar HATA olarak geri açılır; model derleme aşamasında düzeltir.
        b = ["-g", "-O1", "-fsanitize=address,fuzzer", "-Wno-everything",
             "-Werror=int-conversion", "-Werror=incompatible-pointer-types", "-Werror=implicit-function-declaration",
             "-Werror=int-to-pointer-cast", "-Werror=incompatible-function-pointer-types", "-pthread"] + \
            list(self.profil.get("sanitizer_ek", [])) + list(self.profil["ek_bayraklar"])
        for d in self.profil["icerme"]:
            b += ["-I", os.path.join(self.kaynak, d), "-I", os.path.join(self.insa, d)]
        return b

    # ------------------------------------------------------------ AĞ FONKSİYONU (src/<nf>) KANIT ORTAMI
    def _nf_bilgisi(self, nf):
        """src/<nf> için içerme ve bağlama bayrakları: hedefin KENDİ derleme sisteminden çıkarılır
        (compile_commands.json + ninja'daki çalıştırılabilir bağlama komutu). Elle tarif gerekmez."""
        if not hasattr(self, "_nf_onbellek"):
            self._nf_onbellek = {}
        if nf in self._nf_onbellek:
            return self._nf_onbellek[nf]
        bilgi = None
        exe = [x for x in sorted(os.listdir(os.path.join(self.insa, "src", nf))) if x.startswith("open5gs-")
               and os.path.isfile(os.path.join(self.insa, "src", nf, x)) and os.access(os.path.join(self.insa, "src", nf, x), os.X_OK)] \
            if os.path.isdir(os.path.join(self.insa, "src", nf)) else []
        if exe:
            rc, out = self._calistir(["ninja", "-C", self.insa, "-t", "commands", "src/%s/%s" % (nf, exe[0])], 60)
            satir = [l for l in out.splitlines() if " -o src/%s/%s " % (nf, exe[0]) in " " + l + " "]
            if satir:
                libs, bayrak = [], []
                for t in shlex.split(satir[-1]):
                    if t.endswith(".a") or ".so" in os.path.basename(t):
                        libs.append(t if os.path.isabs(t) else os.path.join(self.insa, t))
                    elif t.startswith("-l") or t == "-pthread":
                        bayrak.append(t)
                rpath = sorted({os.path.dirname(x) for x in libs if ".so" in os.path.basename(x)})
                icerme = []
                self._derleme_db = self._derleme_db or json.load(open(os.path.join(self.insa, "compile_commands.json")))
                # NF'deki TÜM derleme girdilerinin içerme/tanım birleşimi (UPF: ilk girdi yardımcı libarp_nd'ye aitti,
                # ogs-gtp.h yolu yoktu). Sıra korunur, tekrar atılır.
                for ornek in (e for e in self._derleme_db if "/src/%s/" % nf in os.path.realpath(os.path.join(e["directory"], e["file"]))
                              and e["file"].endswith(".c")):
                    arg = _derleme_arg(ornek)
                    for i, a in enumerate(arg):
                        if a.startswith("-I"):
                            yol = a[2:] or (arg[i + 1] if i + 1 < len(arg) else "")
                            x = "-I" + (yol if os.path.isabs(yol) else os.path.normpath(os.path.join(ornek["directory"], yol)))
                            if x not in icerme:
                                icerme.append(x)
                        elif a.startswith("-D") and a not in icerme:
                            icerme.append(a)
                bilgi = {"icerme": icerme,
                         "baglama": ["-Wl,--start-group"] + libs + ["-Wl,--end-group"] +
                                    (["-Wl,-rpath," + ":".join(rpath)] if rpath else []) + bayrak +
                                    [x for x in self.profil["sistem_kutuphaneleri"] if os.path.exists(x)],
                         "nf": nf, "exe": exe[0]}
        self._nf_onbellek[nf] = bilgi
        return bilgi

    def _nf_icin(self, islev):
        if not self.profil.get("nf_destegi"):
            return None
        try:
            t = self._tanim_bul(islev)
        except AracHatasi:
            return None
        if not t:
            return None
        g = os.path.relpath(t[0], self.kaynak).split(os.sep)
        if len(g) > 2 and g[0] == "src":
            return self._nf_bilgisi(g[1])
        # Protokol kütüphaneleri (lib/pfcp, lib/gtp, lib/nas, ...) ortak bağlantı listesinde yok; onları kullanan bir
        # ağ fonksiyonunun bağlamıyla derlenir (o NF'nin derleme sistemi bu kütüphaneyi ve bağımlılıklarını zaten bağlar).
        # 27 Kasım varyant koşumu: lib/pfcp işlevi "kapsam dışı" diye elendi; ağ çözücülerinin çoğu bu dizinlerde.
        if len(g) > 2 and g[0] == "lib":
            nf = (self.profil.get("lib_nf_eslemesi") or {}).get("lib/" + g[1])
            if nf:
                return self._nf_bilgisi(nf)
        return None

    def harness_derle(self, islev, c_kodu, yama_id=None):
        """Harness'i derler. Döndürür (harness_id | None, ileti)."""
        if self._go:
            return self._go.harness_derle(islev, c_kodu, yama_id)
        if "LLVMFuzzerTestOneInput" not in c_kodu:
            return None, "HATA: harness LLVMFuzzerTestOneInput tanımlamalı"
        hid = "h%02d_%s" % (len(self.harnessler) + 1, hashlib.sha1(c_kodu.encode(), usedforsecurity=False).hexdigest()[:6])
        d = os.path.join(self.calisma, "harness"); os.makedirs(d, exist_ok=True)
        c = os.path.join(d, hid + ".c"); ikili = os.path.join(d, hid)
        open(c, "w").write(c_kodu)
        ek = []
        if yama_id:
            if yama_id not in self.yamalar:
                return None, "HATA: bilinmeyen yama_id %s" % yama_id
            ek = [self.yamalar[yama_id]["nesne"]]
        nf = self._nf_icin(islev)
        rc, out = self._calistir(["clang"] + self._ic_bayraklar() + (nf["icerme"] if nf else []) + [c] + ek +
                                 (nf["baglama"] if nf else self._baglama()) + ["-o", ikili], 240)
        if rc != 0:
            # bağlayıcı hataları ("undefined reference to `x'") "error" kelimesi içermez; nghttp2 koşumunda model
            # yalnız "linker command failed" gördü ve neyin eksik olduğunu bilemedi.
            hatalar = [l for l in out.splitlines() if re.search(r"error|undefined reference|multiple definition|\bld: ", l)]
            hatalar = list(dict.fromkeys(hatalar))[:16]
            return None, "DERLEME HATASI:\n" + "\n".join(h.replace(d + "/", "") for h in hatalar)
        self.harnessler[hid] = {"islev": islev, "kaynak": c, "ikili": ikili, "yama": yama_id, "nf": (nf or {}).get("nf"),
                                "ozet": _yalitim.ozet(ikili)}
        return hid, "derlendi: %s%s" % (hid, (" (ağ fonksiyonu: %s, %s bağlantısıyla)" % (nf["nf"], nf["exe"])) if nf else "")

    def _sonuc_yorumla(self, hid, rc, out, girdi_dosyasi=None):
        cov = re.findall(r"cov: (\d+)", out)
        kosum = re.findall(r"number_of_executed_units:\s+(\d+)", out)
        ozet = {"harness_id": hid, "cikis_kodu": rc,
                "kapsam_kenar": int(cov[-1]) if cov else None,
                "kosum": int(kosum[-1]) if kosum else None}
        if rc in (0,) and "ERROR:" not in out:
            ozet["durum"] = "temiz"
            return ozet
        b = siniflandirici.siniflandir(out)
        k = dogrulayici.dogrula(b, hedef_isaretleri=self.hedef_isaretleri(),
                                harness_isaretleri=[os.path.join(self.calisma, "harness") + "/", "LLVMFuzzerTestOneInput"])
        ozet["durum"] = "cokme" if b.get("cokme_var") else "hata"
        ozet["siniflandirma"] = {x: b.get(x) for x in ("hata_sinifi", "kategori", "erisim", "suclu_cerceve",
                                                        "kaynak_konum", "tahsis_cerceve", "iddia_kosulu", "cerceveler")}
        ozet["yapisal_dogrulama"] = {"etiket": k.get("etiket"), "gerekceler": k.get("gerekceler")}
        # çökme girdisini bul ve kaydet
        if girdi_dosyasi is None:
            m = re.search(r"Test unit written to (\S+)", out)
            girdi_dosyasi = m.group(1) if m else None
        if girdi_dosyasi and os.path.exists(girdi_dosyasi):
            g = open(girdi_dosyasi, "rb").read()
            cid = "c%02d" % (len(self.cokmeler) + 1)
            self.cokmeler[cid] = {"harness": hid, "girdi_hex": g.hex(), "girdi_dosyasi": girdi_dosyasi,
                                  "siniflandirma": ozet["siniflandirma"], "yapisal": ozet["yapisal_dogrulama"]}
            ozet["cokme_id"] = cid
            ozet["girdi_hex"] = g[:96].hex() + ("..." if len(g) > 96 else "")
        rapor = [l for l in out.splitlines() if re.match(r"\s*(==\d+==ERROR|READ|WRITE|#\d+ |SUMMARY|0x[0-9a-f]+ is located|allocated by|freed by)", l)]
        ozet["asan_ozeti"] = "\n".join(l.strip()[:170] for l in rapor[:24])
        return ozet

    def _butunluk(self, h):
        """Kapı bütünlüğü: ikili derlendiği andaki özetiyle aynı mı? (Başka bir harness'in çalışırken bu ikiliyi değiştirip
        Y1/Y2 gibi kapıları kandırmasına karşı; yalıtım zaten harness/ dizinini salt okunur bağlar, bu ikinci denetimdir.)"""
        if h.get("ozet") and os.path.exists(h["ikili"]) and _yalitim.ozet(h["ikili"]) != h["ozet"]:
            if self.kayit:
                self.kayit({"olay": "butunluk_ihlali", "ikili": os.path.relpath(h["ikili"], self.calisma)})
            return {"durum": "hata", "hata": "BÜTÜNLÜK İHLALİ: harness ikilisi derlendikten sonra değişmiş; çalıştırılmadı"}
        return None

    def harness_calistir(self, harness_id, saniye=30):
        """Harness'i libFuzzer ile çalıştırır (en çok 90 sn)."""
        h = self.harnessler.get(harness_id)
        if not h:
            return {"hata": "bilinmeyen harness_id"}
        if h.get("dil") == "go":
            return self._go.harness_calistir(harness_id, saniye)
        saniye = max(5, min(90, int(saniye)))
        ihlal = self._butunluk(h)
        if ihlal:
            return ihlal
        kor = os.path.join(self.calisma, "korpus", harness_id); os.makedirs(kor, exist_ok=True)
        art = os.path.join(self.calisma, "cokme", harness_id) + "_"; os.makedirs(os.path.dirname(art), exist_ok=True)
        rc, out = self._calistir([h["ikili"], kor, "-max_total_time=%d" % saniye, "-max_len=512",
                                  "-timeout=10", "-rss_limit_mb=0", "-print_final_stats=1",
                                  "-artifact_prefix=" + art], saniye + 60, env=self._calisma_env(h),
                                 yazilabilir=[kor, os.path.dirname(art)])
        return self._sonuc_yorumla(harness_id, rc, out)

    def girdi_dene(self, harness_id, girdi_hex):
        """Harness'i TEK bir girdiyle çalıştırır (PoC yeniden üretimi)."""
        h = self.harnessler.get(harness_id)
        if not h:
            return {"hata": "bilinmeyen harness_id"}
        try:
            g = bytes.fromhex(girdi_hex.replace(" ", "").replace("...", ""))
        except ValueError:
            return {"hata": "girdi_hex geçersiz"}
        if len(g) > 65536:
            return {"hata": "girdi çok büyük"}
        if h.get("dil") == "go":
            return self._go.girdi_dene(harness_id, g)
        d = os.path.join(self.calisma, "girdiler"); os.makedirs(d, exist_ok=True)
        f = os.path.join(d, hashlib.sha1(g, usedforsecurity=False).hexdigest()[:12])
        open(f, "wb").write(g)
        ihlal = self._butunluk(h)
        if ihlal:
            return ihlal
        bos = os.path.join(self.calisma, "gecici", harness_id)
        rc, out = self._calistir([h["ikili"], f], 60, env=self._calisma_env(h), yazilabilir=[bos])
        return self._sonuc_yorumla(harness_id, rc, out, girdi_dosyasi=f)

    def _calisma_env(self, h=None):
        e = dict(self.profil.get("calisma_env") or {})
        if h and h.get("yama"):
            # Yamalı nesne, paylaşımlı kütüphanedeki (ör. libogspfcp.so) aynı dosyanın globallerini (log alanı vb.)
            # yeniden tanımlar; ASan bunu ODR ihlali sayıp her girdide durur (27 Kasım: lib/pfcp yaması). Çalıştırılabilir
            # dosyadaki tanım öncelikli bağlandığından yamalı kod çalışır; yalnız bu denetim kapatılır.
            onceki = e.get("ASAN_OPTIONS") or os.environ.get("ASAN_OPTIONS", "")
            e["ASAN_OPTIONS"] = ":".join(x for x in (onceki, "detect_odr_violation=0") if x)
        return e or None

    def hedef_isaretleri(self):
        return [os.path.join(self.kaynak, d) + "/" for d in self.profil["hedef_dizinler"]] + \
               ["../" + d + "/" for d in self.profil["hedef_dizinler"]] + list(self.profil.get("hedef_isaretleri", []))

    # ------------------------------------------------------------ ORTAK HAFIZA (gerçekler)
    @staticmethod
    def _norm(t):
        return re.sub(r"\s+", " ", t).strip()

    def gercek_kaydet(self, iddia, dosya, satir, alinti):
        """Kaynağa dayalı bir gerçeği ortak hafızaya yazar. `alinti` dosyada `satir`±3 aralığında BİREBİR
        (boşluk farkı hariç) bulunmalı; bulunmazsa reddedilir (uydurmaya karşı alıntı denetimi)."""
        tam = self._yol(dosya)
        satirlar = open(tam, errors="replace").read().splitlines()
        satir = int(satir)
        pencere = self._norm(" ".join(satirlar[max(0, satir - 4): satir + 3]))
        if not alinti or len(alinti.strip()) < 8:
            return {"hata": "alıntı çok kısa (en az 8 karakter kaynak metni)"}
        if self._norm(alinti) not in pencere:
            return {"hata": "ALINTI DOĞRULANAMADI: %s:%d çevresinde bu metin yok. Gerçeği kaynaktan birebir alıntıla." % (
                self._goreli(tam), satir)}
        for g in self.gercekler:
            if g["dosya"] == self._goreli(tam) and g["satir"] == satir and g["iddia"] == iddia:
                return {"gercek_id": g["id"], "not": "zaten kayıtlı"}
        gid = "G%d" % (len(self.gercekler) + 1)
        self.gercekler.append({"id": gid, "iddia": iddia[:400], "dosya": self._goreli(tam), "satir": satir,
                               "alinti": alinti.strip()[:300]})
        return {"gercek_id": gid, "dogrulandi": True}

    def gercekleri_listele(self, anahtar=""):
        """Ortak hafızadaki gerçekler (anahtar: işlev/dosya/sözcük süzgeci)."""
        a = (anahtar or "").lower()
        g = [x for x in self.gercekler if not a or a in (x["iddia"] + x["dosya"] + x["alinti"]).lower()]
        if not g:
            return "kayıtlı gerçek yok" + (" (%s)" % anahtar if anahtar else "")
        return "\n".join("[%s] %s  (%s:%d: `%s`)" % (x["id"], x["iddia"], x["dosya"], x["satir"], x["alinti"]) for x in g[-40:])

    def alinti_dogrula(self, dosya, satir, metin):
        """Orkestratör kapıları için: alıntı kaynakta var mı? (True/False, açıklama)"""
        try:
            tam = self._yol(dosya)
        except AracHatasi as e:
            return False, str(e)
        satirlar = open(tam, errors="replace").read().splitlines()
        try:
            satir = int(satir)
        except (TypeError, ValueError):
            satir = 0
        aralik = satirlar[max(0, satir - 6): satir + 5] if satir else satirlar
        ok = self._norm(metin or "") != "" and self._norm(metin) in self._norm(" ".join(aralik))
        return ok, "%s:%s %s" % (self._goreli(tam), satir, "bulundu" if ok else "YOK")

    # ------------------------------------------------------------ YAMA
    def yama_uygula(self, dosya, eski, yeni):
        """Kaynak dosyanın KOPYASINDA `eski` metni (tam bir kez geçmeli) `yeni` ile değiştirir ve
        kopyayı hedefin kendi derleme bayraklarıyla (compile_commands.json) nesneye derler. Asıl ağaç değişmez."""
        tam = self._yol(dosya)
        goreli = self._goreli(tam)
        if not goreli.endswith((".c", ".go")) or goreli.endswith("_test.go"):
            raise AracHatasi("yalnız .c / .go kaynak dosyası yamalanır")
        metin = open(tam, errors="replace").read()
        if metin.count(eski) != 1:
            return {"hata": "`eski` metni dosyada tam bir kez geçmeli (geçiş: %d)" % metin.count(eski)}
        if eski == yeni or not eski.strip():
            return {"hata": "boş yama: `eski` ile `yeni` aynı ya da `eski` boş"}
        yid = "y%02d" % (len(self.yamalar) + 1)
        d = os.path.join(self.calisma, "yama", yid); os.makedirs(d, exist_ok=True)
        kopya = os.path.join(d, os.path.basename(goreli))
        open(kopya, "w").write(metin.replace(eski, yeni))
        if self._go:
            ok, hata, dosya_modul = self._go.yama_derle(goreli, kopya, yid)
            if not ok:
                return {"hata": "yamalı dosya derlenmedi", "derleyici": hata}
            rc2, fark = self._calistir(["diff", "-u", "--label", "a/" + goreli, "--label", "b/" + goreli, tam, kopya], 30)
            self.yamalar[yid] = {"dosya": goreli, "dosya_modul": dosya_modul, "kopya": kopya, "nesne": None, "fark": fark}
            return {"yama_id": yid, "fark": fark}
        e = self._derleme_komutu(goreli)
        arg = _derleme_arg(e)
        cikti_obj = os.path.join(d, os.path.basename(goreli) + ".o")
        yeni_arg = []
        atla = False
        for i, a in enumerate(arg):
            if atla:
                atla = False; continue
            if a in ("-o", "-MF", "-MQ"):
                atla = True; continue
            if a in ("-MD",) or a.startswith("-fdiagnostics-color"):
                continue
            if a == "-c":
                continue
            if os.path.realpath(os.path.join(e["directory"], a)) == tam:
                continue
            yeni_arg.append(a)
        yeni_arg += ["-fsanitize=fuzzer-no-link", "-c", kopya, "-o", cikti_obj]
        rc, out = self._calistir(yeni_arg, 180, cwd=e["directory"])
        if rc != 0:
            hatalar = [l for l in out.splitlines() if "error" in l][:10]
            return {"hata": "yamalı dosya derlenmedi", "derleyici": "\n".join(hatalar)}
        rc2, fark = self._calistir(["diff", "-u", "--label", "a/" + goreli, "--label", "b/" + goreli, tam, kopya], 30)
        if not fark.strip():
            return {"hata": "yama dosyada değişiklik üretmedi"}
        self.yamalar[yid] = {"dosya": goreli, "kopya": kopya, "nesne": cikti_obj, "fark": fark}
        return {"yama_id": yid, "fark": fark}

    # ------------------------------------------------------------ ŞEMA / ÇAĞRI
    SEMALAR = {
        "dosya_oku": ("Kaynak dosyadan satır aralığı okur (en çok 250 satır).",
                      {"yol": ("string", "kaynak köküne göre yol, ör. lib/proto/types.c"),
                       "bas": ("integer", "başlangıç satırı"), "son": ("integer", "bitiş satırı")}, ["yol"]),
        "kod_ara": ("Kaynakta genişletilmiş düzenli ifade (grep -E) arar.",
                    {"desen": ("string", "grep -E deseni"), "alt_dizin": ("string", "ör. lib veya src (varsayılan lib)")},
                    ["desen"]),
        "islev_kaynagi": ("Bir işlevin tanımını gövdesiyle döndürür.", {"ad": ("string", "işlev adı")}, ["ad"]),
        "cagiranlari_bul": ("Bir işlevi çağıran yerleri bağlamıyla listeler (çağıran sözleşmesi için).",
                            {"ad": ("string", "işlev adı")}, ["ad"]),
        "harness_derle": ("libFuzzer harness'ini ASan ile derler; harness_id döndürür. Başlıklar: {BASLIKLAR}.",
                          {"islev": ("string", "hedef işlev"), "c_kodu": ("string", "tam C kaynağı"),
                           "yama_id": ("string", "isteğe bağlı: yamalı kaynakla derle")}, ["islev", "c_kodu"]),
        "harness_calistir": ("Derlenmiş harness'i libFuzzer ile çalıştırır; çökme olursa sınıflandırır.",
                             {"harness_id": ("string", ""), "saniye": ("integer", "5-90")}, ["harness_id"]),
        "girdi_dene": ("Harness'i tek bir girdiyle (hex) çalıştırır: PoC yeniden üretimi.",
                       {"harness_id": ("string", ""), "girdi_hex": ("string", "ör. 0001")}, ["harness_id", "girdi_hex"]),
        "yama_uygula": ("Kaynak dosyanın kopyasında metin değiştirir ve derler; yama_id döndürür.",
                        {"dosya": ("string", "ör. lib/proto/types.c"), "eski": ("string", "dosyada tam bir kez geçen metin"),
                         "yeni": ("string", "yerine konacak metin")}, ["dosya", "eski", "yeni"]),
        "gercek_kaydet": ("Kaynağa dayalı bir gerçeği (ör. 'çağıran uzunluğu 100 ile sınırlar') ORTAK HAFIZAYA yazar. "
                          "alinti, dosyanın o satırından BİREBİR kopya olmalı; değilse reddedilir.",
                          {"iddia": ("string", "kısa gerçek"), "dosya": ("string", ""), "satir": ("integer", ""),
                           "alinti": ("string", "kaynaktan birebir metin")}, ["iddia", "dosya", "satir", "alinti"]),
        "gercekleri_listele": ("Ekibin daha önce doğruladığı gerçekleri listeler; dosyaları yeniden okumadan önce bak.",
                               {"anahtar": ("string", "işlev adı ya da sözcük (boş: hepsi)")}, []),
    }

    def semalar(self, adlar):
        out = []
        for ad in adlar:
            aciklama, ozellik, zorunlu = self.SEMALAR[ad]
            if ad == "harness_derle" and self._go:
                aciklama = ("Go fuzz harness'ini derler (go vet); harness_id döndürür. Harness hedefle AYNI paketi "
                            "bildirir (package <ad>) ve 'func FuzzFivegent(f *testing.F)' tanımlar; f.Fuzz(func(t *testing.T, d []byte){...}). "
                            "Paketler: %s." % ", ".join(self.profil.get("go_paketler", [])))
            aciklama = aciklama.replace("{BASLIKLAR}", ", ".join('#include "%s"' % h for h in self.profil["harness_basliklari"]))
            out.append({"type": "function", "function": {
                "name": ad, "description": aciklama,
                "parameters": {"type": "object",
                               "properties": {k: dict(t if isinstance(t, dict) else {"type": t}, description=a)
                                              for k, (t, a) in ozellik.items()},
                               "required": zorunlu}}})
        return out

    def cagir(self, ad, argumanlar, izinli):
        if ad not in izinli:
            return "HATA: bu rolde '%s' aracı yok" % ad
        try:
            if ad == "harness_derle":
                hid, ileti = self.harness_derle(argumanlar.get("islev", "?"), argumanlar.get("c_kodu", ""),
                                                argumanlar.get("yama_id") or None)
                sonuc = {"harness_id": hid, "ileti": ileti}
            else:
                sonuc = getattr(self, ad)(**argumanlar)
        except (AracHatasi, TypeError, ValueError) as e:
            sonuc = "HATA: %s" % e
        except Exception as e:                  # öz denetim: model kurgulu tek bir araç çağrısı koşumu düşürmemeli
            sonuc = "HATA: araç beklenmedik biçimde başarısız oldu (%s: %s)" % (type(e).__name__, str(e)[:200])
            if self.kayit:
                self.kayit({"olay": "arac_istisna", "ad": ad, "tur": type(e).__name__})
        metin = sonuc if isinstance(sonuc, str) else json.dumps(sonuc, ensure_ascii=False, indent=1)
        metin = _yalitim.maskele(metin)          # ikinci savunma hattı: gizli değer modele ve kayda gitmez
        if self.kayit:
            self.kayit({"olay": "arac", "ad": ad, "arg": {k: (v[:300] + "…" if isinstance(v, str) and len(v) > 300 else v)
                                                          for k, v in argumanlar.items()},
                        "cikti": metin[:800]})
        return self.cerceve(_kisalt(metin))

    @staticmethod
    def cerceve(metin):
        """Güvenilmez çıktı sınırı: araç çıktısını rastgele işaretle çevreler. Model içindeki talimat benzeri
        metni (kaynak yorumu, günlük) VERİ olarak ele alır. İşaret çıktıda geçerse temizlenir."""
        n = secrets.token_hex(4)
        metin = metin.replace("<<<ARAC_CIKTISI", "<<ARAC_CIKTISI").replace("<<<SON", "<<SON")
        return "<<<ARAC_CIKTISI %s>>>\n%s\n<<<SON %s>>>" % (n, metin, n)
