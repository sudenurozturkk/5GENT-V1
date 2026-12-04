#!/usr/bin/env python3
"""
test_durumlu.py — 5GENT durumlu (stateful) demo birim testleri.

Koşum: python3 fivegent/hat/testler/test_durumlu.py
Kapsam:
  (A) durum_dizileyici: erisim_dizisi / tel_kodla / tohum_uret / dizi_simule
      (saf Python; ulaşma dizisi derin duruma varır, taşma koşulu doğru kurulur,
      sıra-dışı tek mesaj reddedilir).
  (B) Uçtan uca (clang+ASan): DURUMLU sürücü + YAMASIZ -> taşma; + YAMALI -> yok;
      DURUMSUZ sürücü + YAMASIZ -> yok (derin duruma ulaşılamaz = stateful tezi).
  (C) Üretilen gerçek ASan çökmesi [4] sınıflandırıcı + [5] doğrulayıcıdan geçer.

Not: (B) clang+ASan+libFuzzer ister. Yoksa:
     sudo apt-get update && sudo apt-get install -y libclang-rt-18-dev
"""
import os, sys, tempfile, shutil, subprocess

BURASI = os.path.dirname(os.path.abspath(__file__))
HAT = os.path.dirname(BURASI)
sys.path.insert(0, HAT)
DEMO = os.path.join(HAT, "hedefler", "durumlu_demo")
sys.path.insert(0, DEMO)
import durum_dizileyici as dz
import siniflandirici
import dogrulayici

NF_C = os.path.join(DEMO, "nf_oturum.c")
NF_HARNESS = os.path.join(DEMO, "nf_harness.c")

_gecen = 0
_kalan = 0
_atlanan = 0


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


# --- (A) durum modeli (saf Python) ---
def test_durum_modeli():
    print("\n[A] durum_dizileyici: durum modeli (saf Python)")
    ONAY(dz.erisim_dizisi(dz.DURUM_OTURUM) == [dz.MSJ_KAYIT, dz.MSJ_KIMLIK,
         dz.MSJ_OTURUM_KUR], "erisim_dizisi OTURUM = [KAYIT,KIMLIK,OTURUM_KUR]")
    ONAY(dz.erisim_dizisi(dz.DURUM_INIT) == [], "erisim_dizisi INIT = []")
    ONAY(dz.erisim_dizisi(dz.DURUM_KAYITLI) == [dz.MSJ_KAYIT],
         "erisim_dizisi KAYITLI = [KAYIT]")

    # tel_kodla: [tip][uzunluk BE][govde]
    tel = dz.tel_kodla([(dz.MSJ_KAYIT, b""), (dz.MSJ_OTURUM_GUNCELLE, b"AB")])
    ONAY(tel == bytes([0x01, 0x00, 0x00, 0x04, 0x00, 0x02]) + b"AB",
         "tel_kodla biçimi dogru")

    # tohum_uret(64) > KAP(32) -> taşma koşulu derin durumda kurulur.
    sim = dz.dizi_simule(dz.tohum_uret(64))
    ONAY(sim["ulasti_derin"] and sim["tasma_kosulu"] and sim["reddedilen"] == 0,
         "tohum_uret(64): derin duruma varir, tasma kosulu kurulur")

    # tohum_uret(16) <= KAP -> derin duruma varir ama taşma yok (sınır).
    sim2 = dz.dizi_simule(dz.tohum_uret(16))
    ONAY(sim2["ulasti_derin"] and not sim2["tasma_kosulu"],
         "tohum_uret(16): derin duruma varir, tasma YOK (sinir)")

    # Stateful tezi (Python düzeyinde): tek OTURUM_GUNCELLE mesajı INIT'te reddedilir,
    # derin duruma ulaşılamaz -> taşma koşulu kurulamaz.
    tek = dz.tel_kodla([(dz.MSJ_OTURUM_GUNCELLE, b"A" * 64)])
    simtek = dz.dizi_simule(tek)
    ONAY(not simtek["ulasti_derin"] and not simtek["tasma_kosulu"]
         and simtek["reddedilen"] == 1,
         "tek OTURUM_GUNCELLE (durumsuz) -> reddedilir, derin duruma ulasilamaz")

    # Yanlış sıra: KIMLIK önce gelirse reddedilir.
    yanlis = dz.tel_kodla([(dz.MSJ_KIMLIK, b""), (dz.MSJ_KAYIT, b"")])
    simy = dz.dizi_simule(yanlis)
    ONAY(simy["son_durum"] == dz.DURUM_KAYITLI and simy["reddedilen"] == 1,
         "yanlis sira (KIMLIK once) -> ilki reddedilir")


# --- (B) uçtan uca derleme + çalıştırma (clang+ASan) ---
def _derle(d, cikti, extra):
    cmd = (["clang", "-g", "-O1", "-fsanitize=address,fuzzer", "-I", DEMO]
           + extra + [NF_HARNESS, NF_C, "-o", os.path.join(d, cikti)])
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode == 0, os.path.join(d, cikti)


def _kos(binary, girdi_yolu):
    """binary'yi tek girdiyle koşar. (cokme, metin) döndürür."""
    p = subprocess.run([binary, "-runs=0", girdi_yolu],
                       capture_output=True, text=True)
    metin = p.stdout + "\n" + p.stderr
    return ("ERROR: AddressSanitizer" in metin), metin


def test_e2e():
    global _atlanan
    print("\n[B] uçtan uca: durumlu vs durumsuz sürücü (clang+ASan)")
    if not _clang_asan_var():
        _atlanan += 1
        print("  [ATLANDI] clang+ASan yok (sudo apt-get install libclang-rt-18-dev)")
        return
    with tempfile.TemporaryDirectory() as d:
        tasma = os.path.join(d, "tasma.bin")
        open(tasma, "wb").write(dz.tohum_uret(64))
        duz = os.path.join(d, "duz64.bin")
        open(duz, "wb").write(b"A" * 64)

        ok1, b_yamasiz = _derle(d, "durumlu_yamasiz", [])
        ok2, b_yamali = _derle(d, "durumlu_yamali", ["-DNF_YAMALI"])
        ok3, b_durumsuz = _derle(d, "durumsuz", ["-DDURUMSUZ"])
        ONAY(ok1 and ok2 and ok3, "üç sürücü derlendi")
        if not (ok1 and ok2 and ok3):
            return

        c1, metin1 = _kos(b_yamasiz, tasma)
        ONAY(c1 and "stack-buffer-overflow" in metin1,
             "DURUMLU + YAMASIZ -> stack-buffer-overflow (gerçek çökme)")

        c2, _ = _kos(b_yamali, tasma)
        ONAY(not c2, "DURUMLU + YAMALI -> çökme yok (guard = regresyon ayraci)")

        c3, _ = _kos(b_durumsuz, duz)
        ONAY(not c3,
             "DURUMSUZ + YAMASIZ -> çökme yok (derin duruma ulaşilamaz: stateful tezi)")

        # (C) Gerçek çökme [4]/[5]'ten geçer.
        bulgu = siniflandirici.siniflandir(metin1)
        ONAY(bulgu["kategori"] == "bellek-guvenligi"
             and bulgu["hata_sinifi"] == "stack-buffer-overflow",
             "[4] sınıflandırıcı: bellek-guvenligi / stack-buffer-overflow")
        dog = dogrulayici.dogrula(bulgu, hedef_isaretleri=["nf_oturum", "nf_harness"],
                                  minimize_edildi=True)
        ONAY(dog["etiket"] == "gercek-acik-adayi",
             "[5] doğrulayıcı: gerçek-açık-adayı")


# --- (D) durum-farkındalıklı mutasyon (saf Python) ---
def test_mutasyon():
    import random
    print("\n[D] durum-farkindalikli (AFLNet-benzeri) mutasyon (saf Python)")

    temel = dz.tohum_uret(guncelleme_boyu=dz.NF_PROFIL_KAP * 2)

    # tel_coz prefiks iskeletini dogru cozer.
    kayitlar = dz.tel_coz(temel)
    tipler = [t for t, _ in kayitlar]
    ONAY(tipler == [dz.MSJ_KAYIT, dz.MSJ_KIMLIK, dz.MSJ_OTURUM_KUR,
         dz.MSJ_OTURUM_GUNCELLE], "tel_coz: temel tohum dogru cozuluyor")

    # Durum-farkindalikli mutant HER ZAMAN derin duruma varir (iskelet korunur).
    rng = random.Random(7)
    hep_derin = True
    tip_korundu = True
    for _ in range(300):
        m = dz.durum_farkindalikli_mutasyon(temel, rng)
        sim = dz.dizi_simule(m)
        if not sim["ulasti_derin"]:
            hep_derin = False
        mt = [t for t, _ in dz.tel_coz(m)]
        if mt != tipler:
            tip_korundu = False
    ONAY(hep_derin, "farkindalikli mutant 300/300 derin duruma varir")
    ONAY(tip_korundu, "farkindalikli mutasyon mesaj-tipi iskeletini korur")

    # Kor-rastgele taban derin duruma ~hic ulasamaz (durum-modelsiz).
    rng2 = random.Random(7)
    kor_derin = sum(
        1 for _ in range(300)
        if dz.dizi_simule(dz.rastgele_tohum(rng2))["ulasti_derin"])
    ONAY(kor_derin == 0, "kor-rastgele 0/300 derin duruma ulasir (durum-modelsiz)")

    # Kampanya deterministik ve tez yonunde (farkindalikli >> kor).
    s1 = dz.mutasyon_kampanyasi(temel, n=200, tohumla=0)
    s2 = dz.mutasyon_kampanyasi(temel, n=200, tohumla=0)
    ONAY(s1 == s2, "mutasyon_kampanyasi deterministik (ayni tohumla=ayni sonuc)")
    ONAY(s1["farkindalikli"]["derin"] == 200 and s1["kor"]["derin"] == 0
         and s1["farkindalikli"]["tasma"] > 0,
         "kampanya: farkindalikli derin=200/tasma>0, kor derin=0 (stateful tezi)")

    # Farkindalikli mutasyon tasma sinirini her iki yonde de ornekler
    # (gövde <= KAP ve > KAP uretir).
    rng3 = random.Random(3)
    buyuk = kucuk = False
    for _ in range(200):
        m = dz.durum_farkindalikli_mutasyon(temel, rng3)
        g = dz.tel_coz(m)[-1][1]
        if len(g) > dz.NF_PROFIL_KAP:
            buyuk = True
        else:
            kucuk = True
    ONAY(buyuk and kucuk,
         "farkindalikli mutasyon tasma sinirini iki yonde ornekler")


# --- (D) parite: tel_coz <-> C nf_harness.c kesme kurali (inceleme C1/D2) ---
_PARITE_SURUCU = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stddef.h>
int LLVMFuzzerTestOneInput(const uint8_t *veri, size_t boy);
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    static uint8_t b[1 << 16];
    size_t n = fread(b, 1, sizeof b, f);
    fclose(f);
    return LLVMFuzzerTestOneInput(b, n);
}
"""
# nf_oturum.h yerine her cagriyi (tip, uzunluk) olarak yazan saplama.
_PARITE_BASLIK = r"""
#ifndef NF_OTURUM_H
#define NF_OTURUM_H
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
typedef struct { int x; } nf_oturum_t;
static inline void nf_oturum_baslat(nf_oturum_t *o) { o->x = 0; }
static inline void nf_mesaj_isle(nf_oturum_t *o, uint8_t tip,
                                 const uint8_t *g, size_t n) {
    (void)o; (void)g; printf("%u %zu\n", (unsigned)tip, n);
}
#endif
"""


def test_parite():
    print("(D) tel_coz <-> C nf_harness.c kesme kurali paritesi")
    cc = shutil.which("clang") or shutil.which("gcc")
    if not cc:
        print("  [ATLANDI] C derleyici yok")
        global _atlanan
        _atlanan += 1
        return
    import random
    d = tempfile.mkdtemp(prefix="fivegent_parite_")
    try:
        open(os.path.join(d, "nf_oturum.h"), "w").write(_PARITE_BASLIK)
        open(os.path.join(d, "surucu.c"), "w").write(_PARITE_SURUCU)
        exe = os.path.join(d, "parite")
        # Tirnakli include once dosyanin kendi klasorune baktigi icin harness'i
        # saplama baslikla ayni klasore kopyala (kaynak degismez).
        shutil.copy(NF_HARNESS, os.path.join(d, "nf_harness.c"))
        p = subprocess.run(
            [cc, os.path.join(d, "nf_harness.c"), os.path.join(d, "surucu.c"),
             "-o", exe],
            capture_output=True, text=True)
        if p.returncode != 0:
            ONAY(False, "parite surucusu derlendi: " + p.stderr[:200])
            return
        rng = random.Random(7)
        vakalar = [b"", b"\x01", b"\x01\x00", b"\x01\x00\x00",
                   b"\x04\x00\x05AB",              # govde kisa -> kesilir
                   b"\x04\x00\x02AB\x01\x00",    # yarim ikinci kayit atlanir
                   b"\x04\xff\xff" + b"A" * 10,    # dev uzunluk -> kalana kesilir
                   dz.tohum_uret(64)]
        for _ in range(300):
            vakalar.append(bytes(rng.randrange(256)
                                 for _ in range(rng.randrange(0, 40))))
        uyumsuz = 0
        for k, v in enumerate(vakalar):
            yol = os.path.join(d, "g%d.bin" % k)
            open(yol, "wb").write(v)
            r = subprocess.run([exe, yol], capture_output=True, text=True)
            c = [tuple(map(int, l.split())) for l in r.stdout.splitlines()]
            py = [(t, len(g)) for t, g in dz.tel_coz(v)]
            if c != py:
                uyumsuz += 1
                print("    uyumsuz girdi=%r C=%r Py=%r" % (v[:16], c[:3], py[:3]))
        ONAY(uyumsuz == 0,
             "tel_coz C nf_harness.c ile %d girdide birebir ayni (sinir vakalari dahil)"
             % len(vakalar))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    test_durum_modeli()
    test_mutasyon()
    test_e2e()
    test_parite()
    print("\n==== SONUÇ: %d geçti, %d kaldı, %d atlandı ====" % (
        _gecen, _kalan, _atlanan))
    sys.exit(0 if _kalan == 0 else 1)


if __name__ == "__main__":
    main()
