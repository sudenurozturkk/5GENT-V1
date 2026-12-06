#!/usr/bin/env python3
"""Gerçek Open5GS işlevlerinde: modelin yazdığı harness (derleme hatasında onarım turlu)
ile elle yazılmış taban harness'in kapsam karşılaştırması. Yalnız açık kaynak, izole sandbox.
Kullanım: evren_open5gs_karsilastir.py <open5gs_dizin> <build_fuzz_dizin> [saniye] [calisma_dizin]
Ortam: FIVEGENT_MODEL_UC / FIVEGENT_MODEL_AD / FIVEGENT_MODEL_ANAHTAR. Anahtar yazdırılmaz."""
import os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_saglayici as ms
import os as _os_y, sys as _sys_y
_sys_y.path.insert(0, _os_y.path.join(_os_y.path.dirname(_os_y.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)

SRC, BLD = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
SURE = int(sys.argv[3]) if len(sys.argv) > 3 else 90
CAL = os.path.abspath(sys.argv[4]) if len(sys.argv) > 4 else "/tmp/fivegent_karsilastir"
os.makedirs(CAL, exist_ok=True)

# Hedefler: (ad, başlık-parçası aralığı [dosya, başlangıç-regex, satır sayısı], taban harness)
HEDEFLER = {
 "ogs_pco_parse": dict(satir=(825, 841), taban=r'''
#include "ogs-proto.h"
int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) {
    ogs_pco_t p; unsigned char b[512];
    if (n < 1) return 0; if (n > sizeof b) n = sizeof b;
    memcpy(b, d, n); ogs_pco_parse(&p, b, (int)n); return 0; }
'''),
 "ogs_fqdn_parse": dict(satir=(765, 769), taban=r'''
#include "ogs-proto.h"
int LLVMFuzzerTestOneInput(const uint8_t *d, size_t n) {
    char dst[600]; char src[512];
    if (n > 256) n = 256; memcpy(src, d, n);
    ogs_fqdn_parse(dst, src, (int)n); return 0; }
'''),
}
KOMUT = ["clang", "-g", "-O1", "-fsanitize=address,fuzzer",
         "-Wno-everything", "-D_FILE_OFFSET_BITS=64", "-DOGS_SBI_COMPILATION", "-pthread"]
for d in ("lib", "lib/proto", "lib/core", "lib/app"):
    KOMUT += ["-I", SRC + "/" + d, "-I", BLD + "/" + d]
KOMUT += ["-I", SRC + "/lib"]
LIBS = ["-Wl,--start-group"] + [BLD + "/lib/%s/lib%s.so.2.8.0" % (a, b) for a, b in
        (("proto", "ogsproto"), ("core", "ogscore"), ("app", "ogsapp"))] + ["-Wl,--end-group",
        "-Wl,-rpath," + ":".join(BLD + "/lib/" + x for x in ("proto", "core", "app")),
        "/usr/lib/x86_64-linux-gnu/libtalloc.so", "/usr/lib/x86_64-linux-gnu/libyaml.so"]

def derle(c_yolu, cikti):
    p = _yalitim.kismi_run(KOMUT + [c_yolu] + LIBS + ["-o", cikti], capture_output=True, text=True)
    return p.returncode, p.stderr

def kos(ikili, ad):
    kor = os.path.join(CAL, "kor_" + ad); os.makedirs(kor, exist_ok=True)
    t = time.time()
    p = _yalitim.kismi_run([ikili, kor, "-max_total_time=%d" % SURE, "-max_len=300", "-print_final_stats=1",
                        "-artifact_prefix=%s/" % CAL, "-timeout=10"], capture_output=True, text=True)
    cikti = p.stdout + p.stderr
    cov = [int(x) for x in re.findall(r"cov: (\d+)", cikti)]
    exe = re.findall(r"stat::number_of_executed_units:\s+(\d+)", cikti)
    asan = re.findall(r"(ERROR: AddressSanitizer: [^\n]+|ERROR: LeakSanitizer[^\n]*|ASSERT[^\n]*|Assertion[^\n]*)", cikti)
    kapan = [l for l in cikti.splitlines() if "assert" in l.lower() and "ogs" in l.lower()][:2]
    return dict(rc=p.returncode, kapsam=(cov[-1] if cov else None), kosum=(int(exe[-1]) if exe else None),
                bulgu=asan[:1] or kapan[:1], sure=round(time.time() - t))

sag = ms.saglayici_sec()
print("saglayici:", sag.ad, "| model:", getattr(sag, "model_ad", "-"), "| süre/koşum:", SURE, "sn")
sonuc = {}
for ad, h in HEDEFLER.items():
    print("\n=== %s ===" % ad)
    bas = open(SRC + "/lib/proto/types.h").read().splitlines()[h["satir"][0] - 1:h["satir"][1]]
    hdr = os.path.join(CAL, ad + "_baslik.h")
    open(hdr, "w").write('#include "ogs-proto.h"\n/* Hedef bildirimleri (Open5GS lib/proto/types.h):\n' + "\n".join(bas) + "\n*/\n")
    taban_c = os.path.join(CAL, ad + "_taban.c"); open(taban_c, "w").write(h["taban"])
    model_c = os.path.join(CAL, ad + "_model.c")
    t = time.time(); kaynak = sag.harness_uret({"ad": ad}, hdr); tur = 0; hata = ""
    for tur in range(1, 4):
        open(model_c, "w").write(kaynak)
        rc, err = derle(model_c, os.path.join(CAL, ad + "_model"))
        if rc == 0: break
        hata = "\n".join(l for l in err.splitlines() if "error" in l)[:900]
        print("  model harness derleme turu %d HATA: %s" % (tur, hata.splitlines()[0] if hata else "?"))
        kaynak = sag.ham_sor("Bu libFuzzer harness derlenmedi. Hatalari duzelt; yalnizca duzeltilmis tek ```c kod blogunu dondur.\n"
                             "--- HARNESS ---\n%s\n--- HATA ---\n%s\n--- BASLIK ---\n%s" % (kaynak, hata, open(hdr).read()))
    else:
        print("  MODEL HARNESS 3 turda derlenemedi"); sonuc[ad] = {"model": "derlenemedi"}; continue
    print("  model harness: derleme tur=%d (%.0f sn dahil model çağrıları)" % (tur, time.time() - t))
    print("  ---- model harness ----\n" + kaynak + "\n  ----")
    rc, err = derle(taban_c, os.path.join(CAL, ad + "_taban"))
    if rc: print("  taban derlenemedi:", err[-300:]); continue
    sonuc[ad] = {"taban": kos(os.path.join(CAL, ad + "_taban"), ad + "_taban"),
                 "model": kos(os.path.join(CAL, ad + "_model"), ad + "_model")}
    for k, v in sonuc[ad].items(): print("  %-6s %s" % (k, v))
print("\nÖZET"); [print(" ", a, v) for a, v in sonuc.items()]
