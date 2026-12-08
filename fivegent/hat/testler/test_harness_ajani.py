#!/usr/bin/env python3
"""
test_harness_ajani.py — 5GENT hat bileşeni [2] (Harness Üreten Ajan) için
çok-imzalı harness üretiminin birim testleri.

Koşum: python3 fivegent/hat/testler/test_harness_ajani.py
Kapsam:
  (A) fonksiyon_cozumle: üç tanınan imza ŞEKLİ doğru sınıflanır
      (dogrudan / cikti_argumanli / c_dizge) + tanınmayan imza -> bilinmiyor.
  (B) uret: her şekil için derlenen harness üretilir; tanınmayan şekil LLM
      yuvasına düşer (NotImplementedError).
  (C) Uçtan uca: kapsam-DIŞI çıktı-argümanlı hedefte ajan harness üretir+derler;
      YAMASIZ hedef ASan çökmesi verir, YAMALI hedef vermez (regresyon ayracı).

Not: (B)/(C) clang+ASan+libFuzzer ister. Yoksa:
     apt-get update && apt-get install -y libclang-rt-18-dev
"""
import os, sys, tempfile, shutil, subprocess

BURASI = os.path.dirname(os.path.abspath(__file__))
HAT = os.path.dirname(BURASI)
sys.path.insert(0, HAT)
import harness_ajani as ha

KAPSAM_DISI = os.path.join(HAT, "hedefler", "kapsam_disi")
TLV_C = os.path.join(KAPSAM_DISI, "tlv_ayikla.c")
TLV_H = os.path.join(KAPSAM_DISI, "tlv_ayikla.h")

_gecen = 0
_kalan = 0


def ONAY(kosul, ad):
    global _gecen, _kalan
    if kosul:
        _gecen += 1
        print("  [GECTI] " + ad)
    else:
        _kalan += 1
        print("  [KALDI] " + ad)


def _clang_asan_var():
    if not shutil.which("clang"):
        return False
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "t.c")
        open(c, "w").write(
            "int LLVMFuzzerTestOneInput(const unsigned char*d,unsigned long s)"
            "{return 0;}\n")
        p = subprocess.run(
            ["clang", "-fsanitize=address,fuzzer", c, "-o", os.path.join(d, "t")],
            capture_output=True, text=True)
        return p.returncode == 0


def _yaz_baslik(d, metin):
    yol = os.path.join(d, "h.h")
    open(yol, "w").write(metin)
    return yol


# --- (A) imza şekli çözümleme ---
def test_cozumle_sekiller():
    print("\n[A] fonksiyon_cozumle: imza şekilleri")
    with tempfile.TemporaryDirectory() as d:
        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int ayristir(const uint8_t *v, size_t n);\n"))
        ONAY(c["sekil"] == ha.SEKIL_DOGRUDAN and c["fuzz_uygun"]
             and c["ad"] == "ayristir", "dogrudan (const uint8_t*, size_t)")

        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int tlv_ayikla(const uint8_t *v, size_t n, tlv_kayit_t *o);\n"))
        ONAY(c["sekil"] == ha.SEKIL_CIKTI and c["fuzz_uygun"]
             and c["cikti_tipi"] == "tlv_kayit_t",
             "cikti_argumanli (çıktı tipi çıkarıldı)")

        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int tur_coz(const uint8_t *v, size_t n, struct kayit *o);\n"))
        ONAY(c["sekil"] == ha.SEKIL_CIKTI and c["cikti_tipi"] == "struct kayit",
             "cikti_argumanli (struct tipli)")

        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int dizge_coz(const char *s);\n"))
        ONAY(c["sekil"] == ha.SEKIL_DIZGE and c["fuzz_uygun"],
             "c_dizge (const char*)")

        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int karmasik(int a, void *ctx, float b);\n"))
        ONAY(c["sekil"] == ha.SEKIL_BILINMIYOR and not c["fuzz_uygun"],
             "bilinmiyor -> fuzz_uygun False (LLM yuvası)")

        # Regresyon (26 Kasım): "bilinmiyor" dalı ilk bildirimi (kurucu) seçiyordu.
        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "void ctx_olustur(ctx_t *c);\n"
               "int ctx_ayristir(ctx_t *c, const uint8_t *buf, size_t len, int b);\n"))
        ONAY(c["ad"] == "ctx_ayristir" and not c["fuzz_uygun"],
             "bilinmiyor -> kurucu degil, girdi isleyen fonksiyon secilir")
        c = ha.fonksiyon_cozumle(_yaz_baslik(
            d, "int ctx_ayristir(ctx_t *c, const uint8_t *buf, size_t len, int b);\n"
               "void ctx_free(ctx_t *c);\n"))
        ONAY(c["ad"] == "ctx_ayristir", "bilinmiyor -> yikici sona dusuyor")


# --- (B) üretim ---
def test_uret_sekiller():
    print("\n[B] uret: her şekil için harness gövdesi")
    with tempfile.TemporaryDirectory() as d:
        hb = _yaz_baslik(d, "x")
        s = ha.uret({"ad": "f", "sekil": ha.SEKIL_DOGRUDAN, "fuzz_uygun": True,
                     "cikti_tipi": None}, hb)
        ONAY("f(data, size);" in s, "dogrudan gövde")
        s = ha.uret({"ad": "g", "sekil": ha.SEKIL_CIKTI, "fuzz_uygun": True,
                     "cikti_tipi": "kayit_t"}, hb)
        ONAY("kayit_t cikti;" in s and "g(data, size, &cikti);" in s,
             "cikti_argumanli gövde (yapı sıfırlanır)")
        s = ha.uret({"ad": "h", "sekil": ha.SEKIL_DIZGE, "fuzz_uygun": True,
                     "cikti_tipi": None}, hb)
        ONAY("malloc(size + 1)" in s and "h(s);" in s and "free(s)" in s,
             "c_dizge gövde (NUL-sonlu)")
        try:
            ha.uret({"ad": "z", "sekil": ha.SEKIL_BILINMIYOR, "imza": "bilinmiyor",
                     "fuzz_uygun": False, "cikti_tipi": None}, hb)
            ONAY(False, "bilinmiyor -> NotImplementedError")
        except NotImplementedError:
            ONAY(True, "bilinmiyor -> NotImplementedError (LLM yuvası)")


# --- (C) uçtan uca: kapsam-dışı çıktı-argümanlı hedef ---
def test_e2e_kapsam_disi():
    print("\n[C] uçtan uca: kapsam-DIŞI çıktı-argümanlı hedef")
    if not (os.path.exists(TLV_C) and os.path.exists(TLV_H)):
        ONAY(False, "demo hedefi bulunamadı: " + KAPSAM_DISI)
        return
    if not _clang_asan_var():
        print("  [ATLANDI] clang+ASan yok (apt-get install libclang-rt-18-dev)")
        return
    with tempfile.TemporaryDirectory() as d:
        log = []
        r = ha.harness_uret_ve_derle(TLV_C, TLV_H, d, log=log)
        ONAY(r["ok"] and r["cozum"]["sekil"] == ha.SEKIL_CIKTI,
             "[2] ajanı çıktı-argümanlı imzayı üretip derledi")
        if not r["ok"]:
            print("\n".join("    " + x for x in log))
            return
        # YAMASIZ hedef: aynı üretilen harness ASan çökmesi vermeli.
        harness = os.path.join(d, "harness.c")
        yamasiz = os.path.join(d, "fz_yamasiz")
        yamali = os.path.join(d, "fz_yamali")
        subprocess.run(["clang", "-g", "-O1", "-fsanitize=address,fuzzer",
                        "-I", KAPSAM_DISI, harness, TLV_C, "-o", yamasiz],
                       capture_output=True, text=True)
        subprocess.run(["clang", "-g", "-O1", "-DTLV_YAMALI",
                        "-fsanitize=address,fuzzer", "-I", KAPSAM_DISI,
                        harness, TLV_C, "-o", yamali],
                       capture_output=True, text=True)
        # Taşmayı tetikleyen tek girdi: bildirilen uzunluk 32'yi aşar, gövde dolu.
        tetik = os.path.join(d, "tetik.bin")
        open(tetik, "wb").write(b"\x01\x00\x40" + b"A" * 0x40)
        pz = subprocess.run([yamasiz, tetik], capture_output=True, text=True)
        ONAY("buffer-overflow" in (pz.stdout + pz.stderr),
             "YAMASIZ hedef -> ASan taşması (yeniden-bulundu)")
        pm = subprocess.run([yamali, tetik], capture_output=True, text=True)
        ONAY("buffer-overflow" not in (pm.stdout + pm.stderr),
             "YAMALI hedef -> çökme yok (regresyon ayracı)")


def test_derle_tanimlar():
    """_derle'nin tanimlar parametresi aynı harness'i yamalı hedefle derlemeye yarar (demo --yamali)."""
    if not _clang_asan_var():
        print("  [ATLANDI] clang ASan/libFuzzer yok"); return
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "h.c"), "w").write(
            "#include <stdint.h>\n#include <stddef.h>\nint hedef(void);\n"
            "int LLVMFuzzerTestOneInput(const uint8_t*v,size_t n){(void)v;(void)n;return hedef();}\n")
        open(os.path.join(d, "t.c"), "w").write("#ifdef FIVEGENT_YAMALI\nint hedef(void){return 0;}\n#endif\n")
        rc0, _ = ha._derle(os.path.join(d, "h.c"), os.path.join(d, "t.c"), d, os.path.join(d, "a"))
        rc1, _ = ha._derle(os.path.join(d, "h.c"), os.path.join(d, "t.c"), d, os.path.join(d, "b"), tanimlar=("FIVEGENT_YAMALI",))
        ONAY(rc0 != 0 and rc1 == 0, "tanimlar -D olarak derleyiciye geçiyor")


def main():
    test_cozumle_sekiller()
    test_uret_sekiller()
    test_e2e_kapsam_disi()
    test_derle_tanimlar()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_gecen, _kalan))
    sys.exit(0 if _kalan == 0 else 1)


if __name__ == "__main__":
    main()
