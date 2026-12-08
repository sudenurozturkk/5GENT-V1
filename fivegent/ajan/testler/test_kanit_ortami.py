#!/usr/bin/env python3
"""Kanıt ortamı testleri: UBSan sınıflandırma + K2, ağ fonksiyonu (src/<nf>) bağlama, gerçek UBSan yakalama.
Gerçek derleme ağaçları yoksa ilgili kısımlar ATLANIR (atlandığı açıkça yazılır)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hat"))
from test_ajan import ONAY, kaynak_agaci                      # noqa: E402
import test_ajan                                              # noqa: E402
import siniflandirici                                         # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle      # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator               # noqa: E402

PROFIL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profiller")


def test_ubsan_siniflandirma():
    print("\n[U1] UBSan sınıflandırma")
    s = siniflandirici.siniflandir(
        "/o/lib/core/ogs-conv.c:133:23: runtime error: shift exponent 64 is too large for 64-bit type 'uint64_t'\n"
        "    #0 0x55 in ogs_buffer_to_uint64 /o/lib/core/ogs-conv.c:133:23\n    #1 0x55 in LLVMFuzzerTestOneInput /h/h01.c:9:5\n")
    ONAY(s["hata_sinifi"] == "ub-shift" and s["kategori"] == "tanimsiz-davranis", "kaydırma UB -> tanımsız davranış")
    ONAY(s["kaynak_konum"].endswith("ogs-conv.c:133:23") and s["suclu_cerceve"] == "ogs_buffer_to_uint64", "konum ve suçlu çerçeve")
    s = siniflandirici.siniflandir("/a/x.c:5:9: runtime error: index 9 out of bounds for type 'int[8]'\n    #0 0x1 in f /a/x.c:5:9\n")
    ONAY(s["hata_sinifi"] == "ub-index-out-of-bounds" and s["kategori"] == "bellek-guvenligi", "sabit dizi sınır dışı -> bellek güvenliği")
    s = siniflandirici.siniflandir(
        "==1==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x1\nREAD of size 1\n    #0 0x1 in g /a/y.c:3:1\n"
        "/a/y.c:2:1: runtime error: signed integer overflow: 2147483647 + 1\nSUMMARY: AddressSanitizer: heap-buffer-overflow /a/y.c:3:1 in g\n")
    ONAY(s["hata_sinifi"] == "heap-buffer-overflow", "ASan bellek hatası varsa öncelik ASan'da")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        o = Orkestrator({}, AracKutusu(d, d, os.path.join(d, "cal")), os.path.join(d, "cal"))
        ok, ileti = o._k2_suclu({"siniflandirma": {"kategori": "tanimsiz-davranis"}, "yapisal_dogrulama": {"etiket": "belirsiz"}})
        ONAY(ok, "K2 tanımsız davranışı ayrı kanıt sınıfı olarak kabul eder")
        ok, _ = o._k2_suclu({"siniflandirma": {"kategori": "iddia-abort"}, "yapisal_dogrulama": {"etiket": "x"}})
        ONAY(not ok, "K2 iddia/abort'u hâlâ reddeder")
    s = siniflandirici.siniflandir("No LogDomain[id:7] in ../lib/pfcp/context.c:2160\nFATAL: ogs_log_vprintf: Assertion `x' failed.\n")
    ONAY(s["kategori"] == "harness-kurulum", "kurulmamış günlük alanı assert'i harness kurulum hatası sayılır (bulgu değil)")


def test_nf_baglama():
    print("\n[U2] ağ fonksiyonu (src/<nf>) kanıt ortamı")
    p = profil_yukle(os.path.join(PROFIL, "open5gs-nf.json"))
    if not os.path.exists(os.path.join(p["insa"], "src", "mme", "libmme.a")):
        print("  [ATLANDI] Open5GS derleme ağacı yok"); return
    with tempfile.TemporaryDirectory() as d:
        k = AracKutusu(p["kaynak"], p["insa"], d, profil=p)
        b = k._nf_bilgisi("mme")
        ONAY(b and any(x.endswith("libmme.a") for x in b["baglama"]), "MME bağlaması derleme sisteminden çıkarıldı (libmme.a)")
        ONAY(k._nf_icin("ogs_fqdn_parse") is None and k._nf_icin("mme_ue_find_by_imsi_bcd")["nf"] == "mme",
             "lib/ işlevi NF bağlamı almaz; src/mme işlevi alır")
        ONAY((k._nf_icin("ogs_pfcp_far_find_by_pfcp_session_report") or {}).get("nf") == "upf" and
             (k._nf_icin("ogs_gtp2_parse_msg") or {}).get("nf") == "sgwc",
             "protokol kütüphanesi işlevi (lib/pfcp, lib/gtp) onu kullanan NF bağlamıyla derlenir")
        o = Orkestrator({}, k, d)
        ONAY(o.kapsamda_mi("ogs_pfcp_far_find_by_pfcp_session_report"), "lib/pfcp işlevi artık kapsamda (varyant koşumu dersi)")
        hid, ileti = k.harness_derle("mme_ue_find_by_imsi_bcd",
            '#include "ogs-core.h"\n#include "mme-context.h"\n'
            'int LLVMFuzzerInitialize(int *a, char ***b) { ogs_core_initialize(); mme_context_init(); return 0; }\n'
            'int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) { char s[16]; size_t k = n < 15 ? n : 15;\n'
            '  if (!k) return 0; for (size_t i = 0; i < k; i++) s[i] = (char)(48 + d[i] % 10); s[k] = 0;\n'
            '  (void)mme_ue_find_by_imsi_bcd(s); return 0; }\n')
        ONAY(hid is not None and "ağ fonksiyonu: mme" in ileti, "MME koduna bağlı harness derlendi")
        r = k.harness_calistir(hid, 5) if hid else {}
        ONAY(r.get("durum") == "temiz" and (r.get("kosum") or 0) > 1000, "MME kodunda fuzz çalıştı (%s koşum)" % r.get("kosum"))
    with tempfile.TemporaryDirectory() as d:
        p2 = profil_yukle(os.path.join(PROFIL, "open5gs.json"))
        k2 = AracKutusu(p2["kaynak"], p2["insa"], d, profil=p2)
        ONAY(k2._nf_icin("mme_ue_find_by_imsi_bcd") is None, "nf_destegi kapalı profilde NF bağlaması yapılmaz")


def test_gercek_ubsan():
    print("\n[U3] gerçek UBSan yakalama (ogs_buffer_to_uint64, size>8)")
    p = profil_yukle(os.path.join(PROFIL, "open5gs-ubsan.json")) if os.path.exists(os.path.join(PROFIL, "open5gs-ubsan.json")) else None
    if not p or not os.path.exists(os.path.join(p["insa"], "lib", "core", "libogscore.so.2.8.0")):
        print("  [ATLANDI] UBSan derleme ağacı yok"); return
    with tempfile.TemporaryDirectory() as d:
        k = AracKutusu(p["kaynak"], p["insa"], d, profil=p)
        hid, ileti = k.harness_derle("ogs_buffer_to_uint64",
            '#include "ogs-core.h"\nint LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) {\n'
            '  if (n < 1 || n > 16) return 0; uint8_t *b = malloc(n); memcpy(b, d, n);\n'
            '  (void)ogs_buffer_to_uint64(b, (int)n); free(b); return 0; }\n')
        ONAY(hid is not None, "UBSan profiliyle harness derlendi (%s)" % ileti[:80])
        r = k.girdi_dene(hid, "00" * 9) if hid else {}
        s = r.get("siniflandirma") or {}
        ONAY(r.get("durum") == "cokme" and s.get("hata_sinifi") == "ub-shift" and s.get("kategori") == "tanimsiz-davranis",
             "9 baytlık girdide kaydırma UB'si yakalandı: %s %s" % (s.get("hata_sinifi"), s.get("kaynak_konum")))
        r8 = k.girdi_dene(hid, "00" * 8)
        ONAY(r8.get("durum") == "temiz", "8 baytlık girdide UB yok (sınır doğru)")


def test_paylasimli_kutuphane_yamasi():
    print("\n[U4] paylaşımlı kütüphane (lib/pfcp) dosyasının yaması: ODR çakışması kanıtı bozmamalı")
    p = profil_yukle(os.path.join(PROFIL, "open5gs-ubsan.json"))
    if not os.path.exists(os.path.join(p["insa"], "lib", "pfcp", "libogspfcp.so.2.8.0")):
        print("  [ATLANDI] UBSan derleme ağacı yok"); return
    ctx = open(os.path.join(p["kaynak"], "lib", "pfcp", "context.c"), encoding="utf-8", errors="replace").read()
    if "remote_f_teid.len < 5" in ctx:
        print("  [ATLANDI] kaynak ağacında upstream düzeltmesi (28dd8a5c) var; test düzeltme öncesi ağaç ister"); return
    with tempfile.TemporaryDirectory() as d:
        k = AracKutusu(p["kaynak"], p["insa"], d, profil=p)
        y = k.yama_uygula("lib/pfcp/context.c", "    remote_f_teid = error_indication_report->remote_f_teid.data;\n",
                          "    remote_f_teid = error_indication_report->remote_f_teid.data;\n"
                          "    if (error_indication_report->remote_f_teid.len < 9) return NULL;\n")
        ONAY(y.get("yama_id"), "lib/pfcp/context.c yamalı kopyası derlendi")
        h = ('#include "ogs-core.h"\n#include "ogs-pfcp.h"\n'
             'int LLVMFuzzerInitialize(int *a, char ***b) { ogs_core_initialize(); '
             'ogs_log_install_domain(&__ogs_pfcp_domain, "pfcp", OGS_LOG_FATAL); return 0; }\n'
             'int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) { if (n < 1 || n > 64) return 0;\n'
             '  ogs_pfcp_sess_t s; memset(&s, 0, sizeof s); ogs_list_init(&s.far_list);\n'
             '  ogs_pfcp_tlv_error_indication_report_t r; memset(&r, 0, sizeof r); uint8_t *b = malloc(n); memcpy(b, d, n);\n'
             '  r.presence = 1; r.remote_f_teid.presence = 1; r.remote_f_teid.len = n; r.remote_f_teid.data = b;\n'
             '  (void)ogs_pfcp_far_find_by_pfcp_session_report(&s, &r); free(b); return 0; }\n')
        h0, _ = k.harness_derle("ogs_pfcp_far_find_by_pfcp_session_report", h)
        h1, _ = k.harness_derle("ogs_pfcp_far_find_by_pfcp_session_report", h, yama_id=y.get("yama_id"))
        ONAY(k.girdi_dene(h0, "0200000001").get("durum") == "cokme", "yamasız: kısa Remote F-TEID okuma taşması (ASan)")
        ONAY(k.girdi_dene(h1, "0200000001").get("durum") == "temiz" and
             k.girdi_dene(h1, "0100000001c0a80001").get("durum") == "temiz",
             "yamalı: aynı girdi temiz, geçerli girdi temiz (ODR ihlali kanıtı bozmuyor)")


if __name__ == "__main__":
    test_ubsan_siniflandirma(); test_nf_baglama(); test_gercek_ubsan(); test_paylasimli_kutuphane_yamasi()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
