#!/usr/bin/env python3
"""Model sağlayıcı (ortamdaki FIVEGENT_MODEL_*) ile harness üretimi: model -> derle-tamir -> kısa fuzz.
--yamali: aynı harness yamalı hedefle (-DFIVEGENT_YAMALI) de derlenir; çökme girdisi iki sürümde yeniden oynatılır ve
yamalı sürüm aynı süre fuzz'lanır (Y1/Y2 farklılık testi). Hedef SENTETİKTİR (hedefler/llm_demo). Anahtar çıktıya yazılmaz.

Kullanım: FIVEGENT_MODEL=http python3 fivegent/hat/evren_harness_demo.py [--yamali] [--sure SN]
"""
import glob
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guvenlik"))
import harness_ajani as ha  # noqa: E402
import model_saglayici as ms  # noqa: E402
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hedefler", "llm_demo")
YAMALI = "--yamali" in sys.argv
SURE = int(sys.argv[sys.argv.index("--sure") + 1]) if "--sure" in sys.argv else 60


def fuzz(ikili, d, sure):
    p = _yalitim.kismi_run([ikili, "-runs=100000000", "-max_total_time=%d" % sure, "-max_len=64",
                            "-artifact_prefix=" + d + "/"], capture_output=True, text=True)
    out = p.stdout + p.stderr
    satir = [s for s in out.splitlines() if "ERROR: AddressSanitizer" in s or "SUMMARY" in s or s.startswith("Done ")]
    return p.returncode, satir


def oynat(ikili, girdi):
    p = _yalitim.kismi_run([ikili, girdi], capture_output=True, text=True)
    return p.returncode, "ERROR: AddressSanitizer" in (p.stdout + p.stderr)


def main():
    sag = ms.saglayici_sec()
    print("saglayici:", sag.ad, "| model:", getattr(sag, "model_ad", "-"))
    with tempfile.TemporaryDirectory() as d:
        log = []
        t = time.time()
        try:
            r = ha.harness_uret_ve_derle(H + "/ctx_hedef.c", H + "/ctx_hedef.h", d, log=log, saglayici=sag)
        except NotImplementedError as e:
            print("MODEL HARNESS VERMEDI:", e)
            return 2
        print("\n".join(log))
        print("derleme ok=%s tur=%s süre=%.1f sn" % (r["ok"], r["turlar"], time.time() - t))
        if not r["ok"]:
            print("son hata:", r["son_hata"])
            return 3
        print("--- üretilen harness ---")
        print(open(d + "/harness.c").read())
        kod, satir = fuzz(r["binary"], d, SURE)
        print("[yamasız] fuzz çıkış kodu:", kod)
        print("\n".join(satir)[:600])
        if not YAMALI:
            return 0
        yamali_ikili = os.path.join(d, "fuzz_yamali")
        rc, err = ha._derle(d + "/harness.c", H + "/ctx_hedef.c", H, yamali_ikili, tanimlar=("FIVEGENT_YAMALI",))
        if rc != 0:
            print("yamalı derleme başarısız:", err[-300:])
            return 3
        cokmeler = sorted(glob.glob(os.path.join(d, "crash-*")))
        if cokmeler:
            _, y0 = oynat(r["binary"], cokmeler[0])
            _, y1 = oynat(yamali_ikili, cokmeler[0])
            print("[Y1] çökme girdisi: yamasızda %s, yamalıda %s" % ("çöker" if y0 else "çökmez", "çöker" if y1 else "çökmez"))
        else:
            y0, y1 = False, False
            print("[Y1] yamasızda çökme girdisi yok")
        os.makedirs(d + "/y")
        _, satir2 = fuzz(yamali_ikili, d + "/y", SURE)
        yeni = any("ERROR: AddressSanitizer" in s for s in satir2)
        print("[Y2] yamalı %d sn fuzz: %s" % (SURE, "YENİ ÇÖKME" if yeni else "çökme yok"))
        print("\n".join(s for s in satir2 if s.startswith("Done "))[:200])
        karar = y0 and not y1 and not yeni
        print("KARAR:", "yama doğrulandı (Y1+Y2 geçti)" if karar else "yama doğrulanamadı")
        return 0 if karar else 4


if __name__ == "__main__":
    sys.exit(main())
