#!/usr/bin/env python3
"""5GENT hata enjeksiyonu taraması.

Her NF için:
  1) sayma koşumu: hangi sistem çağrısı kaç kez çağrılıyor (T saniye içinde)
  2) her çağrı için N = 1..min(sayı, AZAMI_N): o çağrının N'inci kez
     başarısız olduğu bir koşum; çıktı ASan / assert / temiz çıkış olarak
     sınıflandırılır.

ASan raporu çıkan koşumlar ham log olarak saklanır ve sonra 5GENT'ın kendi
siniflandirici.py + dogrulayici.py'sinden geçirilir (ayrı adım).

Kullanım: tara.py <cikti_dizini> <nf_adi>=<ikili>:<config> [...]
"""
import json, os, re, subprocess, sys, time

SHIM = os.path.expanduser("~/fivegent-canli/hata_enjekte.so")
SURE = float(os.environ.get("FI_SURE", "3"))
AZAMI_N = int(os.environ.get("FI_AZAMI_N", "25"))
FONKS = ["socket", "bind", "listen", "connect", "setsockopt", "accept4",
         "getaddrinfo", "pthread_create", "sendmsg", "sendto"]

def kos(ikili, config, ortam_ek, log_yolu):
    ortam = dict(os.environ)
    ortam.update({"ASAN_OPTIONS": "detect_leaks=0:abort_on_error=0:halt_on_error=1",
                  **ortam_ek})
    with open(log_yolu, "w") as lf:
        try:
            p = subprocess.run(["timeout", "-s", "TERM", "-k", "2", str(SURE),
                                "env", "LD_PRELOAD=" + SHIM, ikili, "-c", config],
                               stdout=lf, stderr=subprocess.STDOUT, env=ortam)
            kod = p.returncode
        except Exception as e:
            kod = -999
    metin = open(log_yolu, errors="replace").read()
    return kod, metin

def sinifla(kod, metin):
    if "ERROR: AddressSanitizer" in metin:
        m = re.search(r"ERROR: AddressSanitizer: ([\w-]+)", metin)
        return "ASAN:" + (m.group(1) if m else "?")
    if "runtime error:" in metin:
        return "UBSAN"
    if "Assertion" in metin and "FATAL" in metin:
        return "ASSERT"
    if kod == 124:
        return "CALISIYOR"          # hata tolere edildi, süre doldu
    if kod in (-6, 134):
        return "ABORT"
    if kod in (-11, 139):
        return "SEGV"
    return f"CIKIS:{kod}"

def main():
    cikti = sys.argv[1]
    os.makedirs(cikti, exist_ok=True)
    ozet = []
    for arg in sys.argv[2:]:
        ad, rest = arg.split("=", 1)
        ikili, config = rest.split(":", 1)
        d = os.path.join(cikti, ad); os.makedirs(d, exist_ok=True)
        sayim_yolu = os.path.join(d, "sayim.txt")
        kod, _ = kos(ikili, config, {"FI_COUNT_OUT": sayim_yolu},
                     os.path.join(d, "sayim.log"))
        sayim = {}
        if os.path.exists(sayim_yolu):
            for s in open(sayim_yolu):
                f, n = s.split(); sayim[f] = int(n)
        print(f"[{ad}] sayim: {sayim}", flush=True)
        for f in FONKS:
            for n in range(1, min(sayim.get(f, 0), AZAMI_N) + 1):
                log = os.path.join(d, f"{f}_{n}.log")
                kod, metin = kos(ikili, config,
                                 {"FI_FUNC": f, "FI_NTH": str(n)}, log)
                sinif = sinifla(kod, metin)
                kayit = {"nf": ad, "fonksiyon": f, "n": n, "sinif": sinif,
                         "kod": kod, "log": log}
                ozet.append(kayit)
                if sinif.startswith(("ASAN", "UBSAN", "SEGV")):
                    print(f"  !! {ad} {f}#{n}: {sinif}", flush=True)
                elif sinif not in ("CALISIYOR",):
                    os.remove(log) if sinif.startswith("CIKIS") else None
                if sinif == "CALISIYOR":
                    os.remove(log)
        json.dump(ozet, open(os.path.join(cikti, "ozet.json"), "w"),
                  ensure_ascii=False, indent=1)
    print("BITTI", flush=True)

if __name__ == "__main__":
    main()
