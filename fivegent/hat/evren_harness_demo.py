#!/usr/bin/env python3
"""EVREN (ortamdaki FIVEGENT_MODEL_*) ile harness üretimi: model -> derle-tamir -> kısa fuzz.
Hedef SENTETİKTİR (hedefler/llm_demo). Anahtar çıktıya yazılmaz."""
import os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness_ajani as ha, model_saglayici as ms
import os as _os_y, sys as _sys_y
_sys_y.path.insert(0, _os_y.path.join(_os_y.path.dirname(_os_y.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hedefler", "llm_demo")
yamali = "--yamali" in sys.argv
sag = ms.saglayici_sec()
print("saglayici:", sag.ad, "| model:", getattr(sag, "model_ad", "-"))
with tempfile.TemporaryDirectory() as d:
    # ajan şablonla karşılanmayan imzada modele gider; ctx_ayristir 4 argümanlı
    log = []; t = time.time()
    try:
        r = ha.harness_uret_ve_derle(H + "/ctx_hedef.c", H + "/ctx_hedef.h", d, log=log, saglayici=sag)
    except NotImplementedError as e:
        print("MODEL HARNESS VERMEDI:", e); sys.exit(2)
    print("\n".join(log)); print("derleme ok=%s tur=%s süre=%.1f sn" % (r["ok"], r["turlar"], time.time() - t))
    if not r["ok"]: print("son hata:", r["son_hata"]); sys.exit(3)
    print("--- üretilen harness ---"); print(open(d + "/harness.c").read())
    p = _yalitim.kismi_run([r["binary"], "-runs=2000000", "-max_total_time=60", "-max_len=64", "-artifact_prefix=" + d + "/"],
                       capture_output=True, text=True)
    out = p.stdout + p.stderr
    print("fuzz çıkış kodu:", p.returncode)
    print("\n".join(l for l in out.splitlines() if "ERROR: AddressSanitizer" in l or "SUMMARY" in l or "Done " in l)[:600])
