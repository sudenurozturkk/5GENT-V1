"""Kapsam geri bildirimi (v0.1): canlı NF'in hangi işlevleri ve satırları ÇALIŞTIRDIĞINI ölçer.

Kapsam ölçümlü anlık görüntü (`kiyas/anlik.kur(..., kapsam=True)`: ASan+UBSan + `-fprofile-instr-generate
-fcoverage-mapping`) her süreçte ve her modülde (open5gs-upfd + libogs*.so) çıkışta bir .profraw yazar. Bu modül:
  birlestir()  -> ham profilleri birikimli tek .profdata'ya katar (ham dosyalar silinir)
  rapor()      -> llvm-cov export'tan, istenen dosyalarda çalışmamış işlevler ve kısmen çalışmış işlevlerin
                  çalışmamış satırları
  metin()      -> ajana verilecek kısa metin
Sınır (28 Kasım ölçümü): sanitizer'ın öldürdüğü süreç profil yazmaz; çöken dizilerin kapsamı sayılmaz.
Modelin ürettiği kod burada çalışmaz: yalnız bizim derlediğimiz ikili ve llvm araçları çalışır.
"""
import glob
import json
import os
import shutil
import subprocess

PROFDATA = shutil.which("llvm-profdata") or "/usr/bin/llvm-profdata"
COV = shutil.which("llvm-cov") or "/usr/bin/llvm-cov"


def kullanilabilir():
    return os.path.exists(PROFDATA) and os.path.exists(COV)


def nesneler(ikili):
    """İkilinin yüklediği, aynı derleme ağacındaki paylaşımlı kitaplıklar (kapsam eşlemeleri onlarda)."""
    kok = os.path.realpath(os.path.join(os.path.dirname(ikili), "..", ".."))
    out = subprocess.run(["ldd", ikili], capture_output=True, text=True).stdout
    yollar = []
    for l in out.splitlines():
        if "=>" in l:
            y = l.split("=>")[1].split("(")[0].strip()
            if y and os.path.realpath(y).startswith(kok + os.sep):
                yollar.append(os.path.realpath(y))
    return sorted(set(yollar))


def birlestir(dizin, cikti):
    """dizin/*.profraw + (varsa) cikti -> cikti. Dönüş: (cikti ya da None, katılan ham dosya sayısı)."""
    ham = sorted(glob.glob(os.path.join(dizin, "*.profraw")))
    ham = [h for h in ham if os.path.getsize(h) > 0]
    if not ham:
        return (cikti if os.path.exists(cikti) else None), 0
    gec = cikti + ".yeni"
    komut = [PROFDATA, "merge", "-sparse", "-o", gec] + ham + ([cikti] if os.path.exists(cikti) else [])
    r = subprocess.run(komut, capture_output=True, text=True)
    if r.returncode != 0:
        return (cikti if os.path.exists(cikti) else None), 0
    os.replace(gec, cikti)
    for h in glob.glob(os.path.join(dizin, "*.profraw")):
        os.remove(h)
    return cikti, len(ham)


def _goreli(yol, kaynak):
    y = os.path.realpath(yol)
    k = os.path.realpath(kaynak)
    return os.path.relpath(y, k) if y.startswith(k + os.sep) else None


def _secili(rel, dosyalar):
    if rel is None or not rel.endswith(".c"):
        return False
    if not dosyalar:
        return True
    return any(rel == d or rel.startswith(d.rstrip("/") + "/") or rel.endswith("/" + d) or d == os.path.basename(rel)
               for d in dosyalar)


def disa_aktar(ikili, profdata):
    komut = [COV, "export", ikili] + sum([["-object", o] for o in nesneler(ikili)], []) + \
        ["-instr-profile", profdata, "-skip-expansions"]
    r = subprocess.run(komut, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("llvm-cov export başarısız: %s" % r.stderr[-400:])
    return json.loads(r.stdout)["data"][0]


def rapor(ikili, profdata, kaynak, dosyalar=None, veri=None):
    """dosyalar: kaynak köküne göreli yol, dizin ya da dosya adı listesi (boş = tüm hedef .c dosyaları)."""
    e = veri or disa_aktar(ikili, profdata)
    ozet, islevler = [], []
    for f in e["files"]:
        rel = _goreli(f["filename"], kaynak)
        if _secili(rel, dosyalar):
            s = f["summary"]
            ozet.append({"dosya": rel, "satir": [s["lines"]["covered"], s["lines"]["count"]],
                         "islev": [s["functions"]["covered"], s["functions"]["count"]]})
    gorulen = set()
    for fn in e["functions"]:
        rel = _goreli(fn["filenames"][0], kaynak)
        if not _secili(rel, dosyalar):
            continue
        ad = fn["name"].split(":")[-1]
        if (rel, ad) in gorulen:
            continue
        gorulen.add((rel, ad))
        kod = [r for r in fn["regions"] if r[5] == 0 and r[7] == 0]
        eksik = sorted({r[0] for r in kod if r[4] == 0})
        islevler.append({"dosya": rel, "islev": ad, "satir": fn["regions"][0][0] if fn["regions"] else 0,
                         "cagri": fn["count"], "bolge": [len(kod) - len([r for r in kod if r[4] == 0]), len(kod)],
                         "calismayan_satirlar": eksik})
    ozet.sort(key=lambda x: x["dosya"])
    islevler.sort(key=lambda x: (x["dosya"], x["satir"]))
    return {"dosyalar": ozet, "islevler": islevler}


def calisan_islevler(r):
    return {(x["dosya"], x["islev"]) for x in r["islevler"] if x["cagri"] > 0}


def metin(r, islev=None, en_cok=40, olculmeyen=0, olculen=0):
    """Ajan için kısa metin. islev verilirse yalnız onun çalışmamış satırları."""
    if islev:
        b = [x for x in r["islevler"] if x["islev"] == islev]
        if not b:
            return "işlev kapsam verisinde yok: %s (ad tam olmalı; dosya kapsam dışında olabilir)" % islev
        x = b[0]
        return ("%s (%s:%d): %d kez çağrıldı; kod bölgeleri %d/%d çalıştı.\nHİÇ ÇALIŞMAMIŞ satırlar (dallar): %s" % (
            x["islev"], x["dosya"], x["satir"], x["cagri"], x["bolge"][0], x["bolge"][1],
            ", ".join(map(str, x["calismayan_satirlar"][:60])) or "yok"))
    satir = ["KAPSAM (bu koşumda ölçülen %d temiz dizi birikimli; çöken %d dizinin kapsamı ölçülemez):" % (olculen, olculmeyen)]
    for d in r["dosyalar"]:
        satir.append("  %-34s satır %d/%d (%%%d), işlev %d/%d" % (d["dosya"], d["satir"][0], d["satir"][1],
                                                               100 * d["satir"][0] // max(1, d["satir"][1]), d["islev"][0], d["islev"][1]))
    hic = [x for x in r["islevler"] if x["cagri"] == 0]
    kismi = sorted([x for x in r["islevler"] if x["cagri"] > 0 and x["calismayan_satirlar"]],
                   key=lambda x: -len(x["calismayan_satirlar"]))
    satir.append("HİÇ ÇALIŞMAMIŞ işlevler (%d; ilk %d):" % (len(hic), min(len(hic), en_cok)))
    satir += ["  %s:%d %s" % (x["dosya"], x["satir"], x["islev"]) for x in hic[:en_cok]]
    satir.append("KISMEN çalışmış işlevler (en çok çalışmamış dalı olanlar; ayrıntı: kapsam_raporu(islev=...)):")
    satir += ["  %s:%d %s  bölge %d/%d, çalışmamış satır örnekleri: %s" % (
        x["dosya"], x["satir"], x["islev"], x["bolge"][0], x["bolge"][1], ", ".join(map(str, x["calismayan_satirlar"][:8])))
        for x in kismi[:en_cok // 2]]
    return "\n".join(satir)
