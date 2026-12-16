#!/usr/bin/env python3
"""Düzeltme takibi ve gerçek bileşen kapısı: canlı lab gerektirmeyen birim sınamaları."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import duzeltme_takibi as dt   # noqa: E402
from fivegent.lab import gercek_kapi as gk       # noqa: E402


def _git(d, *a):
    subprocess.run(["git", "-C", d] + list(a), check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                            GIT_COMMITTER_EMAIL="t@t"))


def _depo():
    d = tempfile.mkdtemp(prefix="dt-")
    _git(d, "init", "-q")
    kod = "int f(int *p)\n{\n    int a = 0;\n    int b = 0;\n    int c = 0;\n    ogs_assert(p);\n    return *p + a + b + c;\n}\n\nint g(void)\n{\n    return 1;\n}\n"
    open(os.path.join(d, "a.c"), "w").write(kod)
    _git(d, "add", "a.c")
    _git(d, "commit", "-qm", "taban")
    taban = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return d, taban


def test_satir_ayni_islev_degisti():
    """Koruma satırın ÖNÜNE eklenince satır aynı kalır ama işlev değişir: araç ikisini de raporlamalı."""
    d, taban = _depo()
    s = open(os.path.join(d, "a.c")).read().replace("    int a = 0;\n", "    if (!p) return -1;\n    int a = 0;\n")
    open(os.path.join(d, "a.c"), "w").write(s)
    _git(d, "commit", "-qam", "koruma ekle")
    k = list(dt.izle(d, taban, "HEAD", [{"kimlik": "X", "konum": "a.c:6"}]))[0]
    assert k["sonuc"] == "satir-ayni", k
    assert k["islev"] == "f", k
    assert [c["konu"] for c in k["islevi_degistirenler"]] == ["koruma ekle"], k


def test_satir_degisti_ve_ilgisiz_islev():
    d, taban = _depo()
    s = open(os.path.join(d, "a.c")).read().replace("ogs_assert(p);", "if (!p) return -1;")
    open(os.path.join(d, "a.c"), "w").write(s)
    _git(d, "commit", "-qam", "assert kaldir")
    s = open(os.path.join(d, "a.c")).read().replace("return 1;", "return 2;")
    open(os.path.join(d, "a.c"), "w").write(s)
    _git(d, "commit", "-qam", "g degisti")
    k = list(dt.izle(d, taban, "HEAD", [{"kimlik": "X", "konum": "a.c:6"}]))[0]
    assert k["sonuc"] == "satir-degisti", k
    assert [c["konu"] for c in k["degistirenler"]] == ["assert kaldir"], k
    assert "g degisti" not in [c["konu"] for c in k["islevi_degistirenler"]], k


def test_konum_okunamadi():
    d, taban = _depo()
    assert list(dt.izle(d, taban, "HEAD", [{"kimlik": "X", "konum": "a.c"}]))[0]["sonuc"] == "konum-okunamadi"
    assert list(dt.izle(d, taban, "HEAD", [{"kimlik": "Y", "konum": "a.c:99"}]))[0]["sonuc"] == "satir-yok"


def _sahte_kosu(sonuclar):
    it = iter(sonuclar)
    return lambda *a, **k: next(it)


def test_kapi_hukumleri():
    C = lambda k: {"durum": "altyapi_cokme", "nf": "smf", "konum": "/x/build/../src/smf/n4.c:%s:5" % k}
    T = {"durum": "temiz", "nf": None, "konum": None}
    durumlar = [
        ([C(1), C(1), T, T], "lab-olgusu"),
        ([C(1), C(1), C(1), T], "gercek"),
        ([T, T, T, T], "uretilemedi"),
        ([C(1), C(1), {"durum": "cokme", "nf": "amf", "konum": "/x/src/amf/a.c:7:1"}, T], "farkli-konum"),
    ]
    eski = gk._tek_kosu
    try:
        for sira, beklenen in durumlar:
            gk._tek_kosu = _sahte_kosu(sira)
            r = gk.kapi("insa", "mongod", "/tmp/d.json", tekrar=2, calisma_kok=tempfile.mkdtemp())
            assert r["hukum"] == beklenen, (sira, r["hukum"])
    finally:
        gk._tek_kosu = eski


if __name__ == "__main__":
    n = 0
    for ad, f in sorted(globals().items()):
        if ad.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", ad)
    print("%d/%d geçti" % (n, n))
