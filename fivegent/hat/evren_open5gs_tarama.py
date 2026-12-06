#!/usr/bin/env python3
"""Gerçek Open5GS işlevlerinde model-harness taraması: model yazar (derleme hatasında onarım),
hat derler, kısa fuzz koşar, çökmeyi [4]/[5] ile etiketler. Yalnız açık kaynak, izole sandbox.
Kullanım: evren_open5gs_tarama.py <open5gs_dizin> <build_fuzz_dizin> <saniye> <calisma_dizin> <islev,islev,...>
Çökme girdileri ÇALIŞMA DİZİNİNDE kalır, depoya konmaz. Anahtar yazdırılmaz."""
import json, os, re, subprocess, sys, time
HAT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HAT); sys.path.insert(0, HAT + "/hedefler/open5gs_fuzz")
import model_saglayici as ms, siniflandir_dogrula as sd
import os as _os_y, sys as _sys_y
_sys_y.path.insert(0, _os_y.path.join(_os_y.path.dirname(_os_y.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)

SRC, BLD = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
SURE, CAL = int(sys.argv[3]), os.path.abspath(sys.argv[4])
ISLEVLER = sys.argv[5].split(",")
os.makedirs(CAL, exist_ok=True)
KOMUT = ["clang", "-g", "-O1", "-fsanitize=address,fuzzer", "-Wno-everything", "-D_FILE_OFFSET_BITS=64",
         "-DOGS_SBI_COMPILATION", "-pthread"]
for d in ("lib", "lib/proto", "lib/core", "lib/app", "lib/crypt"):
    KOMUT += ["-I", SRC + "/" + d, "-I", BLD + "/" + d]
LIBS = (["-Wl,--start-group"] + [BLD + "/lib/%s/lib%s.so.2.8.0" % (a, b) for a, b in
        (("proto", "ogsproto"), ("core", "ogscore"), ("app", "ogsapp"), ("crypt", "ogscrypt"))
        if os.path.exists(BLD + "/lib/%s/lib%s.so.2.8.0" % (a, b))] + ["-Wl,--end-group",
        "-Wl,-rpath," + ":".join(BLD + "/lib/" + x for x in ("proto", "core", "app", "crypt")),
        "/usr/lib/x86_64-linux-gnu/libtalloc.so", "/usr/lib/x86_64-linux-gnu/libyaml.so"])

def bul_bildirim(ad):
    p = subprocess.run(["grep", "-rn", "--include=*.h", "-E", r"\b%s\s*\(" % ad, SRC + "/lib"], capture_output=True, text=True)
    for l in p.stdout.splitlines():
        dosya, no, _ = l.split(":", 2)
        if "/tests/" in dosya: continue
        satirlar = open(dosya).read().splitlines(); no = int(no)
        bas = max(0, no - 6); parca = satirlar[bas:no + 1]
        # imzada geçen ogs_*_t tiplerinin typedef bloklarını ekle (sınırlı)
        tipler = set(re.findall(r"\b(ogs_\w+_t)\b", " ".join(satirlar[no - 1:no + 1])))
        ek = []
        for t in tipler:
            q = subprocess.run(["grep", "-rn", "--include=*.h", "-E", r"^\}\s*(__attribute__[^;]*)?\s*%s\s*;" % t, SRC + "/lib"],
                               capture_output=True, text=True).stdout.splitlines()
            if q:
                f, n, _ = q[0].split(":", 2); L = open(f).read().splitlines(); n = int(n)
                b = n - 1
                while b > 0 and not re.match(r"typedef\s+(struct|union)", L[b]) and n - b < 40: b -= 1
                ek.append("\n".join(L[b:n]))
        return os.path.relpath(dosya, SRC), "\n".join(parca), "\n\n".join(ek)
    return None

def derle(c, cikti):
    p = _yalitim.kismi_run(KOMUT + [c] + LIBS + ["-o", cikti], capture_output=True, text=True)
    return p.returncode, p.stderr

sag = ms.saglayici_sec()
print("saglayici:", sag.ad, "| model:", getattr(sag, "model_ad", "-"), "| süre/koşum:", SURE, "sn", flush=True)
sonuclar = {}
for ad in ISLEVLER:
    print("\n=== %s ===" % ad, flush=True)
    b = bul_bildirim(ad)
    if not b: print("  bildirim bulunamadı"); sonuclar[ad] = {"durum": "bildirim-yok"}; continue
    dosya, parca, tipler = b
    hdr = os.path.join(CAL, ad + "_baslik.h")
    parca, tipler = [x.replace("*/", "* /").replace("/*", "/ *") for x in (parca, tipler)]
    open(hdr, "w").write('#include "ogs-core.h"\n#include "ogs-proto.h"\n/* Hedef bildirimi (%s):\n%s\n\nTipler:\n%s\n*/\n'
                         % (dosya, parca, tipler))
    c = os.path.join(CAL, ad + "_model.c")
    try:
        kaynak = sag.harness_uret({"ad": ad}, hdr)
    except Exception as e:
        print("  model harness vermedi:", e); sonuclar[ad] = {"durum": "model-yok"}; continue
    ok = False
    for tur in range(1, 4):
        open(c, "w").write(kaynak)
        rc, err = derle(c, os.path.join(CAL, ad))
        if rc == 0: ok = True; break
        hata = "\n".join(l for l in err.splitlines() if "error" in l)[:900]
        print("  derleme turu %d hata: %s" % (tur, (hata.splitlines() or ["?"])[0][:160]), flush=True)
        try: kaynak = sag.ham_sor("Bu libFuzzer harness derlenmedi. Hatalari duzelt; yalnizca duzeltilmis tek ```c kod blogunu dondur.\n"
                                  "--- HARNESS ---\n%s\n--- HATA ---\n%s\n--- BASLIK ---\n%s" % (kaynak, hata, open(hdr).read()))
        except Exception as e: print("  onarım başarısız:", e); break
    if not ok: sonuclar[ad] = {"durum": "derlenemedi"}; continue
    kor = os.path.join(CAL, "kor_" + ad); os.makedirs(kor, exist_ok=True)
    p = _yalitim.kismi_run([os.path.join(CAL, ad), kor, "-max_total_time=%d" % SURE, "-max_len=300", "-print_final_stats=1",
                        "-artifact_prefix=%s/%s_" % (CAL, ad), "-timeout=10", "-rss_limit_mb=0"], capture_output=True, text=True, errors="replace")
    out = p.stdout + p.stderr
    cov = [int(x) for x in re.findall(r"cov: (\d+)", out)]; exe = re.findall(r"number_of_executed_units:\s+(\d+)", out)
    r = {"durum": "temiz" if p.returncode == 0 else "cokme", "rc": p.returncode, "kapsam": cov[-1] if cov else None,
         "kosum": int(exe[-1]) if exe else None}
    if p.returncode == 71:  # libFuzzer OOM: girdiyi tek başına tekrar oynat; temizse ortam kaynaklı
        oomlar = [f for f in os.listdir(CAL) if f.startswith(ad + "_oom-")]
        if oomlar:
            rp = _yalitim.kismi_run([os.path.join(CAL, ad), os.path.join(CAL, oomlar[0])], capture_output=True, text=True, errors="replace")
            if rp.returncode == 0:
                r["durum"] = "oom-tekrarlanamadi"; sonuclar[ad] = r; print("  ", json.dumps(r, ensure_ascii=False), flush=True); continue
    if p.returncode != 0:
        asan = os.path.join(CAL, ad + "_asan.txt"); open(asan, "w").write(out)
        sc = subprocess.run([sys.executable, HAT + "/hedefler/open5gs_fuzz/siniflandir_dogrula.py", asan], capture_output=True, text=True).stdout
        try:
            j = json.loads(sc[sc.index("{"):]); r["sinif"] = j.get("hata_sinifi") or j.get("siniflandirma", {}).get("hata_sinifi")
            r["suclu"] = j.get("suclu_cerceve"); r["etiket"] = j.get("dogrulama", {}).get("etiket")
        except Exception: r["ham"] = sc[:300]
        r["ilk_satir"] = next((l for l in out.splitlines() if "ERROR:" in l and ("Sanitizer" in l or "assert" in l.lower())), "")[:200]
    sonuclar[ad] = r; print("  ", json.dumps(r, ensure_ascii=False), flush=True)
print("\nÖZET JSON"); print(json.dumps(sonuclar, ensure_ascii=False, indent=1))
