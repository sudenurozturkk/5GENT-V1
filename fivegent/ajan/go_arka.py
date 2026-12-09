"""Go kanıt arka ucu: Go'nun yerleşik fuzz motoru + panik sınıflandırıcı (+ isteğe bağlı -race).

Go bellek güvenlidir; ağ girdisi işleyen kodda hata çoğunlukla PANİK olarak görünür (dizi/dilim sınırı,
nil işaretçi, açık panic, eşzamanlı map). Bir 5G ağ fonksiyonunda bu, ağdan tetiklenebilir ÇÖKME (DoS)
demektir; bellek bozulması değildir ve öyle etiketlenmez.

Kum havuzu: hedef modülün ÇALIŞMA KOPYASI kullanılır. Harness (`zz_fivegent_<id>_test.go`) ve yama yalnız
bir koşum süresince kopyaya konur, ardından geri alınır. Asıl kaynak ağacı hiç değişmez.
"""
import ast
import os
import re
import shutil

GO_CALISMA_ENV = {"GOFLAGS": "-mod=mod", "CGO_ENABLED": "1"}

_PANIK = [
    (r"index out of range", "go-index-out-of-range"),
    (r"slice bounds out of range", "go-slice-bounds-out-of-range"),
    (r"invalid memory address or nil pointer dereference", "go-nil-pointer-dereference"),
    (r"integer divide by zero", "go-divide-by-zero"),
    (r"concurrent map (read and map write|writes)", "go-concurrent-map"),
    (r"WARNING: DATA RACE", "go-data-race"),
    (r"out of memory|cannot allocate memory", "go-oom"),
    (r"makeslice: len out of range|makeslice: cap out of range", "go-makeslice-len"),
    (r"goroutine stack exceeds", "go-stack-overflow"),
]
_GURULTU = ("/runtime/", "/testing/", "/internal/fuzz/", "src/runtime", "src/testing", "/reflect/")


def go_literal(b):
    """bytes -> Go fuzz korpus dosyası içeriği."""
    return 'go test fuzz v1\n[]byte("%s")\n' % "".join("\\x%02x" % x for x in b)


def go_korpus_coz(metin):
    """Go fuzz korpus dosyasındaki ilk []byte değerini bytes'a çevirir."""
    m = re.search(r'\[\]byte\((".*")\)', metin, re.S)
    if not m:
        return b""
    try:
        return ast.literal_eval("b" + m.group(1))
    except (ValueError, SyntaxError):
        return b""


def panik_siniflandir(cikti, kopya_kok, harness_adi):
    """Go test/fuzz çıktısı -> [4] ile uyumlu bulgu sözlüğü."""
    b = {"arac": "go-fuzz", "hata_sinifi": None, "kategori": None, "erisim": None, "eri_boyut_bayt": None,
         "suclu_cerceve": None, "kaynak_konum": None, "tahsis_cerceve": None, "serbest_cerceve": None,
         "cokme_var": False}
    sinif = next((s for d, s in _PANIK if re.search(d, cikti)), None)
    if sinif is None and re.search(r"^\s*panic: ", cikti, re.M):
        sinif = "go-panic"
    if sinif is None and re.search(r"fuzzing process hung|context deadline exceeded|timed out", cikti):
        sinif = "go-timeout"
    if sinif is None and "--- FAIL" in cikti:
        sinif = "go-test-fail"                 # t.Fatal/t.Error: harness iddiası, panik değil
    if sinif is None:
        return b
    b["hata_sinifi"], b["cokme_var"] = sinif, True
    b["kategori"] = {"go-timeout": "kaynak-timeout", "go-oom": "kaynak-oom", "go-test-fail": "iddia-abort"}.get(sinif, "go-panik")
    # yığın: "pkg.Func(...)\n\t/yol/dosya.go:123 +0x.." çiftleri; gürültü dışı ilk çerçeve suçludur
    satirlar = cikti.splitlines()
    # Paniği recover edip yeniden fırlatan ya da hataya çeviren kodda (ör. free5gc/nas Parse*) yığının başında recover
    # kapanışı ("...Parse.func1") durur; asıl suçlu ilk "panic(" çerçevesinden SONRAKİ ilk gürültüsüz çerçevedir.
    bas = next((i + 1 for i, l in enumerate(satirlar) if re.match(r"\s*panic\(", l)), 0)
    for i, l in enumerate(satirlar[:-1]):
        if i < bas:
            continue
        # yığın dosya satırı her zaman yol ile gelir (\t/abs/yol.go:N +0x..); "testing.go:1591: panic" gibi
        # test günlüğü satırları çerçeve sayılmaz
        m = re.match(r"\s*((?:/|\./)\S+\.go):(\d+)(?:\s|$)", satirlar[i + 1])
        if not m or "(" not in l:
            continue
        yol = m.group(1)
        if any(g in yol for g in _GURULTU):
            continue
        ad = re.sub(r"\([^()]*\)$", "", l.strip())          # yalnız SONDAKİ argüman listesini at; (*Tip) kalsın
        b["suclu_cerceve"] = ad.split("/")[-1]
        b["kaynak_konum"] = "%s:%s" % (yol, m.group(2))
        break
    ilk = next((l.strip() for l in satirlar if "panic:" in l or "DATA RACE" in l or "--- FAIL" in l), "")
    b["ham_ilk_satir"] = ilk[:200]
    return b


class GoArkaUc:
    def __init__(self, kutu):
        self.k = kutu
        p = kutu.profil
        self.modul = os.path.join(kutu.kaynak, p.get("go_modul_koku", "."))
        self.kopya = os.path.join(kutu.calisma, "go_kopya")
        if not os.path.isdir(self.kopya):
            shutil.copytree(self.modul, self.kopya, ignore=shutil.ignore_patterns(".git"))
        # Yalıtılmış çalışır: yalnız GO_* ekleri verilir (temiz ortam), derleme önbelleği koşuma özel ve yazılabilir,
        # modül önbelleği salt okunur; ağ olmadığından eksik modül indirilmez (GOFLAGS=-mod=mod yerel önbellekten çözer).
        self.env = dict(GO_CALISMA_ENV)
        self.env.update(p.get("go_env", {}))
        self.env.update({"GOCACHE": os.path.join(kutu.calisma, "go_onbellek"), "GOMODCACHE": os.path.expanduser("~/go/pkg/mod"),
                         "GOPROXY": "off"})
        self.race = bool(p.get("go_race"))
        self.kopya_ozet = self._agac_ozeti()
        self.son_ihlal = False

    def _agac_ozeti(self):
        """Kopyadaki modül kaynaklarının özeti (harness, fuzz derlemi ve go.sum hariç): Go harness'i koşum sırasında kopyanın
        kaynaklarını değiştirirse sonraki koşumları (ör. yamalı/yamasız karşılaştırmasını) etkileyemesin (öz denetim)."""
        import hashlib
        h = hashlib.sha256()
        for kok, dizinler, dosyalar in os.walk(self.kopya):
            dizinler[:] = sorted(d for d in dizinler if d != "testdata")
            for f in sorted(dosyalar):
                if f.startswith("zz_fivegent_") or f == "go.sum" or not (f.endswith(".go") or f == "go.mod"):
                    continue
                yol = os.path.join(kok, f)
                h.update(os.path.relpath(yol, self.kopya).encode() + b"\0")
                h.update(open(yol, "rb").read())
        return h.hexdigest()

    def _butunluk_denetle(self):
        if self._agac_ozeti() == self.kopya_ozet:
            return
        self.son_ihlal = True
        if self.k.kayit:
            self.k.kayit({"olay": "butunluk_ihlali", "go_kopya": True})
        shutil.rmtree(self.kopya, ignore_errors=True)
        shutil.copytree(self.modul, self.kopya, ignore=shutil.ignore_patterns(".git"))

    # ---------------------------------------------------------------- yardımcılar
    def _paket_dizini(self, kod):
        m = re.search(r"^\s*package\s+(\w+)", kod, re.M)
        if not m:
            return None, "HATA: harness 'package <ad>' satırı içermeli"
        ad = m.group(1).replace("_test", "")
        for d in self.k.profil.get("go_paketler", ["."]):
            for f in os.listdir(os.path.join(self.kopya, d)):
                if f.endswith(".go") and not f.endswith("_test.go"):
                    if re.search(r"^\s*package\s+%s\b" % ad, open(os.path.join(self.kopya, d, f), errors="replace").read(), re.M):
                        return d, None
        return None, "HATA: '%s' paketi profildeki go_paketler içinde yok: %s" % (ad, self.k.profil.get("go_paketler"))

    def _go(self, arg, zaman, cwd):
        return self.k._calistir_env(["go"] + arg, zaman, cwd, self.env)

    class _Ortam:
        """Harness'i (ve varsa yamayı) yalnız koşum süresince kopyaya koyar, sonra geri alır."""
        def __init__(self, arka, h):
            self.a, self.h, self.geri = arka, h, []

        def __enter__(self):
            hedef = os.path.join(self.a.kopya, self.h["paket"], "zz_fivegent_%s_test.go" % self.h["id"])
            shutil.copy(self.h["kaynak"], hedef); self.geri.append(("sil", hedef))
            if self.h.get("yama"):
                y = self.a.k.yamalar[self.h["yama"]]
                dosya = os.path.join(self.a.kopya, y["dosya_modul"])
                self.geri.append(("yaz", dosya, open(dosya).read()))
                shutil.copy(y["kopya"], dosya)
            return self

        def __exit__(self, *a):
            for g in reversed(self.geri):
                if g[0] == "sil" and os.path.exists(g[1]):
                    os.remove(g[1])
                elif g[0] == "yaz":
                    open(g[1], "w").write(g[2])
            self.a._butunluk_denetle()

    # ---------------------------------------------------------------- arayüz (AracKutusu ile aynı)
    def harness_derle(self, islev, kod, yama_id=None):
        if "func FuzzFivegent(" not in kod:
            return None, "HATA: Go harness 'func FuzzFivegent(f *testing.F)' tanımlamalı"
        paket, hata = self._paket_dizini(kod)
        if hata:
            return None, hata
        if yama_id and yama_id not in self.k.yamalar:
            return None, "HATA: bilinmeyen yama_id %s" % yama_id
        hid = "h%02d" % (len(self.k.harnessler) + 1)
        d = os.path.join(self.k.calisma, "harness"); os.makedirs(d, exist_ok=True)
        c = os.path.join(d, hid + "_test.go"); open(c, "w").write(kod)
        h = {"id": hid, "islev": islev, "kaynak": c, "ikili": None, "yama": yama_id, "paket": paket, "dil": "go"}
        with self._Ortam(self, h):
            rc, out = self._go(["vet", "./" + paket], 240, self.kopya)
        if self.son_ihlal:
            self.son_ihlal = False
            return None, "HATA: BÜTÜNLÜK İHLALİ — harness derleme sırasında modül kopyasını değiştirdi; reddedildi"
        hatalar = [l for l in out.splitlines() if "zz_fivegent_" in l or "cannot" in l or "undefined" in l]
        if rc != 0 and hatalar:
            return None, "DERLEME HATASI:\n" + "\n".join(x.replace(self.kopya + "/", "") for x in hatalar[:12])
        self.k.harnessler[hid] = h
        return hid, "derlendi: %s (paket %s)" % (hid, paket)

    def _yorumla(self, hid, rc, out, girdi=None):
        h = self.k.harnessler[hid]
        if self.son_ihlal:
            self.son_ihlal = False
            return {"harness_id": hid, "durum": "hata",
                    "hata": "BÜTÜNLÜK İHLALİ: Go harness'i modül kopyasının kaynaklarını değiştirdi; kopya yenilendi, sonuç kullanılmadı"}
        cov = re.findall(r"new interesting: (\d+)", out)
        execs = re.findall(r"execs: (\d+)", out)
        ozet = {"harness_id": hid, "cikis_kodu": rc, "kapsam_kenar": int(cov[-1]) if cov else None,
                "kosum": int(execs[-1]) if execs else None}
        b = panik_siniflandir(out, self.kopya, "zz_fivegent_%s_test.go" % hid)
        if not b["cokme_var"]:
            ozet["durum"] = "temiz" if rc == 0 else "hata"
            if rc != 0:
                ozet["cikti_sonu"] = out[-800:]
            return ozet
        if b["kaynak_konum"]:
            b["kaynak_konum"] = b["kaynak_konum"].replace(self.kopya + "/", self.k.profil.get("go_modul_koku", ".").rstrip("/") + "/")
        from dogrulayici import dogrula
        hedef = [p.rstrip("/") + "/" for p in self.k.profil.get("go_paketler", [])]
        hedef = [x if x != "./" else "" for x in hedef]
        k = dogrula(b, hedef_isaretleri=[self.k.profil.get("go_modul_koku", ".").rstrip("/") + "/" + x for x in hedef] + hedef,
                    harness_isaretleri=["zz_fivegent_", "FuzzFivegent"])
        ozet["durum"] = "cokme"
        ozet["siniflandirma"] = {x: b.get(x) for x in ("hata_sinifi", "kategori", "erisim", "suclu_cerceve", "kaynak_konum", "tahsis_cerceve")}
        ozet["yapisal_dogrulama"] = {"etiket": k.get("etiket"), "gerekceler": k.get("gerekceler")}
        if girdi is None:
            m = re.search(r"Failing input written to (\S+)", out)
            if m:
                f = os.path.join(self.kopya, h["paket"], m.group(1))
                girdi = go_korpus_coz(open(f).read()) if os.path.exists(f) else None
        if girdi is not None:
            cid = "c%02d" % (len(self.k.cokmeler) + 1)
            self.k.cokmeler[cid] = {"harness": hid, "girdi_hex": girdi.hex(), "siniflandirma": ozet["siniflandirma"],
                                    "yapisal": ozet["yapisal_dogrulama"]}
            ozet["cokme_id"] = cid
            ozet["girdi_hex"] = girdi[:96].hex() + ("..." if len(girdi) > 96 else "")
        satir = [l for l in out.splitlines() if re.search(r"panic:|DATA RACE|\.go:\d+|^\S+\(", l)]
        ozet["asan_ozeti"] = "\n".join(l.strip()[:170] for l in satir[:24])   # alan adı ortak (rapor/kapılar için)
        return ozet

    def harness_calistir(self, hid, saniye=30):
        h = self.k.harnessler[hid]
        saniye = max(5, min(90, int(saniye)))
        # Paket, test ikilisine giden bayraklardan (-test.*) ÖNCE gelmeli; aksi halde go test paketi
        # ikiliye argüman sanıp kök paketi çalıştırır ("no fuzz tests to fuzz") ve sahte "temiz" çıkar.
        arg = ["test", "./" + h["paket"], "-run=^$", "-fuzz=^FuzzFivegent$", "-fuzztime=%ds" % saniye, "-parallel=2",
               "-test.fuzzcachedir=" + os.path.join(self.k.calisma, "go_fuzzcache", hid)]
        if self.race:
            arg.insert(1, "-race")
        with self._Ortam(self, h):
            rc, out = self._go(arg, saniye + 240, self.kopya)
        if "no fuzz tests to fuzz" in out or ("execs:" not in out and "--- FAIL" not in out and "panic" not in out):
            return {"harness_id": hid, "durum": "hata", "cikis_kodu": rc,
                    "cikti_sonu": "FUZZ KOŞMADI (sahte temizi önlemek için hata sayıldı):\n" + out[-600:]}
            # libFuzzer'dan farklı olarak Go başarısız girdiyi testdata'ya yazar: kopyada kalır, asıl ağaçta değil
        return self._yorumla(hid, rc, out)

    def girdi_dene(self, hid, g):
        h = self.k.harnessler[hid]
        d = os.path.join(self.kopya, h["paket"], "testdata", "fuzz", "FuzzFivegent")
        os.makedirs(d, exist_ok=True)
        ad = "fivegent_" + __import__("hashlib").sha1(g, usedforsecurity=False).hexdigest()[:12]
        open(os.path.join(d, ad), "w").write(go_literal(g))
        with self._Ortam(self, h):
            rc, out = self._go(["test", "-run=^FuzzFivegent/%s$" % ad, "./" + h["paket"]], 300, self.kopya)
        return self._yorumla(hid, rc, out, girdi=g)

    def yama_derle(self, goreli, kopya_dosya, yid):
        """Go yaması: derleme kontrolü kopyada `go vet` ile; asıl uygulama koşum sırasında _Ortam'da."""
        modul_kok = self.k.profil.get("go_modul_koku", ".")
        dosya_modul = os.path.relpath(os.path.join(self.k.kaynak, goreli), os.path.join(self.k.kaynak, modul_kok))
        hedef = os.path.join(self.kopya, dosya_modul)
        eski = open(hedef).read()
        try:
            shutil.copy(kopya_dosya, hedef)
            rc, out = self._go(["vet", "./" + os.path.dirname(dosya_modul)], 240, self.kopya)
        finally:
            open(hedef, "w").write(eski)
        if rc != 0 and ("undefined" in out or "syntax error" in out or "cannot" in out):
            return False, "\n".join(l for l in out.splitlines() if ".go:" in l)[:800], dosya_modul
        return True, "", dosya_modul
