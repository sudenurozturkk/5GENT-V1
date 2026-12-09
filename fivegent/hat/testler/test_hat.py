#!/usr/bin/env python3
"""
test_hat.py — 5GENT hat bileşenlerinin birim testleri.

Koşum: python3 fivegent/hat/testler/test_hat.py
Kapsam:
  (1) Sınıflandırıcı: hazır (canned) ASan çıktıları -> doğru alanlar.
      - heap-buffer-overflow WRITE
      - heap-use-after-free (tahsis + serbest çerçeveleri)
      - temiz çıktı (çökme yok)
  (2) Harness ajanı tamir döngüsü: kasıtlı eksik-include harness -> derleyici
      hatası -> tamir kuralı başlığı ekler -> ikinci turda derlenir.
  (3) Doğrulayıcı: harness içi çökme -> yanlış-alarm; hedef içi WRITE -> gerçek aday.
"""
import os, sys, tempfile, shutil, subprocess

BURASI = os.path.dirname(os.path.abspath(__file__))
HAT = os.path.dirname(BURASI)
sys.path.insert(0, HAT)
import siniflandirici, harness_ajani, dogrulayici


def _clang_asan_var():
    """clang + ASan + libFuzzer çalışma zamanı var mı? (test_harness_ajani ile
    aynı ölçüt). Taze sandbox'ta runtime olmayabilir; o zaman derleme-bağımlı
    adımlar ATLANIR (başka test dosyaları da bu durumu atlar)."""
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

HEDEF_C = os.path.join(HAT, "hedefler", "sbi_parca_hedef.c")
HEDEF_H = os.path.join(HAT, "hedefler", "sbi_parca_hedef.h")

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


# --- (1) sınıflandırıcı ---
ASAN_HEAP_WRITE = """
==123==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x50c0000000c0 at pc 0x55 bp 0x7f sp 0x7f
WRITE of size 8 at 0x50c0000000c0 thread T0
    #0 0x4ad in __asan_memcpy (/x/fuzz_binary+0x4ad)
    #1 0x513 in sbi_parca_ayristir /x/sbi_parca_hedef.c:71:31
    #2 0x5aa in LLVMFuzzerTestOneInput /x/harness.c:7:5
0x50c0000000c0 is located 0 bytes after 192-byte region
allocated by thread T0 here:
    #0 0x4f in __asan_calloc (/x/fuzz_binary+0x4f)
    #1 0x4aa in sbi_parca_ayristir /x/sbi_parca_hedef.c:41:32
SUMMARY: AddressSanitizer: heap-buffer-overflow /x/sbi_parca_hedef.c:71:31 in sbi_parca_ayristir
"""

ASAN_UAF = """
==9==ERROR: AddressSanitizer: heap-use-after-free on address 0x60 at pc 0x55
READ of size 4 at 0x60 thread T0
    #0 0x4ad in __asan_memcpy (/x/bin+0x4ad)
    #1 0x513 in hedef_oku /x/kaynak.c:20:9
freed by thread T0 here:
    #0 0x4f in __asan_free (/x/bin+0x4f)
    #1 0x4aa in hedef_sil /x/kaynak.c:15:5
allocated by thread T0 here:
    #0 0x4f in __asan_malloc (/x/bin+0x4f)
    #1 0x4aa in hedef_ac /x/kaynak.c:10:5
SUMMARY: AddressSanitizer: heap-use-after-free /x/kaynak.c:20:9 in hedef_oku
"""

# libFuzzer deadly-signal / abort (ogs_assert): bellek bozulmasi DEGIL.
ABORT_CIKTI = """
multipart: yinelenen Content-Type -> ogs_assert(0) basarisiz.
==4567==ERROR: libFuzzer: deadly signal
    #0 0x5a in __sanitizer_print_stack_trace
    #1 0x5b in fuzzer::PrintStackTrace()
    #2 0x5c in abort
    #3 0x5d in on_header_value /x/open5gs_kaynak/multipart_parser.c:210:5
    #4 0x5e in LLVMFuzzerTestOneInput /x/harness.c:12:5
SUMMARY: libFuzzer: deadly signal
"""

# libFuzzer OOM: kaynak siniri; guvenlik acigi degil.
OOM_CIKTI = """
==99==ERROR: libFuzzer: out-of-memory (used: 2051Mb; limit: 2048Mb)
   To change the out-of-memory limit use -rss_limit_mb=<N>
    #0 0x5a in __sanitizer_print_stack_trace
    #1 0x5b in sbi_tampon_al /x/open5gs_kaynak/sbi.c:88:9
SUMMARY: libFuzzer: out-of-memory
"""


def test_genis_taksonomi():
    print("(1b) Genis cokme taksonomisi")
    a = siniflandirici.siniflandir(ABORT_CIKTI)
    ONAY(a["cokme_var"] is True, "abort -> cokme tespit edildi")
    ONAY(a["kategori"] == "iddia-abort", "abort -> kategori iddia-abort")
    ONAY(a["suclu_cerceve"] == "on_header_value",
         "abort/fuzzer cerceveleri elendi -> suclu uygulama cercevesi")

    o = siniflandirici.siniflandir(OOM_CIKTI)
    ONAY(o["cokme_var"] is True, "OOM -> cokme tespit edildi")
    ONAY(o["kategori"] == "kaynak-oom", "OOM -> kategori kaynak-oom")

    hw = siniflandirici.siniflandir(ASAN_HEAP_WRITE)
    ONAY(hw["kategori"] == "bellek-guvenligi", "heap-overflow -> kategori bellek-guvenligi")


def test_siniflandirici():
    print("(1) Siniflandirici")
    b = siniflandirici.siniflandir(ASAN_HEAP_WRITE)
    ONAY(b["hata_sinifi"] == "heap-buffer-overflow", "heap-overflow sinifi")
    ONAY(b["erisim"] == "WRITE" and b["eri_boyut_bayt"] == 8, "WRITE/boyut")
    ONAY(b["suclu_cerceve"] == "sbi_parca_ayristir", "suclu cerceve (interceptor elendi)")
    ONAY(b["kaynak_konum"].endswith("sbi_parca_hedef.c:71:31"), "kaynak konum")
    ONAY(b["tahsis_cerceve"] and b["tahsis_cerceve"]["fonksiyon"] == "sbi_parca_ayristir",
         "tahsis cercevesi")
    ONAY(b["stack_hash"] and len(b["stack_hash"]) == 12, "stack-hash uretildi")
    ONAY("yuksek-triaj" in b["somurulebilirlik_sezgisi"], "triaj sezgisi (heap write)")

    z = siniflandirici.siniflandir("../lib/asn1c/common/aper_opentype.c:43:6: runtime error: applying zero offset to null pointer\n"
                                   "    #0 0x7f in aper_open_type_get_simple ../lib/asn1c/common/aper_opentype.c:43:6\n")
    ONAY(z["hata_sinifi"] == "ub-pointer-overflow" and z["kategori"] == "tanimsiz-davranis",
         "UBSan NULL+0 işaretçi aritmetiği bellek-guvenligi sayılmaz")
    n = siniflandirici.siniflandir("x.c:5:3: runtime error: member access within null pointer of type 'struct s'\n")
    ONAY(n["hata_sinifi"] == "ub-null-pointer" and n["kategori"] == "bellek-guvenligi", "NULL üzerinden erişim bellek-guvenligi kalır")

    u = siniflandirici.siniflandir(ASAN_UAF)
    ONAY(u["hata_sinifi"] == "heap-use-after-free", "UAF sinifi")
    ONAY(u["serbest_cerceve"] and u["serbest_cerceve"]["fonksiyon"] == "hedef_sil",
         "freed-by cercevesi")
    ONAY(u["tahsis_cerceve"] and u["tahsis_cerceve"]["fonksiyon"] == "hedef_ac",
         "allocated-by cercevesi")

    t = siniflandirici.siniflandir("Done 1000 runs; no crashes.")
    ONAY(t["cokme_var"] is False, "temiz cikti -> cokme yok")


# --- (2) harness ajanı tamir döngüsü ---
def test_tamir_dongusu():
    print("(2) Harness ajani tamir dongusu")
    if not _clang_asan_var():
        print("  [ATLANDI] clang+ASan yok (apt-get install libclang-rt-18-dev)")
        return
    with tempfile.TemporaryDirectory() as d:
        log = []
        # ilk_atis_eksik=True: include kasitli eksik -> derleme hatasi -> tamir
        r = harness_ajani.harness_uret_ve_derle(
            HEDEF_C, HEDEF_H, d, ilk_atis_eksik=True, log=log)
        ONAY(r["ok"], "eksik-include harness tamir sonrasi derlendi")
        ONAY("hedef-baslik-eklendi" in r["uygulanan_kurallar"], "tamir kurali uygulandi")
        ONAY(r["turlar"] >= 2, "en az iki derleme turu (hata sonra basari)")

        # temiz akış: ilk atışta derlenir (tur==1, tamir yok)
        log2 = []
        r2 = harness_ajani.harness_uret_ve_derle(HEDEF_C, HEDEF_H, d, log=log2)
        ONAY(r2["ok"] and r2["turlar"] == 1, "temiz harness ilk turda derlendi")
        ONAY(r2["uygulanan_kurallar"] == [], "temiz akista tamir gerekmedi")


# --- (3) doğrulayıcı ---
def test_dogrulayici():
    print("(3) Dogrulayici")
    hedef_bulgu = siniflandirici.siniflandir(ASAN_HEAP_WRITE)
    d_hedef = dogrulayici.dogrula(hedef_bulgu, hedef_isaretleri=["sbi_parca_hedef"],
                                  minimize_edildi=True)
    ONAY(d_hedef["etiket"] == "gercek-acik-adayi", "hedef-ici WRITE -> gercek aday")

    # harness içi çökme (suçlu çerçeve harness.c) -> yanlış alarm
    harness_cokme = ASAN_HEAP_WRITE.replace(
        "sbi_parca_ayristir /x/sbi_parca_hedef.c:71:31",
        "LLVMFuzzerTestOneInput /x/harness.c:7:5")
    hb = siniflandirici.siniflandir(harness_cokme)
    d_harness = dogrulayici.dogrula(hb, hedef_isaretleri=["sbi_parca_hedef"])
    ONAY("yanlis-alarm" in d_harness["etiket"], "harness-ici cokme -> yanlis alarm")

    # kategori kapisi: abort/OOM -> bellek-guvenligi disi -> yanlis-alarm
    ab = dogrulayici.dogrula(siniflandirici.siniflandir(ABORT_CIKTI),
                             hedef_isaretleri=["open5gs_kaynak"])
    ONAY("yanlis-alarm" in ab["etiket"] and "iddia-abort" in ab["etiket"],
         "iddia-abort -> bellek-guvenligi disi yanlis-alarm")
    om = dogrulayici.dogrula(siniflandirici.siniflandir(OOM_CIKTI),
                             hedef_isaretleri=["open5gs_kaynak"])
    ONAY("yanlis-alarm" in om["etiket"] and "kaynak-oom" in om["etiket"],
         "OOM -> bellek-guvenligi disi yanlis-alarm")

    # (B1/D3) QuartetFuzz triaj sınıf 3: suçlu çerçeve bağımlı kütüphanede ->
    # "yukari bildir" (hedef bulgusu DEĞİL, harness hatası da DEĞİL).
    lib_cokme = ASAN_HEAP_WRITE.replace(
        "sbi_parca_ayristir /x/sbi_parca_hedef.c:71:31",
        "deflate_fast /x/zlib/deflate.c:1850:9")
    lb = dogrulayici.dogrula(siniflandirici.siniflandir(lib_cokme),
                             hedef_isaretleri=["sbi_parca_hedef"])
    ONAY("kutuphana" in lb["etiket"] and "gercek-acik" not in lb["etiket"],
         "kutuphane cercevesi -> yukari-bildir (gercek-aday DEGIL)")

    # (B3) hedef_isaretleri verilmediyse "gercek-acik-adayi" denmez.
    b3 = dogrulayici.dogrula(hedef_bulgu, minimize_edildi=True)
    ONAY("gercek-acik" not in b3["etiket"] and "belirsiz" in b3["etiket"],
         "hedef isareti yok -> gercek-aday DEGIL, belirsiz (B3)")

    # (B2) reach probe: kapsam_metni verilmezse eski davranis (geriye-uyum).
    b2_eski = dogrulayici.dogrula({"cokme_var": False})
    ONAY(b2_eski["etiket"] == "cokme-yok",
         "B2: kapsam_metni yok -> eski davranis (gerye-uyum)")
    b2_kacti = dogrulayici.dogrula({"cokme_var": False},
                                   hedef_isaretleri=["sbi_parca_hedef"],
                                   kapsam_metni="Done 2000000 runs in 1 second(s)")
    ONAY("reach-miss" in b2_kacti["etiket"],
         "B2: hedef kapsam metninde yok -> reach-miss adayi")
    b2_eristi = dogrulayici.dogrula({"cokme_var": False},
                                    hedef_isaretleri=["sbi_parca_hedef"],
                                    kapsam_metni="cov: sbi_parca_hedef x42")
    ONAY(b2_eristi["etiket"] == "cokme-yok (hedefe erisildi)",
         "B2: hedef kapsam metninde goruldu -> hedefe erisildi")


# --- (4) orkestratör çökme tespiti (inceleme A1 regresyon kapısı) ---
def test_cokme_tespit():
    print("(4) hat.py cokme tespiti (ASan-disi cokmeler de yakalanir)")
    import hat
    ONAY(hat._cokme_tespit("ERROR: AddressSanitizer: heap-buffer-overflow", None),
         "ASan hata satiri -> cokme")
    # ogs_assert/abort: ASan YOK, yalnız deadly signal -> ESKIDEN kacirilirdi (A1)
    ONAY(hat._cokme_tespit(
            "multipart: ogs_assert(0)\n==4==ERROR: libFuzzer: deadly signal\n", None),
         "libFuzzer deadly signal (abort) -> cokme (A1 duzeltmesi)")
    ONAY(hat._cokme_tespit("==5==ERROR: libFuzzer: out-of-memory\n", None),
         "libFuzzer OOM -> cokme")
    ONAY(hat._cokme_tespit("Done 10 runs\n", "/tmp/crash-abc"),
         "artefakt varligi -> cokme (metin sade olsa da)")
    ONAY(not hat._cokme_tespit("Done 2000000 runs; no crashes.\n", None),
         "temiz kosu (artefakt yok, isaret yok) -> cokme yok")


if __name__ == "__main__":
    test_siniflandirici()
    test_genis_taksonomi()
    test_tamir_dongusu()
    test_dogrulayici()
    test_cokme_tespit()
    print("\n==> GECEN: %d  KALAN: %d" % (_gecen, _kalan))
    sys.exit(0 if _kalan == 0 else 1)
