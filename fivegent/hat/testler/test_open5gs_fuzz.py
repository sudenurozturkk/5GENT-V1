#!/usr/bin/env python3
"""
test_open5gs_fuzz.py — open5gs_fuzz/siniflandir_dogrula.py glue'sunun birim
testleri. Open5GS'in gerçek in-tree harness yerleşiminde (gerçek kod lib/pfcp,
harness tests/fuzzing/*-fuzz.c) [4]→[5]'in doğru etiketlediğini doğrular.

Koşum: python3 fivegent/hat/testler/test_open5gs_fuzz.py
"""
import os, sys

BURASI = os.path.dirname(os.path.abspath(__file__))
HAT = os.path.dirname(BURASI)
sys.path.insert(0, os.path.join(HAT, "hedefler", "open5gs_fuzz"))
import siniflandir_dogrula as sd   # noqa: E402

_gecen = _kalan = 0
def ONAY(k, ad):
    global _gecen, _kalan
    if k: _gecen += 1; print("  [GECTI] " + ad)
    else: _kalan += 1; print("  [KALDI] " + ad)

# Gerçek ayrıştırıcı (lib/pfcp/message.c) içinde çöken, bütünlüklü ASan izi.
ASAN_HEDEF = """
==42==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x602 at pc 0x55 bp 0x7f sp 0x7f
WRITE of size 4 at 0x602 thread T0
    #0 0x5500aa in ogs_pfcp_parse_msg /src/open5gs/lib/pfcp/message.c:5720:9
    #1 0x5500bb in LLVMFuzzerTestOneInput /src/open5gs/tests/fuzzing/pfcp-message-fuzz.c:160:5
    #2 0x7f00 in __libc_start_main
SUMMARY: AddressSanitizer: heap-buffer-overflow /src/open5gs/lib/pfcp/message.c:5720:9 in ogs_pfcp_parse_msg
"""

# Çökme suçlusu harness dosyasında (tests/fuzzing/*-fuzz.c) -> yanlış-alarm.
ASAN_HARNESS = """
==42==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x602 at pc 0x55 bp 0x7f sp 0x7f
READ of size 8 at 0x602 thread T0
    #0 0x5500aa in parse_pfcp_ies /src/open5gs/tests/fuzzing/pfcp-message-fuzz.c:120:9
    #1 0x5500bb in LLVMFuzzerTestOneInput /src/open5gs/tests/fuzzing/pfcp-message-fuzz.c:160:5
SUMMARY: AddressSanitizer: heap-buffer-overflow /src/open5gs/tests/fuzzing/pfcp-message-fuzz.c:120:9 in parse_pfcp_ies
"""

TEMIZ = "#165702 DONE cov: 356 ft: 1109 corp: 201/31Kb exec/s: 6373\nDone 165702 runs in 26 second(s)\n"


def main():
    print("(open5gs_fuzz glue)")
    # (1) temiz çıktı -> cokme-yok
    r = sd.calistir(TEMIZ)
    ONAY(not r["bulgu"]["cokme_var"], "temiz libFuzzer ciktisi -> cokme yok")
    ONAY(r["dogrulama"]["etiket"] == "cokme-yok", "temiz -> [5] cokme-yok")

    # (2) gerçek ayrıştırıcıda WRITE -> gerçek-aday
    r2 = sd.calistir(ASAN_HEDEF, minimize_edildi=True)
    b2 = r2["bulgu"]
    ONAY(b2["hata_sinifi"] == "heap-buffer-overflow", "sinif heap-buffer-overflow")
    ONAY(b2["erisim"] == "WRITE" and b2["eri_boyut_bayt"] == 4, "WRITE 4 bayt cozuldu")
    ONAY("message.c" in (b2["kaynak_konum"] or ""), "suclu konum lib/pfcp/message.c")
    ONAY(r2["dogrulama"]["etiket"] == "gercek-acik-adayi",
         "gercek ayristiricida WRITE -> gercek-aday")

    # (3) harness içi çökme -> yanlış-alarm
    r3 = sd.calistir(ASAN_HARNESS)
    ONAY("yanlis-alarm" in r3["dogrulama"]["etiket"],
         "harness dosyasinda cokme -> yanlis-alarm")

    # (4) Regresyon (26 Kasım): tamponu HARNESS ayırdıysa (boyut sözleşmesi şüphesi) ve suçlu
    # çerçeve ayrıştırıcıdaysa "gercek-acik-adayi" denmez (ogs_extract_digit_from_string vakası).
    ASAN_TAMPON = """==1==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x502 at pc 0x1 bp 0x2 sp 0x3
WRITE of size 1 at 0x502 thread T0
    #0 0x7f in ogs_extract_digit_from_string /x/open5gs/lib/proto/conv.c:41:12
    #1 0x55 in LLVMFuzzerTestOneInput /x/h_model.c:42:5

0x502 is located 0 bytes after 2-byte region [0x500,0x502)
allocated by thread T0 here:
    #0 0x55 in malloc (/x/h+0x1)
    #1 0x56 in LLVMFuzzerTestOneInput /x/h_model.c:20:20

SUMMARY: AddressSanitizer: heap-buffer-overflow /x/open5gs/lib/proto/conv.c:41:12 in ogs_extract_digit_from_string
"""
    r4 = sd.calistir(ASAN_TAMPON)
    ONAY(r4["dogrulama"]["etiket"].startswith("belirsiz (tampon harness"),
         "tampon harness'te tahsisli -> belirsiz (sozlesme dogrulanmali), gercek-aday degil")
    # (5) Regresyon (26 Kasım): LSan özeti sayıyla başlar; sınıf "103" olmamalı ve sızıntı
    # "gercek-acik-adayi" etiketi almamalı.
    ASAN_SIZINTI = """=================================================================
==746==ERROR: LeakSanitizer: detected memory leaks

Direct leak of 103 byte(s) in 1 object(s) allocated from:
    #0 0x55 in malloc (/x/h+0x1)
    #1 0x7f in ogs_talloc_zero_size /x/open5gs/lib/core/ogs-memory.c:83:11
    #2 0x7f in ogs_amf_id_to_string /x/open5gs/lib/proto/types.c:268:11
    #3 0x55 in LLVMFuzzerTestOneInput /x/h_model.c:45:17

SUMMARY: AddressSanitizer: 103 byte(s) leaked in 1 allocation(s).
"""
    r5 = sd.calistir(ASAN_SIZINTI)
    ONAY(r5["bulgu"]["hata_sinifi"] == "memory-leak", "LSan ozeti: sinif memory-leak (103 degil)")
    ONAY("yanlis-alarm" in r5["dogrulama"]["etiket"], "sizinti -> gercek-aday degil, yanlis-alarm")
    print("\n==> GECEN: %d  KALAN: %d" % (_gecen, _kalan))
    sys.exit(0 if _kalan == 0 else 1)


if __name__ == "__main__":
    main()
