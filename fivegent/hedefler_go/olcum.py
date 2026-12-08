#!/usr/bin/env python3
"""Go hedefleri için kollar arası fuzz ölçümü (free5GC: nas, ngap, go-pfcp).

Her kol (upstream fuzz testi, düz go-fuzz harness'i, 5GENT model üretimli harness) AYNI koşullarda koşar:
  * hedef modülün kopyası (asıl ağaç değişmez), harness yalnız kopyaya konur;
  * bubblewrap yalıtımı (fivegent/guvenlik/yalitim.py): ağ yok, temiz ortam, yalnız çalışma dizini yazılabilir;
  * aynı süre, aynı -parallel, aynı tohum korpusu (upstream testdata/fuzz varsa);
  * BİLİNEN İMZA SÜZGECİ: her harness'in f.Fuzz çağrısı kaynak düzeyinde `fivegentFuzz(f, ...)` sarıcısına çevrilir.
    Sarıcı paniği yakalar, imzasını (ilk hedef çerçevesi dosya:satır) çıkarır; imza OLCUM_BILINEN_IMZA içindeyse girdiyi
    temiz sayar, değilse paniği aynı değerle yeniden fırlatır. Böylece aynı hata tekrar tekrar bulunmaz ve "benzersiz
    panik" sayısı ölçülebilir. Sarıcı her kola aynen uygulanır.
  * kapsam: koşum sonunda biriken korpus (fuzz önbelleği) aynı süzgeçle `-coverpkg=<modül>/...` altında yeniden oynatılır;
    deyim kapsamı profildeki bloklar birleştirilerek hesaplanır (paket başına aynı payda).

Çökme girdileri yalnız --calisma altında kalır; depoya konmaz.

Örnek:
  python3 fivegent/hedefler_go/olcum.py --hedef ngap --kol duz --sure 600 --calisma /tmp/f5/olcum
"""
import argparse
import json
import os
import re
import shutil
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "fivegent", "guvenlik"))
from fivegent.ajan.go_arka import panik_siniflandir, go_korpus_coz  # noqa: E402

BURASI = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(BURASI, "free5gc", "harness")

# hedef -> modül bilgisi. "upstream": (paket dizini, [fuzz işlevleri]) listesi.
HEDEFLER = {
    "nas": {"kaynak": "/tmp/hedefler/free5gc-nas", "modul": "github.com/free5gc/nas",
            "upstream": [(".", ["FuzzNAS", "FuzzGmmMessageDecode", "FuzzGsmMessageDecode"])],
            "duz": ("message", "FuzzDuzNAS", "nas/zz_duz_nas_test.go")},
    "ngap": {"kaynak": "/tmp/hedefler/free5gc-ngap", "modul": "github.com/free5gc/ngap",
             "upstream": [(".", ["FuzzNGAP"])],
             "duz": (".", "FuzzDuzNGAP", "ngap/zz_duz_ngap_test.go")},
    "pfcp": {"kaynak": "/tmp/hedefler/go-pfcp", "modul": "github.com/wmnsk/go-pfcp",
             "upstream": [("ie", ["FuzzParse", "FuzzParseMultiIEs", "FuzzValueAs"]), ("message", ["FuzzParse"])],
             "duz": ("message", "FuzzDuzPFCP", "pfcp/zz_duz_pfcp_test.go")},
}

GO_ENV = {"GOTOOLCHAIN": "go1.26.2", "GOFLAGS": "-mod=mod", "GOPROXY": "off", "CGO_ENABLED": "1",
          "GOMODCACHE": os.path.expanduser("~/go/pkg/mod")}

SUZGEC_GO = '''// 5GENT ölçüm süzgeci (otomatik eklenir; yalnız kopyada). Bkz. fivegent/hedefler_go/olcum.py.
package %s

import (
	"fmt"
	"os"
	"reflect"
	"regexp"
	"runtime/debug"
	"strings"
	"testing"
)

var fivegentCerceve = regexp.MustCompile(`(?m)^\\s*(\\S+)\\(.*\\)\\s*\\n\\s*(/\\S+\\.go):(\\d+)`)

// fivegentImza: yığın metnindeki ilk "panic(" satırından sonraki ilk gürültüsüz çerçeve (dosya:satır).
func fivegentImza(metin string) string {
	i := strings.Index(metin, "\\npanic(")
	if i < 0 {
		i = strings.Index(metin, "\\tpanic(")
	}
	if i < 0 {
		i = 0
	}
	for _, m := range fivegentCerceve.FindAllStringSubmatch(metin[i:], -1) {
		yol := m[2]
		if strings.Contains(yol, "/src/runtime/") || strings.Contains(yol, "/src/testing/") || strings.Contains(yol, "/src/reflect/") ||
			strings.Contains(yol, "/src/internal/") || m[1] == "panic" {
			continue
		}
		p := strings.Split(yol, "/")
		k := len(p) - 2
		if k < 0 {
			k = 0
		}
		return strings.Join(p[k:], "/") + ":" + m[3]
	}
	return "?"
}

func fivegentSuz() {
	if p := recover(); p != nil {
		imza := fivegentImza(fmt.Sprint(p) + "\\n" + string(debug.Stack()))
		for _, b := range strings.Split(os.Getenv("OLCUM_BILINEN_IMZA"), ",") {
			if b != "" && b == imza {
				return
			}
		}
		panic(fmt.Sprintf("%%v [FIVEGENT_IMZA %%s]", p, imza))
	}
}

func fivegentFuzz(f *testing.F, fn any) {
	v := reflect.ValueOf(fn)
	w := reflect.MakeFunc(v.Type(), func(args []reflect.Value) (out []reflect.Value) {
		defer fivegentSuz()
		out = v.Call(args)
		return out
	})
	f.Fuzz(w.Interface())
}
'''


_RUNTIME_SINIF = [(r"runtime\.goPanicIndex", "go-index-out-of-range"), (r"runtime\.goPanicSlice", "go-slice-bounds-out-of-range"),
                  (r"runtime\.(panicmem|sigpanic)", "go-nil-pointer-dereference"), (r"runtime\.panicdivide", "go-divide-by-zero"),
                  (r"runtime\.panicmakeslicelen|makeslice: len out of range", "go-makeslice-len")]


def sinif_duzelt(cikti, sinif):
    """Kütüphanenin recover ile hataya çevirdiği panikte (NAS) çalışma zamanı iletisi kaybolur; sınıf yığındaki
    runtime.goPanic* çerçevesinden çıkarılır."""
    if sinif not in (None, "go-panic"):
        return sinif
    for d, s in _RUNTIME_SINIF:
        if re.search(d, cikti):
            return s
    return sinif


def _onbellek(calisma, pdir, ad):
    return os.path.join(calisma, "fuzzcache", "%s_%s" % (pdir.replace("/", "_").replace(".", "kok"), ad))


def kaynak_sar(kod):
    """`X.Fuzz(` -> `fivegentFuzz(X, ` (X *testing.F). Sarılan çağrı sayısını da döndürür."""
    return re.subn(r"\b(\w+)\.Fuzz\(", r"fivegentFuzz(\1, ", kod)


def paket_adi(kod):
    m = re.search(r"^\s*package\s+(\w+)", kod, re.M)
    return m.group(1) if m else None


def _yalitim(calisma, okunur):
    import yalitim
    return yalitim.Yalitim([calisma], okunur)


def go(yal, arg, cwd, zaman, env_ek=None):
    """Yalıtılmış `go ...`; (rc, çıktı). Çıktı dosyaya yazılır (bellek sınırı)."""
    import subprocess
    import tempfile
    env = dict(GO_ENV)
    env.update(env_ek or {})
    with tempfile.TemporaryFile() as f:
        p = yal.popen(["go"] + arg, env_ek=env, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        try:
            rc = p.wait(timeout=zaman)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(); rc = -9
        f.seek(0, 2); boy = f.tell(); f.seek(max(0, boy - 3 * 1024 * 1024))
        return rc, f.read().decode("utf-8", "replace")


def kopya_hazirla(hedef, calisma, harnessler):
    """harnessler: [(paket_dizini, kaynak_yolu)]. Kopya + süzgeç dosyaları. Döndürür: kopya yolu."""
    h = HEDEFLER[hedef]
    kopya = os.path.join(calisma, "kopya")
    if os.path.isdir(kopya):
        shutil.rmtree(kopya)
    shutil.copytree(h["kaynak"], kopya, ignore=shutil.ignore_patterns(".git"))
    sarilan_paketler = {}
    for pdir, yol in harnessler:
        hedef_yol = os.path.join(kopya, pdir, os.path.basename(yol))
        kod = open(yol).read()
        kod, n = kaynak_sar(kod)
        open(hedef_yol, "w").write(kod)
        sarilan_paketler[pdir] = paket_adi(kod)
    for pdir in {p for p, _ in harnessler}:
        # upstream dosyaları da kopyada sarılır (aynı süzgeç)
        for f in os.listdir(os.path.join(kopya, pdir)):
            if f.endswith("_test.go") and not f.startswith("zz_fivegent_suzgec"):
                y = os.path.join(kopya, pdir, f)
                kod = open(y).read()
                if "*testing.F" in kod and "fivegentFuzz(" not in kod:
                    kod, _ = kaynak_sar(kod)
                    open(y, "w").write(kod)
                    sarilan_paketler.setdefault(pdir, paket_adi(kod))
    for pdir, ad in sarilan_paketler.items():
        # aynı dizinde iç ve dış test paketi olabilir: her ad için ayrı süzgeç dosyası
        adlar = {ad}
        for f in os.listdir(os.path.join(kopya, pdir)):
            if f.endswith("_test.go") and "fivegentFuzz(" in open(os.path.join(kopya, pdir, f)).read():
                adlar.add(paket_adi(open(os.path.join(kopya, pdir, f)).read()))
        for a in adlar:
            open(os.path.join(kopya, pdir, "zz_fivegent_suzgec_%s_test.go" % a), "w").write(SUZGEC_GO % a)
    return kopya


def _istatistik(out):
    execs = re.findall(r"execs: (\d+)", out)
    yeni = re.findall(r"new interesting: (\d+)", out)
    return (int(execs[-1]) if execs else 0), (int(yeni[-1]) if yeni else 0)


def fuzz_dongu(yal, kopya, pdir, ad, sure, calisma, parallel=2, race=False, durdurma_tekrar=3):
    """Süre dolana kadar fuzz; her çökmede imzayı kaydedip süzgece ekler ve sürdürür."""
    bilinen, cokmeler, toplam_exec, son_yeni, tekrarsiz = [], [], 0, 0, 0
    onbellek = _onbellek(calisma, pdir, ad)
    bas = time.time()
    tur = 0
    while True:
        kalan = int(sure - (time.time() - bas))
        if kalan < 3:
            break
        tur += 1
        arg = ["test", "./" + pdir, "-run=^$", "-fuzz=^%s$" % ad, "-fuzztime=%ds" % kalan, "-parallel=%d" % parallel,
               "-fuzzminimizetime=10s", "-test.fuzzcachedir=" + onbellek]
        if race:
            arg.insert(1, "-race")
        rc, out = go(yal, arg, kopya, kalan + 300, {"OLCUM_BILINEN_IMZA": ",".join(bilinen)})
        e, y = _istatistik(out)
        toplam_exec += e
        son_yeni = max(son_yeni, y)
        b = panik_siniflandir(out, kopya, "zz_")
        m = re.search(r"FIVEGENT_IMZA ([^\]\s]+)\]", out)
        if not b["cokme_var"] and rc == 0:
            break
        if not b["cokme_var"] and rc != 0:
            cokmeler.append({"tur": tur, "durum": "hata", "cikti_sonu": out[-1500:]})
            break
        imza = m.group(1) if m else "/".join((b.get("kaynak_konum") or "?").split("/")[-2:])
        b["hata_sinifi"] = sinif_duzelt(out, b["hata_sinifi"])
        g = re.search(r"Failing input written to (\S+)", out)
        girdi = None
        if g:
            f = os.path.join(kopya, pdir, g.group(1))
            if os.path.exists(f):
                girdi = go_korpus_coz(open(f).read())
                os.makedirs(os.path.join(calisma, "cokme_girdileri"), exist_ok=True)
                shutil.move(f, os.path.join(calisma, "cokme_girdileri", "%s_%02d" % (ad, len(cokmeler) + 1)))
        ilk = next((l.strip() for l in out.splitlines() if l.startswith("panic:") or "DATA RACE" in l), "")
        cokmeler.append({"tur": tur, "saniye": round(time.time() - bas, 1), "imza": imza, "sinif": b["hata_sinifi"],
                         "ilk_satir": ilk[:220], "girdi_hex": girdi.hex() if girdi is not None else None})
        if imza in bilinen:
            tekrarsiz += 1
            if tekrarsiz >= durdurma_tekrar:      # süzgece rağmen aynı imza: imza çıkarılamıyor, döngüyü kır
                break
        else:
            bilinen.append(imza)
    return {"fuzz": ad, "paket": pdir, "sure": sure, "tur": tur, "exec": toplam_exec, "yeni_ilginc": son_yeni,
            "benzersiz_imza": bilinen, "cokmeler": cokmeler}


def kapsam(yal, kopya, hedef, fuzzlar, calisma, bilinen):
    """Biriken korpusu testdata/fuzz altına kopyalayıp yeniden oynatır; birleşik deyim kapsamı döndürür."""
    h = HEDEFLER[hedef]
    paketler = sorted({p for p, _ in fuzzlar})
    for pdir, ad in fuzzlar:
        hedef_d = os.path.join(kopya, pdir, "testdata", "fuzz", ad)
        os.makedirs(hedef_d, exist_ok=True)
        kaynak_d = os.path.join(_onbellek(calisma, pdir, ad), ad)      # -test.fuzzcachedir=<X> -> <X>/<FuzzAd>/
        for f in (os.listdir(kaynak_d) if os.path.isdir(kaynak_d) else []):
            shutil.copy(os.path.join(kaynak_d, f), os.path.join(hedef_d, "k_" + f))
    profil = os.path.join(calisma, "kapsam.out")
    adlar = "|".join(sorted({a for _, a in fuzzlar}))
    rc, out = go(yal, ["test"] + ["./" + p for p in paketler] + ["-run=^(%s)$" % adlar, "-coverpkg=%s/..." % h["modul"],
                                                                 "-coverprofile=" + profil], kopya, 1800,
                 {"OLCUM_BILINEN_IMZA": ",".join(bilinen)})
    if not os.path.exists(profil):
        return {"hata": out[-800:]}
    bloklar = {}
    for satir in open(profil).read().splitlines()[1:]:
        m = re.match(r"(\S+):(\d+\.\d+,\d+\.\d+) (\d+) (\d+)", satir)
        if not m:
            continue
        a = (m.group(1), m.group(2))
        n, c = int(m.group(3)), int(m.group(4))
        o = bloklar.get(a, (n, 0))
        bloklar[a] = (n, max(o[1], c))
    top = sum(n for n, _ in bloklar.values())
    ort = sum(n for n, c in bloklar.values() if c > 0)
    return {"deyim": top, "ortulen": ort, "yuzde": round(100.0 * ort / top, 2) if top else 0.0, "rc": rc,
            "korpus": sum(len(os.listdir(os.path.join(kopya, p, "testdata", "fuzz", a))) for p, a in fuzzlar
                          if os.path.isdir(os.path.join(kopya, p, "testdata", "fuzz", a)))}


def tohumlari_kopyala(hedef, kopya, hedef_fuzzlar):
    """Upstream tohum korpusu (testdata/fuzz/<Ad>) varsa her kolun fuzz işlevine aynen verilir (adil tohum)."""
    kaynak = HEDEFLER[hedef]["kaynak"]
    tohumlar = []
    for kok, _, dosyalar in os.walk(os.path.join(kaynak)):
        if "/testdata/fuzz/" in kok + "/" and ".git" not in kok:
            tohumlar += [os.path.join(kok, f) for f in dosyalar]
    for pdir, ad in hedef_fuzzlar:
        d = os.path.join(kopya, pdir, "testdata", "fuzz", ad)
        os.makedirs(d, exist_ok=True)
        for t in tohumlar:
            y = os.path.join(d, "u_" + os.path.basename(os.path.dirname(t))[:20] + "_" + os.path.basename(t))
            if not os.path.exists(y) and "[]byte(" in open(t, errors="replace").read():
                shutil.copy(t, y)
    return len(tohumlar)


def kol_kos(hedef, kol, sure, calisma, harness=None, race=False, parallel=2):
    """kol: upstream | duz | fivegent (harness=[(paket_dizini, dosya)] verilmeli)."""
    os.makedirs(calisma, exist_ok=True)
    h = HEDEFLER[hedef]
    okunur = [h["kaynak"], os.path.expanduser("~/go/pkg/mod"), KOK]
    yal = _yalitim(calisma, okunur)
    if kol == "upstream":
        fuzzlar = [(p, a) for p, adlar in h["upstream"] for a in adlar]
        harnessler = []
    elif kol == "duz":
        pdir, ad, dosya = h["duz"]
        fuzzlar, harnessler = [(pdir, ad)], [(pdir, os.path.join(HARNESS, dosya))]
    else:
        harnessler = harness or []
        fuzzlar = []
        for pdir, yol in harnessler:
            fuzzlar += [(pdir, a) for a in re.findall(r"func (Fuzz\w+)\(\w+ \*testing\.F\)", open(yol).read())]
    kopya = kopya_hazirla(hedef, calisma, harnessler)
    tohum = 0 if kol == "upstream" else tohumlari_kopyala(hedef, kopya, fuzzlar)
    pay = max(10, int(sure / max(1, len(fuzzlar))))
    sonuc = {"hedef": hedef, "kol": kol, "sure": sure, "race": race, "parallel": parallel, "tohum_dosyasi": tohum,
             "baslangic": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "fuzzlar": []}
    bilinen = []
    for pdir, ad in fuzzlar:
        r = fuzz_dongu(yal, kopya, pdir, ad, pay, calisma, parallel=parallel, race=race)
        sonuc["fuzzlar"].append(r)
        bilinen += [i for i in r["benzersiz_imza"] if i not in bilinen]
    sonuc["exec"] = sum(r["exec"] for r in sonuc["fuzzlar"])
    sonuc["benzersiz_imza"] = bilinen
    if not race:
        sonuc["kapsam"] = kapsam(yal, kopya, hedef, fuzzlar, calisma, bilinen)
    sonuc["bitis"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    json.dump(sonuc, open(os.path.join(calisma, "sonuc.json"), "w"), indent=1, ensure_ascii=False)
    return sonuc


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hedef", choices=sorted(HEDEFLER), required=True)
    p.add_argument("--kol", choices=["upstream", "duz", "fivegent"], required=True)
    p.add_argument("--harness", action="append", default=[], help="paket_dizini:dosya (5GENT kolu)")
    p.add_argument("--sure", type=int, default=600)
    p.add_argument("--parallel", type=int, default=2)
    p.add_argument("--race", action="store_true")
    p.add_argument("--calisma", required=True)
    a = p.parse_args()
    hs = [tuple(x.split(":", 1)) for x in a.harness]
    s = kol_kos(a.hedef, a.kol, a.sure, a.calisma, harness=hs, race=a.race, parallel=a.parallel)
    print(json.dumps({k: s[k] for k in ("hedef", "kol", "exec", "benzersiz_imza")}, ensure_ascii=False))
    print("kapsam:", s.get("kapsam"))


if __name__ == "__main__":
    main()
